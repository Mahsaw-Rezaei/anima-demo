"""Bounded lexical graph and a trained topic router. No clinical labels."""
import re, hashlib, json, unicodedata
from pathlib import Path
from functools import lru_cache
import numpy as np

ROOT = Path(__file__).resolve().parent
TOPICS = {
 'خواب': ('خواب|بیدار|کابوس|sleep|insomnia|nightmare', [1,2], 'چه تغییری در خواب یا بیدار شدنت بیشتر اذیتت می‌کنه؟'),
 'نگرانی': ('نگران|استرس|اضطراب|دلشوره|anxi|worr|stress|panic', [2,4], 'وقتی این نگرانی بیشتر می‌شه، چه تغییری در طول روز حس می‌کنی؟'),
 'انرژی': ('خست|بی حال|انرژی|tired|fatigue|exhaust|energy', [3,2], 'این تغییر انرژی چه اثری روی کارهای معمولت داشته؟'),
 'روابط': ('رابطه|دوست|همسر|خانواده|شوهر|والدین|friend|relationship|family|husband|wife|partner', [4,2], 'این روزها کنار چه کسی کمی راحت‌تری؟'),
 'فقدان': ('از دست داد|سوگ|فوت|درگذشت|grief|passed away|bereave', [4,1], 'اگر مایلی بگی، در این روزها چه چیزی کمی بهت آرامش داده؟'),
 'تمرکز': ('تمرکز|حواس پرت|concentrat|focus', [2,1], 'کجای کار یا درس بیشتر متوجه این تغییر می‌شی؟'),
 'حال و احساس': ('غمگین|ناراحت|افسرد|ناامید|بی حوصل|depress|sadness|hopeless', [1,4], 'چه وقت‌هایی این احساس پررنگ‌تر می‌شه؟'),
 'فشار کار و درس': ('محل کار|شغل|امتحان|دانشگاه|تحصیل|workplace|exam|school|college|job', [2,4], 'این فشار چه اثری روی زندگی روزمره‌ات گذاشته؟')
}
def clean(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().translate(str.maketrans('يك‌','یک ')).split())

def hits(s):
    return [k for k,(pat,_,_) in TOPICS.items() if re.search(pat,clean(s))]

def features(s):
    a=clean(s)[:650]
    for word in re.findall(r'[^\W\d_]+',a):
        w=' '+word+' '
        for i in range(len(w)-2):
            yield int.from_bytes(hashlib.blake2s(w[i:i+3].encode(),digest_size=2).digest(),'little')%16384

@lru_cache
def weights():
    with np.load(ROOT/'model/router.npz',allow_pickle=False) as z:
        return dict(z)

def retrieve(s):
    direct=hits(s)
    z=weights()
    x=np.bincount(list(features(s)),minlength=16384)
    x=np.log1p(x)*z['idf']
    scores=z['W']@(x/max(np.linalg.norm(x),1e-9))+z['b']
    order=scores.argsort()[::-1]
    ranked=[str(z['names'][i]) for i in order]
    terms=[t for t in ranked if t in direct]
    if not terms and scores[order[0]]-scores[order[1]]>1.25:
        terms=ranked[:1]
    return [dict(topic=k,source='واژه و مدل' if k in direct else 'پیشنهاد مدل',axes=TOPICS[k][1],question=TOPICS[k][2]) for k in terms[:3]]
