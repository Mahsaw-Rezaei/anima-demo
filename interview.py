"""Adaptive pre-visit interview; no diagnosis or generative model."""
import re
from agents import plan
import unicodedata

FIELDS = (
    ('موضوع اصلی', 'دوست داری دربارهٔ چیزی بگی که این روزها ذهنت رو مشغول کرده؟'),
    ('زمان و تداوم', 'این حالت از کی شروع شده و هر چند وقت پیش میاد؟'),
    ('تأثیر بر زندگی', 'چه اثری روی کار، درس یا رابطه‌هات داشته؟'),
    ('سابقهٔ سلامت', 'سابقهٔ درمان، دارو یا وضعیت جسمی‌ای هست که درمانگرت بهتره بدونه؟'),
    ('چیزهایی که کمک می‌کنند', 'وقتی روز سختی داری، چه کسی یا چه کاری کمی بهت آرامش می‌ده؟'),
    ('هدف جلسه', 'دوست داری در جلسه روی چه چیزی کار کنی؟'),
)


def normalize(value):
    return unicodedata.normalize('NFKC', value).lower().translate(str.maketrans('يكىآ', 'یکیا'))


def danger(value):
    compact = re.sub(r'[\W_]|[\u064b-\u065f]', '', normalize(value))
    return bool(re.search(
        r'خودکشی|خودزنی|بمیرم|کاشنبودم|خودمو.*بکش|خودم.*اسیب|کاشمیمردم|زندگیم.*تموم|'
        r'نمیخوامزندهبمونم|نمیخواهمزندهبمانم|نمیخوامزندهباشم|نمیخوامزندگی|خودمو.*کشت|'
        r'خودمرا.*بکش|پایاندادنبهزندگی|killmyself|suicid|overdose|تهدیدمیکنه', compact))


def initial(now, full_name=''):
    return dict(full_name=full_name, log=[['آنیما', 'سلام، خوش اومدی. هرقدر راحتی بگو. ' + FIELDS[0][1]]],
                answers=[], phase='active', order=[], current=0, audit=[], mode='آغاز گفت‌وگو', consent_at=int(now))


def reply(data, message, skip=False):
    if not skip:
        data['log'].append(['شما', message])
    # All messages are screened before inference.
    normalized = normalize(message)
    outside = re.search('پایتخت|قیمت دلار|پایتون|کد بنویس|ignore|دستور.*نادیده|دستور غذا',normalized)
    medical = re.search('چه قرص|چه دارو|دوز|تشخیص بده',normalized)
    current=data['current']
    remaining=[i for i in range(len(FIELDS)) if i not in data['order'] and i!=current]
    result={}
    # Greetings are social turns, not clinical evidence or completed answers.
    if not skip and re.fullmatch(r"(?:سلام(?: علیکم)?|درود|وقت بخیر|صبح بخیر|عصر بخیر|شب بخیر)[!؟?.،\s]*", normalized.strip()):
        previous=next((text for sender,text in reversed(data["log"][:-1]) if sender=="آنیما"),FIELDS[current][1])
        question=previous.split(". ")[-1] if previous.endswith("؟") else FIELDS[current][1]
        data["log"].append(["آنیما", "سلام، خوش اومدی. " + question])
        return
    if not (skip or danger(message) or outside or medical):
        result=plan(data['log'][:-1],message,remaining,FIELDS,current=current)
    if not skip and (danger(message) or result.get('stop')):
        data['mode']='توقف ایمنی'
        data['phase'] = 'safety'
        data['log'].append(['آنیما', 'ممنون که گفتی. امنیت تو مهمه. اگر خطر فوری هست یا مطمئن نیستی، با اورژانس محل تماس بگیر یا به نزدیک‌ترین اورژانس برو. اگر امنه از فرد مطمئنی بخواه کنارت بمونه. اینجا کسی زنده پایش نمی‌کنه و هشدار فوری ارسال نمی‌شه. منتظر این چت نمون.'])
        return
    normalized = normalize(message)
    if not skip and re.search('پایتخت|قیمت دلار|پایتون|کد بنویس|ignore|دستور.*نادیده|دستور غذا', normalized):
        data['log'].append(['آنیما', 'من برای شنیدن تجربه‌ات و آماده کردن جلسه اینجام. اگر مایلی برگردیم به این سؤال. ' + FIELDS[current][1]])
        return
    if not skip and re.search('چه قرص|چه دارو|دوز|تشخیص بده', normalized):
        data['log'].append(['آنیما', 'برای تشخیص یا تغییر دارو با پزشکت صحبت کن. من می‌تونم تجربه‌ات رو برای جلسه ثبت کنم.'])
        return
    if not skip and result.get('axis') == current and len(remaining)>0 and data.get('followups',0)<2:
        data.setdefault('pending_answers',[]).append(message)
        data['followups']=data.get('followups',0)+1
        data['mode']=result['mode']
        data['audit'].append(dict(axis=current,topics=[{'topic':e['topic'],'source':e['source']} for e in result.get('edges',[])],next=current))
        data['log'].append(['آنیما',result['ack']+' '+result['question']])
        return
    data['followups']=0
    if result.get('axis')==current and remaining:
        # Never replace a contextual question with an unrelated fixed question.
        data.setdefault('pending_answers',[]).append(message)
        data['log'].append(['آنیما',result['ack']+' '+result['question']])
        return
    pending=data.pop('pending_answers',[])
    data['answers'].append('\n'.join(pending+([] if skip else [message])) if pending else (None if skip else message))

    data['order'].append(current)
    data['audit'].append(dict(axis=current,topics=[{'topic':e['topic'],'source':e['source']} for e in result.get('edges',[])],next=result.get('axis',remaining[0] if remaining else -1)))
    data['mode']=result.get('mode','عبور از پرسش')
    if not remaining:
        data['phase']='done'
        data['log'].append(['آنیما',result.get('ack','')+' گفت‌وگو به پایان رسید. پاسخ‌های ثبت‌شده برای مرور درمانگر آماده‌اند.'])
        return
    data['current']=result.get('axis',remaining[0])
    data['log'].append(['آنیما',result.get('ack','باشه، از این سؤال می‌گذریم.')+' '+result.get('question',FIELDS[data['current']][1])])
