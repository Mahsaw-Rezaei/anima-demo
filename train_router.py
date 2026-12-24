"""Rebuild hashed topic router. Inputs stay private. Weak labels, grouped holdout."""
import ast,csv,sys,re,json,hashlib,collections
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfTransformer
from sklearn.model_selection import GroupShuffleSplit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score,f1_score
from topics import ROOT,TOPICS,clean,hits,features

def conversations(row):
    return ast.literal_eval(re.sub(r'}\s+{','},{',row['conversation']))

def messages(f,r,i):
    if f=='HamRaz':
        for t in conversations(r):
            if t['role']=='patient':yield i,t['content']
    elif f=='multilingual_therapy_dialogues_full':
        yield 'translation',r['Translated Patient']
        yield 'translation',r['Patient']
    elif f=='indie_mh_full':
        if r['Speaker']=='P':yield r['ID'].split('_')[0],r['Utterance']
    elif f=='esconv_full':
        for t in r['dialogue'].split('|'):yield r['convo_id'],t
    elif f=='counsel_chat_full':yield r['questionID'],r['questionText']
    elif f in ('mental_chat_full','psych_8k_full'):yield i,r['input']

def train(folder):
    csv.field_size_limit(10000000)
    audit={};seen=set();X=[];Y=[];groups=[];sources=[]
    for p in sorted(folder.glob('*.csv')):
        f=p.stem
        info=audit[p.name]=dict(rows=0,used=0,sha256=hashlib.file_digest(p.open('rb'),'sha256').hexdigest())
        with p.open(encoding='utf-8-sig',newline='') as fp:
            for i,r in enumerate(csv.DictReader(fp)):
                info['rows']+=1
                for group,t in messages(f,r,i):
                    t=clean(t or '')[:650]
                    if len(t)<12 or t in seen:continue
                    seen.add(t);labels=hits(t)
                    if len(labels)!=1:continue
                    X.append(collections.Counter(features(t)));Y.append(labels[0]);groups.append(f+str(group));sources.append(f)
                    info['used']+=1
    rows=[];cols=[];vals=[]
    for i,c in enumerate(X):
        for k,v in c.items():rows.append(i);cols.append(k);vals.append(np.log1p(v))
    A=csr_matrix((vals,(rows,cols)),shape=(len(X),16384));Y=np.array(Y)
    train,test=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=42).split(A,Y,groups))
    tf=TfidfTransformer();B=tf.fit_transform(A[train])
    model=LogisticRegression(max_iter=250,C=6,class_weight='balanced').fit(B,Y[train])
    pred=model.predict(tf.transform(A[test]))
    for name,a in audit.items():
        a['train']=sum(sources[i]==Path(name).stem for i in train);a['test']=a['used']-a['train']
    report=dict(files=audit,train=len(train),test=len(test),weak_accuracy=accuracy_score(Y[test],pred),weak_macro_f1=f1_score(Y[test],pred,average='macro'),llm_finetuned=False)
    np.savez_compressed(ROOT/'model/router.npz',W=model.coef_.astype('f'),b=model.intercept_,names=model.classes_,idf=tf.idf_)
    (ROOT/'model/metrics.json').write_text(json.dumps(report,indent=2))
    print(report)
if __name__=='__main__':train(Path(sys.argv[1]))
