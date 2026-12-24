"""Optional in-process reflection generation after local QLoRA training."""
from functools import lru_cache
import json
@lru_cache
def load(path):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
    from peft import PeftModel
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    base=AutoModelForCausalLM.from_pretrained('Qwen/Qwen3-8B',local_files_only=True,device_map={'':0},quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16))
    return tok,PeftModel.from_pretrained(base,path,local_files_only=True).eval()

def reflect(path,system,context):
    tok,model=load(path)
    prompt=tok.apply_chat_template([dict(role='system',content=system),dict(role='user',content=json.dumps(context,ensure_ascii=False))],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    ids=tok(prompt,return_tensors='pt',add_special_tokens=False).to(model.device)
    output=model.generate(**ids,max_new_tokens=145,do_sample=False)
    return json.loads(tok.decode(output[0,ids.input_ids.shape[1]:],skip_special_tokens=True))
