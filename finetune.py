"""Train a Qwen reflection adapter on manually reviewed, de-identified HamRaz pairs."""
import argparse,json,csv,re,random,hashlib
from pathlib import Path
from agents import EMPATHY,valid
from train_router import conversations
from interview import danger

BASE='Qwen/Qwen3-8B'

def prepare(src,dest):
    seen=set()
    with open(src,encoding='utf-8-sig',newline='') as fp,open(dest,'x',encoding='utf8') as out:
        for row in csv.DictReader(fp):
            turns=conversations(row)
            group=hashlib.sha256(row['conversation'].encode()).hexdigest()[:20]
            for prev,cur in zip(turns,turns[1:]):
                if (prev['role'],cur['role'])!=('patient','therapist'):continue
                msg=prev['content'].strip()
                ack=re.split('[.؟!\n]',cur['content'].strip())[0].strip()
                if not valid(ack) or not 12<len(msg)<900 or danger(msg) or danger(ack):continue
                if re.search(r'@|https?://|[۰-۹0-9]{5}',msg) or msg in seen or ack in seen:continue
                seen.update((msg,ack))
                out.write(json.dumps(dict(group=group,message=msg,reflection=ack,approved=False),ensure_ascii=False)+'\n')
    print(len(seen)//2,'candidates for human review')

def train(src,dest):
    examples=[json.loads(line) for line in open(src,encoding='utf8') if line.strip()]
    examples=[x for x in examples if x.get('approved') is True and valid(x['reflection']) and not danger(x['message'])]
    groups=sorted(set(x['group'] for x in examples))
    if len(groups)<3:raise SystemExit('Need reviewed examples in at least three conversations')
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
    from peft import prepare_model_for_kbit_training,LoraConfig,get_peft_model
    if not torch.cuda.is_available():raise SystemExit('CUDA GPU required')
    torch.manual_seed(42);random.Random(42).shuffle(groups)
    held=set(groups[:max(1,len(groups)//5)])
    tok=AutoTokenizer.from_pretrained(BASE)
    model=AutoModelForCausalLM.from_pretrained(BASE,quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16),device_map={'':0})
    model=prepare_model_for_kbit_training(model)
    model.config.use_cache=False
    model=get_peft_model(model,LoraConfig(task_type='CAUSAL_LM',r=8,lora_alpha=16,lora_dropout=.05,target_modules=['q_proj','v_proj']))
    opt=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=5e-5)
    def loss(x):
        prompt=tok.apply_chat_template([{'role':'system','content':EMPATHY},{'role':'user','content':json.dumps(dict(history=[],message=x['message']),ensure_ascii=False)}],add_generation_prompt=True,tokenize=False,enable_thinking=False)
        start=tok.encode(prompt,add_special_tokens=False)
        target=tok.encode(json.dumps(dict(reflection=x['reflection']),ensure_ascii=False),add_special_tokens=False)+[tok.eos_token_id]
        ids=torch.tensor([start+target],device='cuda')
        labels=ids.clone();labels[:,:len(start)]=-100
        return model(input_ids=ids,labels=labels).loss
    @torch.no_grad()
    def evaluate():
        model.eval()
        a=[loss(x).item() for x in examples if x['group'] in held]
        return sum(a)/len(a)
    before=evaluate();model.train();random.Random(42).shuffle(examples)
    steps=0
    for x in examples:
        if x['group'] in held:continue
        opt.zero_grad();v=loss(x)
        if not torch.isfinite(v):raise RuntimeError('Nonfinite loss')
        v.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.0);opt.step();steps+=1
    after=evaluate()
    model.save_pretrained(dest,safe_serialization=True);tok.save_pretrained(dest)
    (Path(dest)/'evaluation.json').write_text(json.dumps(dict(base=BASE,train=steps,validation=len(examples)-steps,loss_before=before,loss_after=after),indent=2))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','train']);a.add_argument('source');a.add_argument('output')
    args=a.parse_args();(train if args.operation=='train' else prepare)(args.source,args.output)
