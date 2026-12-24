// Lightweight, dependency-free checks for render helpers and Persian calendar conversion.
// This is not an end-to-end browser test.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const html=fs.readFileSync('static/index.html','utf8');
const code=fs.readFileSync('static/ui.js','utf8');
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,new Set(ids).size,'Unique HTML element IDs');
for(const m of code.matchAll(/\$\('([^']+)'\)/g)) assert(ids.includes(m[1]),`Missing element ${m[1]}`);
class Element {
  constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this._text='';this.hidden=false;this.value='';this.attrs={};this.className='';this.classList={toggle:()=>{},add:()=>{},remove:()=>{}};}
  set textContent(t){this._text=String(t);this.children=[];}
  get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
  get childElementCount(){return this.children.length;}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this._text='';this.children=children;}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(){} focus(){} reset(){} close(){this.open=false;} showModal(){this.open=true;}
}
const elements=Object.fromEntries(ids.map(id=>[id,new Element()]));
const context=vm.createContext({console,Intl,Date,Math,Number,String,Object,Array,document:{getElementById:id=>elements[id],createElement:tag=>new Element(tag),querySelectorAll:()=>[]},window:{scrollTo:()=>{}},sessionStorage:{setItem(){},removeItem(){}}});
vm.runInContext(code.split('// Event wiring.')[0],context);
const test=(script)=>vm.runInContext(script,context);
assert.equal(test('dateInstant(1404,1,1,12,0)'),Date.UTC(2025,2,21,8,30)/1000,'Tehran Solar Hijri New Year');
assert.equal(test('dateInstant(1404,12,30,12,0)'),null,'Non-leap Esfand 30 rejected');
assert.equal(test('dateInstant(1403,12,30,12,0)'),Date.UTC(2025,2,20,8,30)/1000,'Leap Esfand accepted');
assert.equal(test('dateInstant(1405,7,31,12,0)'),null,'Invalid day rejected');
const sample={role:'patient',visit:1,id:'test12345678',until:Date.now()/1000+3600,active:true,data:{phase:'active',answers:['<script>sample</script>',null],log:[['شما','<script>sample</script>']],social:null,consent_at:Date.now()/1000}};
context.sample=sample;test('render(sample)');assert.equal(elements.progress.value,2);assert.equal(elements['view-patient'].hidden,false);assert(elements.messages.textContent.includes('<script>sample</script>'));
assert.equal(elements['new-chat-actions'].hidden,true);
context.done={...sample,data:{...sample.data,phase:'done'}};test('render(done)');
assert.equal(elements['new-chat-actions'].hidden,false);
assert.equal(elements['message-form'].hidden,true);
context.safety={...sample,data:{...sample.data,phase:'safety'}};test('render(safety)');
assert.equal(elements['new-chat-actions'].hidden,true);
test('render(sample)');assert.equal(elements['message-form'].hidden,false);
context.doc={...sample,role:'doctor',visits:[]};test('render(doc)');assert.equal(elements['view-doctor'].hidden,false);assert(elements['report-content'].textContent.includes('پاسخ ثبت شده'));
context.clinic={role:'clinic',stats:{total:1,active:1,closed:0},cases:[{id:'test12345678',active:true,visit:1,until:sample.until,version:1}]};test('render(clinic)');assert(elements['case-rows'].textContent.includes('test12345678'));
context.admin={role:'admin',stats:{total:1,active:1,closed:0}};test('render(admin)');assert(elements['admin-stats'].textContent.includes('کل پرونده'));
console.log('PASS: unique IDs, selector targets, Persian calendar, safe literal rendering, four role render paths');