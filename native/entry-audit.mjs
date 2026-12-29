// Diagnostic only. Compare a proposed entry condition at the original
// decision sample. Rejecting an attack could change subsequent state.
import assert from 'node:assert/strict';
import {readdirSync,readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {cards} from '../bench/cards.mjs';
import {hz,readJSON} from '../bench/audio.mjs';
import {deliver} from './screen.mjs';

const [name,id]=process.argv.slice(2);
assert(name&&/^[\w-]+$/.test(name)&&/^[0-5]$/.test(id));
const dir='bench-out/'+name+'/';
const rows=readJSON(dir+'screen.json').rows.filter(r=>r.mode===Number(id)&&r.set==='dev');
const inputs=new Map();
for(const f of readdirSync(dir).filter(f=>f.startsWith('dev-48000-'+id+'-'))){
  for(const {ref,events} of JSON.parse(gunzipSync(readFileSync(dir+f))))inputs.set(ref.id,events);
}
assert.equal(inputs.size,85);
const totals=new Map();
function features(x,u,period){
  // Look behind the exact decision, including the part of the spectrum
  // normally discarded by the analysis downsampler.
  const p=Math.floor(period),f=period-p;
  let aa=0,bb=0,ab=0,power=0,curvature=0;
  for(let i=u;i>u-288&&i>=p+5;i--){
    const a=x[i]-x[i-4],b=(x[i-p]-x[i-p-4])*(1-f)+(x[i-p-1]-x[i-p-5])*f;
    aa+=a*a;bb+=b*b;ab+=a*b;
    power+=x[i]**2;curvature+=(x[i]-2*x[i-1]+x[i-2])**2;
  }
  return {coherence:ab/Math.sqrt(aa*bb+1e-24),roughness:Math.sqrt(curvature/(power+1e-24))};
}
for(const {meta,audio} of cards()){
  const x=Float64Array.from(audio,Math.fround);
  const {tap,voices}=deliver({audio:x,ref:meta},inputs.get(meta.id));
  assert.equal(tap,rows.find(r=>r.id===meta.id).tap);
  const starts=voices.map(v=>({...v,...features(x,v.u,meta.rate/hz(v.initial))}));
  for(const [test,accept] of Object.entries({
    original:()=>true,curvature:v=>v.roughness<=.05,
    coherent:v=>v.coherence>=.5,strict:v=>v.coherence>=.75
  })){
    const keep=starts.filter(accept);
    const hits=meta.cues.filter(q=>keep.some(v=>v.key===q.key&&v.d>=q.at-2400&&v.d<q.at+5760));
    const row=totals.get(test)??{near:0,starts:0,scrape:0,clicks:0,brush:0,B01:0,N07:0};
    row.near+=hits.length;row.starts+=keep.length;
    if(['B01','N07'].includes(meta.card))row[meta.card]+=hits.length;
    for(const k of ['scrape','clicks','brush'])if(meta.id.endsWith(k))row[k]+=keep.length;
    totals.set(test,row);
  }
}
console.table(Object.fromEntries(totals));
