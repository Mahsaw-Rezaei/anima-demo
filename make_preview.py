"""Regenerate the standalone, read-only UI preview (synthetic data only)."""
import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = ROOT/'static'


def data_uri(file, mime):
    return f'data:{mime};base64,' + base64.b64encode(file.read_bytes()).decode('ascii')


def main():
    html = (STATIC/'index.html').read_text(encoding='utf-8')
    css = (STATIC/'style.css').read_text(encoding='utf-8').replace('/static/fa.woff2',data_uri(STATIC/'fa.woff2','font/woff2'))
    css += '\n.preview-banner{background:#fcf2df;padding:14px 18px;border:1px solid #e8d4b1;border-radius:12px;margin-bottom:20px;color:#634523}.preview-banner a{display:inline-block;margin-inline-start:12px}.preview-nav{display:flex;flex-wrap:wrap;gap:6px}.preview-nav button{min-height:40px}.preview-nav button[aria-pressed=true]{background:var(--green);color:white}.preview-only input,.preview-only textarea{background:#f8faf8} .preview-only button:disabled{cursor:not-allowed;opacity:.65}'
    html = html.replace('<link rel="stylesheet" href="/static/style.css">',f'<style>{css}</style>').replace('<script defer src="/static/ui.js"></script>','')
    html = html.replace('/static/logo.svg',data_uri(STATIC/'logo.svg','image/svg+xml')).replace('/static/hero.jpg',data_uri(STATIC/'hero.jpg','image/jpeg')).replace('<body>','<body class="preview-only">')
    html = html.replace('<div id="notice"', '<div class="preview-banner"><strong>پیش‌نمایش رابط کاربری با داده کاملاً ساختگی</strong> — این صفحه فقط برای مشاهده طراحی است؛ ورود و ثبت اطلاعات در نسخه اصلی انجام می‌شود.<a href="http://127.0.0.1:8090/">باز کردن برنامه (پس از اجرای Start_Anima)</a></div><div id="notice"')
    html = html.replace('<nav id="roles" class="role-nav" aria-label="انتخاب نقش ورود">','<nav id="roles" class="role-nav preview-nav" aria-label="پیش‌نمایش صفحات">\n<button type="button" data-preview="login" aria-pressed="true">ورود</button>')
    for role in ('patient','doctor','clinic','admin'):
        html = html.replace(f'data-role="{role}"',f'data-preview="{role}"')
    html = html.replace('aria-pressed="true">مراجع','aria-pressed="false">مراجع').replace('aria-pressed="false" hidden>کلینیک','aria-pressed="false">کلینیک').replace('aria-pressed="false" hidden>ادمین','aria-pressed="false">ادمین')
    # Reuse actual render functions, but deliberately do not wire any write/login actions.
    js = (STATIC/'ui.js').read_text(encoding='utf-8').split('// Event wiring.')[0]
    js += r'''
const syntheticData={consent_at:Math.floor(Date.now()/1000),phase:'active',answers:['چند هفته است خوابم نامنظم شده و تمرکز کمتری دارم.','از حدود سه هفته پیش، به‌ویژه روزهای کاری.','انجام کارهای روزانه زمان بیشتری از من می‌گیرد.'],log:[['آنیما','سلام، خوش اومدی. هرقدر راحتی بگو. دوست داری دربارهٔ چیزی بگی که این روزها ذهنت رو مشغول کرده؟'],['شما','چند هفته است خوابم نامنظم شده و تمرکز کمتری دارم.'],['آنیما','ممنون که گفتی. این حالت از کی شروع شده و هر چند وقت پیش میاد؟'],['شما','از حدود سه هفته پیش، به‌ویژه روزهای کاری.'],['آنیما','چه اثری روی کار، درس یا رابطه‌هات داشته؟'],['شما','انجام کارهای روزانه زمان بیشتری از من می‌گیرد.'],['آنیما','ممنون که گفتی. سابقهٔ درمان، دارو یا وضعیت جسمی‌ای هست که درمانگرت بهتره بدونه؟']],order:[0,1,2],current:3,audit:[{axis:0,topics:[{topic:"خواب",source:"نمونه"}],next:1}],graph:[{term:'خواب'},{term:'تمرکز'}]};
const syntheticCase={id:'sample000001',visit:1,active:true,until:Date.now()/1000+86400*7,version:3};
function preview(name){
  for(const button of document.querySelectorAll('[data-preview]'))button.setAttribute('aria-pressed',String(button.dataset.preview===name));
  if(name==='login'){for(const v of views)$('view-'+v).hidden=v!=='login';$('signed-role').hidden=true;}
  else {let data={...syntheticCase,role:name,data:syntheticData,visits:[],stats:{total:2,active:1,closed:1},cases:[syntheticCase,{id:'sample000002',visit:1,active:false,until:0,version:2}]};render(data,true);}
  $('roles').hidden=false;$('logout').hidden=true;$('environment').hidden=false;$('environment').textContent='پیش‌نمایش ایستا';
  document.querySelectorAll('input,textarea,select,button').forEach(control=>{if(!control.matches('[data-preview],[data-tab]'))control.disabled=true;});
}
document.querySelectorAll('[data-preview]').forEach(button=>button.addEventListener('click',()=>preview(button.dataset.preview)));
document.querySelectorAll('[data-tab]').forEach(button=>button.addEventListener('click',()=>{reportTab=button.dataset.tab;renderReport();}));
$('login-copy').textContent='نمایی از صفحه ورود در نسخه اصلی؛ برای ورود واقعی ابتدا برنامه را اجرا کنید.';
$('login-form').addEventListener('submit',event=>event.preventDefault());
preview('login');
'''
    html=html.replace('</body>',f'<script>{js}</script>\n</body>')
    (ROOT/'Preview.html').write_text(html,encoding='utf-8')

if __name__=='__main__':main()
