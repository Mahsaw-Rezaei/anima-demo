import csv,re
from pathlib import Path
from functools import lru_cache

def norm(s):return ' '.join(re.findall(r'\w+',s.casefold()))
@lru_cache(maxsize=1)
def graph():
    symptoms={}; comorbid={}
    with (Path(__file__).parent/'model/merged_disorders_data.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            a=r['source_name']; b=r['target_name'].removeprefix('SYM_')
            if r['relationship_type']=='HAS_SYMPTOM':symptoms.setdefault(b,set()).add(a)
            elif r['relationship_type']=='COMORBID_WITH':comorbid.setdefault(a,set()).add(b)
    return symptoms,comorbid

def retrieve(terms):
    symptoms,links=graph(); matches=[]
    for term in terms[:8]:
        if not isinstance(term,str):continue
        t=norm(term)
        if len(t)<4:continue
        for symptom, disorders in symptoms.items():
            s=norm(symptom); overlap=set(t.split())&set(s.split()); score=len(overlap)/max(len(set(t.split())|set(s.split())),1)
            if t==s or score>=.65:matches.append((score,symptom,disorders))
    result=[]; seen=set()
    for _,symptom,disorders in sorted(matches,key=lambda x:(-x[0],x[1])):
        if symptom in seen:continue
        seen.add(symptom)
        for disorder in sorted(disorders)[:5]:
            result.append(dict(symptom=symptom,disorder=disorder,related=sorted(links.get(disorder,[]))[:3]))
        if len(result)>=12:break
    return result[:12]
