import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {gzipSync} from 'node:zlib';
import os from 'node:os';
import assert from 'node:assert/strict';
import {tracker,cached,cacheFrames,settings,methods,base} from './tracker.mjs';
import {fit} from './evidence.mjs';
import {trials} from './trials.mjs';
import {sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {score} from './score.mjs';
import {replay,schedules} from './replay.mjs';
import {cards} from './cards.mjs';

const [mode,folder]=process.argv.slice(2);
assert(['frozen','dev','cost','policy'].includes(mode) && /^[\w-]+$/.test(folder));
const root=join('bench-out',folder);
mkdirSync(root);
function save(file,data){
  const content=JSON.stringify(data);
  writeFileSync(join(root,file),file.endsWith('.gz')?gzipSync(content):content,{flag:'wx'});
}
const code=Object.fromEntries(['evidence','tracker','audio','inspection','compare','trials','cards','synthetic','stems','replay','score']
  .map(name=>[name,sha(readFileSync(new URL('./'+name+'.mjs',import.meta.url)))]));
const manifest={mode,node:process.version,cpu:os.cpus()[0].model,os:os.release(),base,settings,
  methods,code,clock:mode==='cost'?'measured callback, simulated arrivals':'one simulated work sample',inputs:[]};
const table=[];
function register(audio,ref,slice){
  const source={...ref,slice,pcmHash:digest(audio)};
  manifest.inputs.push(source);
}
function ledger(ref,slice,method,threshold,variant,events,trace=null){
  const s=score(ref,events),expr=s.expression;
  const row={id:ref.id,rate:ref.rate,slice,method,threshold,variant,frames:ref.frames,
    attacks:s.attacks,tp:s.tp,fp:s.fp,fn:s.fn,eligible:s.joint.eligible,joint:s.joint.success,
    timely:s.curve.map(c=>c.count),clean:s.curve.map(c=>Math.round((c.cleanFraction??0)*s.attacks)),
    delays:s.perNote.filter(p=>p.matched).map(p=>p.signedDelayMs),
    offs:s.perNote.filter(p=>p.offErrorMs!=null).map(p=>p.offErrorMs),
    tags:s.tags,issues:s.issues.length,open:s.open,motion:expr.motionRmsCents,swaps:expr.swaps,
    coverage:expr.coverage,pitch95:expr.p95AbsCents,stillMax:expr.stillMaxCents,
    events:sha(JSON.stringify(events))};
  if(trace){
    // Reference join is strictly after replay. Candidate timing uses availability
    // of the last observed sample, separate from event delivery.
    row.attribution=ref.notes.map((n,i)=>{
      const spans=trace.filter(t=>t.u>=n.on && t.u+1<=Math.min(n.off,n.on+.030*ref.rate));
      const hit=field=>spans.some(t=>t[field].some(k=>Math.abs(k-n.key)<=.5));
      const matched=s.perNote.find(p=>p.id===n.id);
      return {id:n.id,key:n.key,proposed:hit('raw'),listed:hit('list'),supported:hit('support'),
        delivered:matched.matched && matched.signedDelayMs<=30 && matched.d<n.off};
    });
  }
  table.push(row);
  return row;
}
function observer(trace,threshold,verbose=false){
  return (f,list,scores,held)=>{
    const row={u:f.u,raw:f.list.map(q=>q.pitch),list:list.map(q=>q.pitch),
      support:scores.filter(q=>q.support>=threshold).map(q=>q.pitch)};
    if(verbose) Object.assign(row,{scores,held:held.map(v=>({...v})),peaks:f.peaks,
      columns:list.map(q=>q.column),normalizer:f.norm});
    trace.push(row);
  };
}
const examples=['S01-alone','S01-48-upper','S02-bend','grid_55_500_-12_bass','repeats'];
function synthetic(audio,ref,slice){
  const {rate,id}=ref;
  register(audio,ref,slice);
  if(mode==='frozen') ledger(ref,slice,'none',0,'silent',[]);
  for(const mono of [true,false]){
    const frames=cacheFrames(audio,rate,mono);
    for(const method of mono?['M']:['A','B','C']){
      const frozen=mode==='frozen'?frames.map(f=>fit(f,method)):[];
      const variants=mode==='policy'?['base','confirm4','grace10']:['frozen','feedback'];
      for(const variant of variants){
        if(method==='M' && variant==='frozen') continue;
        const options={feedback:variant!=='frozen',confirm:variant==='confirm4'?4:2,grace:variant==='grace10'?10:20};
        for(const threshold of mode==='policy'?[base.threshold]:settings){
          const diagnostic=threshold===base.threshold && mode==='frozen';
          const keep=diagnostic && rate===48000 && examples.includes(id) && options.feedback;
          const trace=diagnostic?[]:null;
          const process=cached(rate,method,frames,{...options,threshold},
            trace?observer(trace,threshold,keep):null,options.feedback?null:frozen);
          const {events}=replay(audio,rate,process,{work:1});
          const row=ledger(ref,slice,method,threshold,variant,events,trace);
          if(keep) save(id+'-'+method+'.json.gz',{method,ref,options,threshold,
            pcmHash:digest(audio),trace,events,score:score(ref,events),row});
        }
      }
    }
  }
}
function cost(audio,ref,slice){
  const {rate,id}=ref;
  if(!['S01-48-upper','S02-bend','dense','silence'].includes(id)) return;
  register(audio,ref,slice);
  for(const blocks of schedules()) for(const method of methods){
    const r=replay(audio,rate,tracker(rate,method),{blocks,measured:true});
    const row=ledger(ref,slice,method,base.threshold,'timed',r.events);
    row.cost=r.cost;
    row.increment=r.cost.sampledPeakRss-r.cost.initialRss;
    if(blocks.length===1 && blocks[0]===64){
      const trace=[];
      const t=replay(audio,rate,tracker(rate,method,base,observer(trace,base.threshold)),{blocks,measured:true});
      row.withTrace=t.cost;
      const strip=events=>events.map(({d,a,...e})=>e);
      assert.deepEqual(strip(t.events),strip(r.events));
    }
  }
}
function development(audio,meta){
  register(audio,meta,'dev');
  const {rate,id,card}=meta;
  for(const method of methods){
    const trace=[];
    const r=replay(audio,rate,tracker(rate,method,base,observer(trace,base.threshold)),{work:1});
    const starts=r.events.filter(e=>e.type==='on');
    // No equality of a provisional cue and a true onset is assumed.
    const cues=meta.cues.map(({key,at})=>{
      const near=sample=>sample>=at-.05*rate && sample<at+.12*rate;
      const seen=trace.filter(t=>near(t.u)).some(t=>t.list.some(k=>Math.abs(k-key)<=.5));
      return {key,at,seen,nearbyOns:starts.filter(e=>near(e.d)&&e.key===key).length};
    });
    const row={id,card,rate,frames:meta.frames,method,cues,starts:starts.length,
      keys:starts.map(e=>e.key),events:sha(JSON.stringify(r.events))};
    table.push(row);
    save(id+'-'+method+'.json.gz',{meta,method,events:r.events,cues});
  }
}

if(mode==='dev'){
  for(const {audio,meta} of cards()){
    development(audio,meta);
    if(manifest.inputs.length%10===0) console.log('Checked',manifest.inputs.length);
  }
}else{
  for(const rate of [48000,44100]) for(const {audio,ref,slice} of trials(rate)){
    if(mode==='cost') cost(audio,ref,slice);
    else synthetic(audio,ref,slice);
    if(manifest.inputs.length%20===0) console.log('Checked',manifest.inputs.length);
  }
}
save('rows.json.gz',table);
save('manifest.json',manifest);
console.log({inputs:manifest.inputs.length,rows:table.length,sha256:sha(JSON.stringify(table))});
