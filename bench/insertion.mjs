// Paired counterfactual. The only precisely known event is the generated note.
// Never infer a guitar attack or release time from this intervention.
import {cards} from './cards.mjs';
import {draw} from './synthetic.mjs';
import {stream,variants} from './prediction-plus.mjs';
import {configurations} from './continuation.mjs';
import {hz,sha} from './audio.mjs';
import {rms,digest} from './inspection.mjs';
import {decode} from './score.mjs';
import {replay} from './replay.mjs';
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';

const folder=process.argv[2];
assert(/^[\w-]+$/.test(folder));
const root=join('bench-out',folder);
mkdirSync(root);
const config={...configurations,...variants};
const methods=process.argv.length>3?process.argv.slice(3):['guardedRaw','guardedDelay','softer','softStrict','precise'];
assert(methods.every(k=>Object.hasOwn(config,k)) && new Set(methods).size===methods.length);
const records=[],inputs=[],baseInfo=[];
const run=(audio,method)=>replay(audio,48000,stream(48000,config[method]),{work:1}).events;
const below=(e,on)=>e.u<on;
const hash=x=>sha(JSON.stringify(x));
function snapshot(events,key,on){
  const {voices,issues}=decode(events);
  assert.equal(issues.length,0);
  const starts=voices.filter(v=>v.d>=on && v.d<on+3840);
  const near=v=>Math.abs(v.initial-key)<=.5;
  const match=starts.find(near);
  const held=voices.filter(v=>v.d<on && (v.off??Infinity)>on && Math.abs(v.initial-36)<=.5);
  const delay=match?(match.d-on)/48:null;
  return {delay,starts:starts.length,held:held.map(v=>v.id),
    continued:held.filter(v=>(v.off??Infinity)>on+4800).map(v=>v.id)};
}

for(const {audio,meta} of cards()){
  if(meta.card!=='N01') continue;
  const cue=meta.cues[0].at,rate=meta.rate;
  const start=Math.max(0,cue-4800),anchor=cue-start+33600;
  const base=audio.slice(start,start+anchor+19200);
  assert(rate===48000 && base.length===anchor+19200);
  const baseline=new Map(methods.map(m=>[m,run(base,m)]));
  baseInfo.push({id:meta.id,hash:meta.sha256,start,anchor,pcm:digest(base),
    control:Object.fromEntries([...baseline].map(([k,e])=>[k,hash(e)]))});
  for(const key of [48,55]) for(const half of [0,1]) for(const db of [-6,-12,-18]){
    const on=anchor+Math.round(half*.5*rate/hz(key));
    const generated=new Float64Array(base.length);
    draw(generated,rate,{on,off:on+14400,key},{seed:1103+key,level:.1});
    const gain=10**(db/20)*rms(base,on,on+4800)/rms(generated,on,on+4800);
    const y=base.map((x,i)=>x+gain*generated[i]);
    assert(y.every(v=>Math.abs(v)<1));
    const frame=inputs.length;
    inputs.push({id:meta.id,on,key,half,db,gain,pcm:digest(y)});
    for(const method of methods){
      const before=baseline.get(method),after=run(y,method);
      assert.deepEqual(before.filter(e=>below(e,on)),after.filter(e=>below(e,on)));
      const b=snapshot(before,key,on),a=snapshot(after,key,on);
      const clean=b.starts===0 && a.starts===1 && a.delay!=null;
      const timely=clean && a.delay<=30;
      const sustained=b.continued.some(id=>a.continued.includes(id));
      records.push({id:meta.id,frame,method,key,half,db,ms:a.delay,
        baselineStarts:b.starts,mixedStarts:a.starts,heldBoth:+sustained,
        clean80:+clean,clean30:+timely,withBass30:+(timely&&sustained),hash:hash(after)});
    }
  }
}
assert.equal(records.length,180*methods.length);
const columns=Object.keys(records[0]);
writeFileSync(join(root,'paired.csv'),columns.join(',')+'\n'+records.map(r=>columns.map(k=>r[k]).join(',')).join('\n')+'\n');
const code=Object.fromEntries(['insertion','cards','continuation','prediction-plus','evidence','audio','inspection','replay','synthetic','score']
  .map(n=>[n,sha(readFileSync(new URL('./'+n+'.mjs',import.meta.url)))]));
saveSummary();
function saveSummary(){
  const rows=[];
  for(const method of methods) for(const key of [0,48,55]) for(const db of [0,-6,-12,-18]){
    const a=records.filter(r=>r.method===method && (!key||r.key===key) && (!db||r.db===db));
    const sums=Object.fromEntries(['clean30','clean80','heldBoth','withBass30'].map(k=>[k,a.reduce((s,x)=>s+x[k],0)]));
    rows.push({method,key,db,n:a.length,busy:a.filter(x=>x.baselineStarts>0).length,...sums});
  }
  writeFileSync(join(root,'summary.json'),JSON.stringify({code,methods,baseInfo,inputs,rows},null,2));
  console.table(rows.filter(x=>!x.key && !x.db));
}
