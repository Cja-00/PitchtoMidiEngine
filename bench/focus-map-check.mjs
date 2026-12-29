// Static verification plus simulated DOM behavior. No page, DI or audio device is opened.
import {readFileSync} from 'node:fs';
import {createContext, runInContext} from 'node:vm';
import assert from 'node:assert/strict';
const html=readFileSync(process.argv[2] === '-' ? 0 : process.argv[2],'utf8');
assert.ok(html.includes("default-src 'none'") && !html.includes('__ROWS__'));
assert.ok(!/<(?:frame|iframe|link|img|audio|video)\b|(?:fetch|XMLHttpRequest|localStorage|WebSocket|sessionStorage|navigator\.)/.test(html));
const src=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const store=new Map();
const create=id=>({
 id,hidden:false,textContent:'',innerHTML:'',disabled:false,value:'',handlers:{},
 addEventListener(name,cb){this.handlers[name]=cb;},
 set(value){this.value=String(value);this.handlers.change()},
 click(){if(!this.disabled)this.handlers.click()}
});
for(const [,k] of html.matchAll(/\bid="([^"]+)"/g)){
 assert.ok(!store.has(k),'Duplicate id '+k);store.set(k,create(k));
}
const el=id=>{assert.ok(store.has(id),id);return store.get(id)};
el('rate').value="0";el('filter').value="different";
el('rows').textContent=html.match(/id="rows">([\s\S]*?)<\/script>/)[1];
const rows=JSON.parse(el('rows').textContent);
const context=createContext({document:{getElementById:el}});
const test=code=>runInContext(code,context);
test(src);
assert.ok([2008,2728].includes(rows.length));
const families=new Map();
for(const r of rows){
 const [kind,hz,text,end,reference,a,b,hash]=r;
 assert.ok([44100,48000].includes(hz) && text && end>0 && /^[a-f0-9]{12}$/.test(hash));
 assert.ok(reference.length>0 && reference.every(([n,l,z])=>n>0&&n<128&&l>=0&&z>l&&z<=end));
 for(const arm of [a,b]){
  assert.equal(reference.length,arm.h.length);
  assert.equal(arm.x.length,arm.s.extras);
  for(const x of arm.h)if(x)assert.ok(x[0]>=0 && (x[1]===null || x[1]>=x[0]));
  for(const [p,l,z] of arm.x)assert.ok(p>0&&p<128&&l>=0&&(z===null||z>=l));
 }
 if(!families.has(kind))families.set(kind,[]);
 families.get(kind).push(r);
}
assert.equal(families.size,6);
let checked=0;
for(const [family,group] of families){
 el('family').set(family);
 const metrics=JSON.parse(test('JSON.stringify(config[$("family").value][1])'));
 for(const m of metrics){
  el('metric').set(m);
  for(const hz of [48000,44100,0]){
   el('rate').set(hz);
   const tests=group.filter(r=>!hz||r[1]===hz);
   const sums=[5,6].map(j=>tests.reduce((n,t)=>n+t[j].s[m],0));
   const diff=tests.map(t=>(t[6].s[m]-t[5].s[m])*(m==='extras'?-1:1));
   const plus=diff.filter(x=>x>0).length, minus=diff.filter(x=>x<0).length;
   for(const [key,n] of Object.entries({all:tests.length,different:plus+minus,plus,minus,same:tests.length-plus-minus})){
    el('filter').set(key);
    assert.equal(test('subset.length'),n);
    assert.equal(el('card').hidden,n===0);assert.equal(el('empty').hidden,n!==0);
    assert.equal(el('wins').textContent,plus+' / '+minus);
    assert.equal(parseInt(el('ca').textContent),sums[0]);assert.equal(parseInt(el('cb').textContent),sums[1]);
    if(n){
     assert.ok(el('prev').disabled);assert.equal(test('at'),0);
     el('index').set(99999);assert.ok(el('next').disabled);assert.equal(test('at'),n-1);
     el('prev').click();assert.equal(test('at'),Math.max(0,n-2));
     el('index').set(0);assert.equal(test('at'),0);
     el('next').click();assert.equal(test('at'),Math.min(1,n-1));
    }
    checked++;
   }
  }
 }
 el('filter').set('all');
 for(let i=0;i<group.length;i++){
  el('index').set(i+1);
  assert.equal(el('caption').textContent,group[i][2]);
  assert.ok(!/NaN|undefined|Infinity/.test(el('eventlist').innerHTML));
  assert.equal(el('eventlist').innerHTML.split('class="pitch"').length-1,group[i][4].length);
  assert.equal(el('eventlist').innerHTML.split('slot extra x').length-1,group[i][5].x.length+group[i][6].x.length);
 }
}
console.log('Note inspector passed',rows.length,'cases,',checked,'filtered views and navigation');
