// Exploratory Phase 4. Each intervention changes admission only. Replay the
// unchanged base on the same inputs and assert every emitted event hash.
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {gunzipSync,gzipSync} from 'node:zlib';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {trials} from './trials.mjs';
import {cacheFrames,base,decision} from './tracker.mjs';
import {replay} from './replay.mjs';
import {hz,sha,readJSON} from './audio.mjs';
import {score} from './score.mjs';
import {digest} from './inspection.mjs';
import assert from 'node:assert/strict';

export function coherent(frame,pitch){
  const f=hz(pitch),indices=new Set();
  for(const p of frame.peaks){
    if(p.ms!==32 || p.v<.025*frame.norm) continue;
    const h=Math.round(p.f/f);
    if(h<1 || h>12 || Math.abs(1200*Math.log2(p.f/(h*f)))>30) continue;
    indices.add(h);
  }
  return indices.size>=3 && [...indices].some(k=>indices.has(k+1));
}
function novelty(frames,i,pitch){
  // Positive long-view magnitude change from 32 ms ago, with a frequency
  // neighbourhood to tolerate slight drift. Use only the candidate's column.
  const frame=frames[i],past=frames[i-16]?.peaks??[];
  const q=frame.list.find(x=>x.pitch===pitch);
  let now=0,rise=0;
  for(const p of q.column){
    const peak=frame.peaks[p.i];
    if(peak.ms!==32) continue;
    let old=0;
    for(const b of past) if(b.ms===32 && Math.abs(b.f-peak.f)<Math.max(15,.03*peak.f)) old=Math.max(old,b.v);
    rise+=p.w*Math.max(0,peak.v-old);
    now+=p.w*peak.v;
  }
  return now>0 && rise>.3*now;
}
export function challenger(rate,method,frames,variant){
  let i=0;
  const admit=q=>variant==='coherence'?coherent(frames[i],q.pitch):novelty(frames,i,q.pitch);
  const state=decision(rate,method,variant==='base'?{}:{admit});
  return (block,start)=>{
    const out=[];
    while(i<frames.length && frames[i].u<start+block.length){
      state.frame(frames[i],out);
      i++;
    }
    return out;
  };
}
function run(source,folder){
  assert(/^[\w-]+$/.test(source) && /^[\w-]+$/.test(folder));
  const src=join('bench-out',source),out=join('bench-out',folder);
  const frozen=readJSON(join(src,'manifest.json'));
  assert.equal(frozen.mode,'frozen');
  const rows=JSON.parse(gunzipSync(readFileSync(join(src,'rows.json.gz'))));
  const controls=new Map(rows.filter(r=>r.variant==='feedback' && r.threshold===base.threshold)
    .map(r=>[[r.rate,r.id,r.method].join('/'),r]));
  const code=Object.fromEntries([...Object.keys(frozen.code),'challenge']
    .map(name=>[name,sha(readFileSync(new URL('./'+name+'.mjs',import.meta.url)))]));
  const table=[];
  mkdirSync(out);
  const methods=['A','B','C'];
  for(const rate of [48000,44100]) for(const {audio,ref,slice} of trials(rate)){
    const input=frozen.inputs.find(r=>r.id===ref.id && r.rate===rate);
    assert(input && input.pcmHash===digest(audio));
    assert.deepEqual(input.notes,ref.notes);
    const frames=cacheFrames(audio,rate,false);
    for(const method of methods) for(const variant of ['base','coherence','novelty']){
      const {events}=replay(audio,rate,challenger(rate,method,frames,variant),{work:1});
      const hash=sha(JSON.stringify(events));
      if(variant==='base') assert.equal(hash,controls.get([rate,ref.id,method].join('/')).events);
      const s=score(ref,events),expr=s.expression;
      const narrow=score(ref,events,{tol:25}),fast=score(ref,events,{window:50});
      table.push({id:ref.id,rate,slice,method,variant,threshold:base.threshold,frames:ref.frames,
        attacks:s.attacks,tp:s.tp,fp:s.fp,fn:s.fn,eligible:s.joint.eligible,joint:s.joint.success,
        tp25:narrow.tp,tp50ms:fast.tp,
        timely:s.curve.map(c=>c.count),clean:s.curve.map(c=>Math.round((c.cleanFraction??0)*s.attacks)),
        delays:s.perNote.filter(p=>p.matched).map(p=>p.signedDelayMs),
        offs:s.perNote.filter(p=>p.offErrorMs!=null).map(p=>p.offErrorMs),
        tags:s.tags,issues:s.issues.length,open:s.open,motion:expr.motionRmsCents,swaps:expr.swaps,
        coverage:expr.coverage,pitch95:expr.p95AbsCents,stillMax:expr.stillMaxCents,events:hash});
    }
  }
  writeFileSync(join(out,'rows.json.gz'),gzipSync(JSON.stringify(table)));
  writeFileSync(join(out,'manifest.json'),JSON.stringify({...frozen,mode:'challenge',methods,code,source}));
  console.log('Verified',table.length/3,'base streams against paired interventions');
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
  run(...process.argv.slice(2));
