// UI logic with a silent mock player. The Python reader verifies every actual sample.
import {readFileSync, existsSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {createContext,runInContext} from 'node:vm';
import assert from 'node:assert/strict';
const file=process.argv[2];
const html=readFileSync(file==='-'?0:file,'utf8');
assert.ok(html.includes("default-src 'none'") && !html.includes('autoplay'));
assert.ok(!/fetch\(|XMLHttpRequest|localStorage|https?:|WebSocket|AudioContext|<iframe|setInterval/.test(html));
const data=html.match(/id="trials">([^<]+)<\/script>/)[1];
const trials=JSON.parse(data);
assert.equal(trials.length,6);
assert.equal(trials.filter(t=>t.A==="Original"||t.B==="Original").length,1);
assert.equal(trials.filter(t=>t.card==="P03").length,1);
assert.equal(trials.filter(t=>t.A==="Focus"&&t.B==="Clarity"&&t.card!=="P03").length,2);
const store=new Map();
let plays=0,copied="";
for(const [,id] of html.matchAll(/\bid="([^"]+)"/g)){
 assert.ok(!store.has(id));
 store.set(id,{value:"",textContent:"",hidden:id==="report",disabled:false,paused:true,attrs:{},handlers:{},
   setAttribute(name,value){this.attrs[name]=value},removeAttribute(name){delete this[name]},
   addEventListener(event,callback){this.handlers[event]=callback},
   click(){if(!this.disabled)return this.handlers.click()},
   pause(){this.paused=true;this.handlers.pause()},
   async play(){this.paused=false;plays++;this.handlers.play()},
   load(){},focus(){},select(){this.selected=true},scrollIntoView(){}});
}
const el=id=>{assert.ok(store.has(id),id);return store.get(id)};
el('trials').textContent=data;
const navigator={clipboard:{writeText:async s=>{copied=s}}};
const ctx=createContext({document:{getElementById:el},navigator});
runInContext(html.match(/<script>([\s\S]*?)<\/script>/)[1],ctx);
assert.equal(plays,0);
for(let i=0;i<trials.length;i++){
 assert.equal(el('notes').value,'');
 assert.equal(el('report').hidden,true);
 for(const id of ['A','B','R']){
  await el(id).click();
  const expected=(i+1)+'-'+id+'.wav';
  assert.equal(el('audio').src,expected);
  assert.equal(el(id).attrs['aria-pressed'],'true');
  if(file.endsWith('index.html'))assert.ok(existsSync(join(dirname(file),expected)));
  el('stop').click();assert.ok(el('audio').paused);
 }
 el('opt'+(i%5)).click();
 el('notes').value='<draft '+i+'>';el('notes').handlers.input();
 el('next').click();
 assert.ok(el('audio').paused);
}
assert.equal(plays,18);assert.ok(el('report').hidden);
assert.equal(el('progress').textContent,'6 of 6 rated');
el('back').click();assert.equal(el('notes').value,'<draft 4>');
el('numbers').handlers.click({target:{closest(){return {dataset:{pos:'0'}}}}});
assert.equal(el('notes').value,'<draft 0>');
el('reveal').click();
assert.equal(el('report').hidden,false);
assert.ok(!el('key').innerHTML.includes('<draft'));
assert.ok(el('feedback').value.includes('<draft 5>'));
await el('copy').click();assert.equal(copied,el('feedback').value);
navigator.clipboard=undefined;await el('copy').click();assert.ok(el('feedback').selected);
el('reveal').click();assert.ok(el('report').hidden);
console.log('6 pairs, 18 local file selections, scoring, stop, reveal and clipboard fallback passed');
