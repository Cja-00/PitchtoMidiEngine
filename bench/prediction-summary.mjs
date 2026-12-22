import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import {readJSON,random,sha} from './audio.mjs';
import {percentile} from './score.mjs';
import assert from 'node:assert/strict';

const [out,...runs]=process.argv.slice(2);
assert(runs.length && [out,...runs].every(n=>/^[\w-]+$/.test(n)));
const dest=join('bench-out',out),sources=[],all=[],seen=new Map(),inputs=new Map(),variants={};
let repeats=0;
for(const name of runs){
  const dir=join('bench-out',name);
  const m=readJSON(join(dir,'manifest.json'));
  const raw=gunzipSync(readFileSync(join(dir,'rows.json.gz')));
  const rows=JSON.parse(raw);
  assert.equal(rows.length,m.inputs.length*Object.keys(m.config).length*(m.mode==='cost'?6:1));
  sources.push({name,mode:m.mode,rows:rows.length,sha256:sha(raw),code:m.code});
  for(const [key,value] of Object.entries(m.config)){
    if(variants[key]) assert.deepEqual(variants[key],value);
    variants[key]=value;
  }
  for(const input of m.inputs){
    const k=[m.mode,input.rate,input.id].join('/');
    if(inputs.has(k)) assert.deepEqual(inputs.get(k),input);
    inputs.set(k,input);
  }
  for(const x of rows){
    const r={...x,mode:m.mode};
    const k=[m.mode,r.rate,r.id,r.method].join('/');
    if(m.mode!=='cost' && seen.has(k)){
      assert.deepEqual(r,seen.get(k),'Non-repeating comparison '+k);
      repeats++;
    }else{
      if(m.mode!=='cost') seen.set(k,r);
      all.push({...r,run:name});
    }
  }
}
// The faster lag and harmonic calculations are intended to change cost
// only. Check the entire delivered stream including timestamps and bends.
let equivalent=0;
for(const r of seen.values()) if(r.method==='quick'){
  const old=seen.get([r.mode,r.rate,r.id,'phaseReset'].join('/'));
  if(!old) continue;
  assert.equal(r.hash,old.hash,'Optimized stream drift '+[r.mode,r.rate,r.id].join('/'));
  equivalent++;
}
mkdirSync(dest);
const group=(a,fields)=>{
  const g=new Map();
  for(const v of a){
    const k=fields.map(f=>v[f]).join('/');
    if(!g.has(k)) g.set(k,[]);
    g.get(k).push(v);
  }
  return [...g.values()];
};
const sum=(g,f)=>g.reduce((n,r)=>n+f(r),0);
const mean=a=>a.length?sum(a,v=>v)/a.length:null;
const ratio=(x,y)=>y?x/y:null;
const median=a=>{
  const sorted=a.slice().sort((x,y)=>x-y),i=sorted.length>>1;
  return !a.length?null:a.length%2?sorted[i]:(sorted[i-1]+sorted[i])/2;
};
function save(file,values){
  if(!values.length) return;
  const keys=Object.keys(values[0]);
  const lines=values.map(v=>keys.map(k=>{
    const x=v[k];
    if(typeof x==='number') {assert(Number.isFinite(x));return +x.toFixed(5);}
    assert(!String(x).includes(','));
    return x;
  }).join(','));
  writeFileSync(join(dest,file+'.csv'),[keys.join(','),...lines,''].join('\n'));
}
function aggregate(a,fields,metrics){
  return group(a,fields).map(g=>({...Object.fromEntries(fields.map(f=>[f,g[0][f]])),...metrics(g)}));
}
const metrics=g=>{
  const n=k=>sum(g,r=>r[k]);
  const delays=g.flatMap(r=>r.notes.filter(x=>x.matched).map(x=>x.signedDelayMs));
  const offs=g.flatMap(r=>r.notes.filter(x=>x.offErrorMs!=null).map(x=>x.offErrorMs));
  const attacks=n('attacks'),tp=n('tp'),fp=n('fp'),fn=n('fn');
  const seconds=n('seconds'),by30=sum(g,r=>r.timely[4]);
  return {clips:g.length,seconds,attacks,tp,fp,fn,precision:ratio(tp,tp+fp),recall:ratio(tp,attacks),
    fpMinute:60*fp/seconds,octaves:sum(g,r=>r.tags.octave),restarts:sum(g,r=>r.tags.retrigger),
    ...Object.fromEntries([5,10,15,20,30,50,80].map((d,i)=>['by'+d,sum(g,r=>r.timely[i])])),
    clean30:sum(g,r=>r.clean[4]),all30:ratio(by30,attacks),
    equalClip30:mean(g.filter(r=>r.attacks).map(r=>r.timely[4]/r.attacks)),
    pairN:n('pairN'),pairHits:n('pairHits'),pairNoExtra:sum(g,r=>r.fp?0:r.pairHits),
    med:median(delays),p95:percentile(delays,.95),offN:offs.length,offMedian:median(offs),
    offP95:percentile(offs.map(Math.abs),.95),early:sum(g,r=>r.tags.earlyOff),late:sum(g,r=>r.tags.lateOff),
    hanging:sum(g,r=>r.tags.hanging),open:n('open'),coverage:ratio(n('observed'),n('valid')),
    meanPitch95:mean(g.flatMap(r=>r.pitch95==null?[]:[r.pitch95])),swaps:n('swaps')};
};
const cases=all.filter(r=>['fixed','stress','overlap','challenge','interference','strings','transfer','audit','gestures','crossings','factors','arrivals','proofs','decays','sustains','rebuilds'].includes(r.mode));
const cols=['mode','rate','method'];
const active=aggregate(cases.filter(r=>r.attacks),cols,metrics);
const slices=aggregate(cases,[...cols,'slice'],metrics);
save('active',active);save('slices',slices);
save('takes',cases.map(r=>({mode:r.mode,rate:r.rate,method:r.method,id:r.id,...metrics([r]),motion:r.motion,stillMax:r.stillMax,hash:r.hash})));
const grid=cases.filter(r=>['grid','full','weak','absent'].includes(r.slice)).map(r=>{
  const [,key,offset,db,first]=r.id.split('_');
  return {...r,key,offset,db,first};
});
for(const field of ['offset','key','db','first']) save(field,aggregate(grid,[...cols,'slice',field],metrics));
const overlaps=cases.filter(r=>['overlap','challenge','strings','transfer'].includes(r.mode)&&r.slice!=='sustain');
const pairs=overlaps.filter(r=>r.attacks===2).map(r=>{
  const [,root,gap,level,first]=r.id.split('_');
  const interval=r.mode==='strings'?(gap==='2'?'12':'19'):gap;
  return {...r,root,interval,level,first};
});
const both=g=>({...metrics(g),
  both30:sum(g,r=>+(r.timely[4]===2)),
  both30NoExtra:sum(g,r=>+(r.timely[4]===2 && !r.fp)),
  both30WithReleases:sum(g,r=>+(r.timely[4]===2 && !r.fp && !r.tags.earlyOff &&
    !r.tags.lateOff && r.notes.every(n=>n.offErrorMs!=null)))});
for(const axis of [[],['root'],['interval'],['level'],['first']])
  save('simultaneous'+(axis.length?'-'+axis[0]:''),aggregate(pairs,[...cols,'slice',...axis],both));
const motion=cases.filter(r=>['strings','gestures','crossings'].includes(r.mode));
save('movement',aggregate(motion,[...cols,'slice'],g=>({
  ...both(g),motionClips:g.filter(r=>r.motion!=null).length,
  meanMotionRms:mean(g.flatMap(r=>r.motion==null?[]:[r.motion])),
  peakNeighbour:Math.max(0,...g.map(r=>r.stillMax??0)),
  highCoverage:sum(g,r=>+(r.valid>0 && r.observed>=.9*r.valid)),
  followed:sum(g,r=>+(r.timely[4]===r.attacks && !r.fp && !r.tags.earlyOff && !r.tags.lateOff &&
    !r.open && r.valid>0 && r.observed>=.9*r.valid && r.pitch95!=null && r.pitch95<=50 && !r.swaps))})));
// Count the actual second attack and report the corresponding negative
// beside it. Do not let two easy initial attacks dominate this comparison.
const gestures=cases.filter(r=>['gestures','crossings'].includes(r.mode) && r.slice.endsWith('Pick')).map(r=>{
  const id=r.id.replace('Pick','Hold'),kind=r.slice.slice(0,-4);
  const paired=seen.get([r.mode,r.rate,id,r.method].join('/'));
  const second=r.notes.find(n=>n.id==='pick1');
  assert(paired && second);
  const secondOnTime=second.matched && second.signedDelayMs<=30;
  return {...r,kind,interval:r.id.split('_')[3],paired,secondOnTime};
});
for(const axis of [[],['interval'],['kind']]) save('gestures'+(axis.length?'-'+axis[0]:''),
  aggregate(gestures,[...cols,...axis],g=>({
    pairs:g.length,second30:sum(g,r=>+r.secondOnTime),holdExtras:sum(g,r=>r.paired.fp),
    pickExtras:sum(g,r=>r.fp),cleanPair:sum(g,r=>+(r.timely[4]===3 && !r.fp && !r.paired.fp &&
      r.paired.timely[4]===2))
  })));
const repeatsOverBass=cases.filter(r=>r.mode!=='decays' &&
  ['damped','ring','repicks','tail','samePhase','newPhase','fixedPick','changedPick','flutterPick','glidePick','swellPick'].includes(r.slice))
  .map(r=>{
    const ref=inputs.get([r.mode,r.rate,r.id].join('/'));
    const upper=ref.notes.filter(n=>n.id!=='bass' && n.id!=='root').sort((a,b)=>a.on-b.on);
    const gap=r.slice==='repicks'?r.id.split('-')[1]:r.id.split('_')[2];
    const gaps=[];
    const find=n=>r.notes.find(m=>m.id===n.id);
    for(let j=1;j<upper.length;j++){
      const a=find(upper[j-1]),b=find(upper[j]);
      if(a.offErrorMs!=null && b.matched)
        gaps.push((b.d-upper[j-1].off)*1000/r.rate-a.offErrorMs);
    }
    return {...r,gap,gaps,tail:r.slice==='tail'?r.id.split('_')[3]:null};
  });
for(const axis of [[],['gap']]) save(axis.length?'picking-gap':'picking',
  aggregate(repeatsOverBass,[...cols,'slice',...axis],g=>{
    const bassHits=sum(g,r=>+r.notes.find(n=>n.id==='bass'||n.id==='root').matched);
    const bass30=sum(g,r=>+r.notes.some(n=>(n.id==='bass'||n.id==='root') && n.matched && n.signedDelayMs<=30));
    const gaps=g.flatMap(r=>r.gaps);
    return {...metrics(g),picks:sum(g,r=>r.attacks-1),pickHits:sum(g,r=>r.tp)-bassHits,
      adjacent:gaps.length,zeroGap:gaps.filter(v=>Math.abs(v)<.0001).length,
      gapMedian:median(gaps),gapP95:percentile(gaps,.95),
      pick30:sum(g,r=>r.timely[4])-bass30};
  }));
save('tails',aggregate(repeatsOverBass.filter(r=>r.slice==='tail'),[...cols,'tail'],g=>({
  ...metrics(g),picks:sum(g,r=>r.attacks-1),
  pick30:sum(g,r=>r.timely[4]-r.notes.filter(n=>n.key===36&&n.matched&&n.signedDelayMs<=30).length)})));

const dev=all.filter(r=>r.mode==='dev');
const byCard=aggregate(dev,['method','group'],g=>({clips:g.length,seconds:sum(g,r=>r.seconds),
  starts:sum(g,r=>r.starts),open:sum(g,r=>r.open),cues:sum(g,r=>r.near.length),
  nearby:sum(g,r=>r.near.filter(q=>q.n).length)}));
save('development',byCard);
save('development-clips',dev.map(r=>({method:r.method,id:r.id,starts:r.starts,open:r.open,cues:r.near.length,
  nearby:r.near.filter(q=>q.n).length,hash:r.hash})));
const costs=all.filter(r=>r.mode==='cost').map(r=>({...r,blocks:r.cost.blocks.join('-')}));
save('cost',aggregate(costs,['run','method','rate','blocks'],g=>{
  const hi=f=>Math.max(...g.map(r=>f(r.cost)));
  const callbacks=sum(g,r=>r.cost.callbacks);
  return {callbacks,meanUs:g.every(r=>r.cost.callbackUs!=null)?sum(g,r=>r.cost.callbackUs)/callbacks:null,
    peakClipP95:hi(c=>c.p95Us),p99:hi(c=>c.p99Us),maxUs:hi(c=>c.maxUs),
    widthMisses:sum(g,r=>r.cost.misses),late:sum(g,r=>r.cost.lateBlocks),backlog:hi(c=>c.maxBacklog),
    sampledRssDeltaMiB:hi(c=>c.sampledPeakRss-c.initialRss)/1048576,attacks:sum(g,r=>r.attacks),
    by30:sum(g,r=>r.timely[4]),extras:sum(g,r=>r.fp)};
}));
const comparator=variants.riseBank && Object.values(variants).some(v=>v.pair)?'riseBank':
  variants.control?'control':variants.phaseReset?'phaseReset':variants.verifiedStrike?'verifiedStrike':
  variants.reference?'reference':'guardedDelay';
const outcomes=cases.filter(r=>['decays','sustains','rebuilds','crossings','gestures','arrivals','factors','proofs'].includes(r.mode));
const complete=r=>+(r.timely[4]===r.attacks && !r.fp && !r.open && !r.tags.earlyOff && !r.tags.lateOff);
const timely=n=>+(n.matched && n.signedDelayMs<=30);
const accurate=n=>+(timely(n) && n.offErrorMs!=null && n.offErrorMs>=-20 && n.offErrorMs<=50);
const life=g=>{
  const notes=g.flatMap(r=>r.notes);
  const picks=notes.filter(n=>n.id==='next'||n.id==='pick1');
  const after=notes.filter(n=>n.id==='secondUpper');
  const bass=notes.filter(n=>n.id==='bass');
  return {...metrics(g),complete:sum(g,complete),released:sum(notes,accurate),
    picks:picks.length,pick30:sum(picks,timely),pickAndRelease:sum(picks,accurate),
    afterBass:after.length,afterBass30:sum(after,timely),afterBassAndRelease:sum(after,accurate),
    bass:bass.length,bassAndRelease:sum(bass,accurate)};
};
save('lifetimes',aggregate(outcomes,cols,life));
save('actions',aggregate(outcomes,[...cols,'slice'],life));
// Account for the last upper pick even when the earlier bass renewal
// was missed. Separately show the loss among still viable voice pairs.
const handoffs=outcomes.filter(r=>r.mode==='rebuilds' && r.slice==='pickHigh').map(r=>{
  const ref=inputs.get([r.mode,r.rate,r.id].join('/'));
  const note=id=>r.notes.find(n=>n.id===id);
  const alive=n=>timely(n) && n.d<ref.change && (n.offErrorMs==null ||
    ref.notes.find(x=>x.id===n.id).off+n.offErrorMs*r.rate/1000>=ref.change);
  const ready=!!(accurate(note('bass')) && alive(note('next')) && alive(note('upper')));
  return {...r,renewed:timely(note('next')),ready,lateUpper:note('upper').offErrorMs>50,
    lastPick:timely(note('secondUpper'))};
});
save('handoffs',aggregate(handoffs,cols,g=>({
  attempts:g.length,renewed:sum(g,x=>x.renewed),ready:sum(g,x=>+x.ready),
  lastPick:sum(g,x=>x.lastPick),readyHit:sum(g,x=>x.ready*x.lastPick),
  readyLateOff:sum(g,x=>+(x.ready && x.lateUpper))
})));
const pairedChanges=[];
for(const rows of group(outcomes.filter(x=>x.mode==='decays'&&x.method!==comparator),cols)){
  const parent=x=>inputs.get([x.mode,x.rate,x.id].join('/')).group;
  const clusters=group(rows.map(x=>({...x,parent:parent(x)})),['parent']);
  const changes=[];
  for(const family of clusters){
    const before=family.map(r=>seen.get([r.mode,r.rate,r.id,comparator].join('/')));
    if(before.some(r=>!r)) continue;
    const a=life(before),b=life(family);
    changes.push([(b.complete-a.complete)/family.length,(b.pick30-a.pick30)/a.picks,b.fp-a.fp]);
  }
  if(!changes.length) continue;
  for(const [i,metric] of ['complete','pick30','extrasPerParent'].entries()){
    const rng=random(77667),v=changes.map(t=>t[i]);
    const dist=Array.from({length:10000},()=>mean(v.map(()=>v[Math.floor(rng()*v.length)])));
    pairedChanges.push({rate:rows[0].rate,method:rows[0].method,metric,parents:v.length,
      mean:mean(v),lo:percentile(dist,.025),hi:percentile(dist,.975)});
  }
}
save('paired-decays',pairedChanges);
const entries=cases.filter(r=>['factors','arrivals','proofs'].includes(r.mode)).map(r=>{
  const ref=inputs.get([r.mode,r.rate,r.id].join('/'));
  const upper=r.notes.find(n=>n.id==='upper');
  const clean=r.timely[4]===r.attacks && !r.fp && !r.open && !r.tags.earlyOff && !r.tags.lateOff;
  return {...r,db:ref.db,interval:ref.interval,first:ref.first,
    family:ref.group??String(ref.notes[0].key),
    hit:+(upper?.signedDelayMs<=30),target:+!!upper,cleanClip:+clean};
});
function entryMetrics(g){
  const hit=k=>sum(g,r=>+(r.entry?.[k]>0));
  return {...metrics(g),targets:sum(g,r=>r.target),upper30:sum(g,r=>r.hit),
    cleanClips:sum(g,r=>r.cleanClip),proposal:hit('proposal'),periodic:hit('periodic'),
    eligible:hit('eligible'),riseRejected:hit('rejected')};
}
for(const axis of [[],['db'],['interval'],['first']]) save('entries'+(axis.length?'-'+axis[0]:''),
  aggregate(entries,[...cols,'slice',...axis],entryMetrics));
// Re-use of phase seeds, levels and both release orders is not independent.
// Resample whole parent groups. The factor screen has just three roots.
const arrivalBands=[];
for(const rows of group(entries.filter(r=>r.mode==='arrivals' && r.method!==comparator),cols)){
  const units=group(rows,['family']).map(f=>{
    const base=f.map(r=>seen.get([r.mode,r.rate,r.id,comparator].join('/')));
    if(base.some(r=>!r)) return null;
    const before=sum(base,r=>+(r.notes.find(n=>n.id==='upper')?.signedDelayMs<=30));
    return [(sum(f,r=>r.hit)-before)/sum(f,r=>r.target),sum(f,r=>r.fp)-sum(base,r=>r.fp)];
  }).filter(Boolean);
  if(!units.length) continue;
  const {rate,method}=rows[0];
  for(const [i,metric] of ['upper30','extrasPerParent'].entries()){
    const v=units.map(u=>u[i]),rng=random(889071);
    const dist=Array.from({length:10000},()=>mean(v.map(()=>v[Math.floor(rng()*v.length)])));
    arrivalBands.push({rate,method,metric,parents:v.length,mean:mean(v),
      lo:percentile(dist,.025),hi:percentile(dist,.975)});
  }
}
save('paired-arrivals',arrivalBands);
// Keep all movements, tempos and their matching sustained controls for
// the same bass/interval together, including repeated negative waveforms.
const contrasts=[];
for(const rows of group(gestures.filter(r=>r.method!==comparator),cols)){
  const units=[];
  for(const family of group(rows.map(r=>({...r,root:r.id.split('_')[1]})),['root','interval'])){
    const delta=[];
    for(const r of family){
      const a=seen.get([r.mode,r.rate,r.id,comparator].join('/'));
      const hold=seen.get([r.mode,r.rate,r.paired.id,comparator].join('/'));
      if(!a || !hold) continue;
      const second=a.notes.find(n=>n.id==='pick1');
      delta.push([+r.secondOnTime-+(second.matched && second.signedDelayMs<=30),
        r.fp+r.paired.fp-a.fp-hold.fp]);
    }
    if(delta.length) units.push([0,1].map(k=>mean(delta.map(d=>d[k]))));
  }
  if(!units.length) continue;
  const {rate,method,mode}=rows[0];
  for(const [k,metric] of ['second30','extrasPerPair'].entries()){
    const rng=random(59103),v=units.map(u=>u[k]);
    const dist=Array.from({length:10000},()=>mean(v.map(()=>v[Math.floor(rng()*v.length)])));
    contrasts.push({mode,rate,method,metric,families:v.length,
      mean:mean(v),lo:percentile(dist,.025),hi:percentile(dist,.975)});
  }
}
save('paired-gestures',contrasts);
const baseline=cases.filter(r=>r.method===comparator && r.attacks);
const deltas=[];
for(const a of baseline){
  const family=a.slice==='grid'?'grid':a.slice==='stress'&&a.id.startsWith('phase-')?'phase':
    a.id.startsWith('S01-')?'S01':a.id.startsWith('S02-')?'S02':a.mode==='stress'?a.slice:a.id;
  for(const m of Object.keys(variants)){
    const b=seen.get([a.mode,a.rate,a.id,m].join('/'));
    if(!b||m===a.method) continue;
    deltas.push({mode:a.mode,rate:a.rate,method:m,family,id:a.id,cleanDelta:(b.clean[4]-a.clean[4])/a.attacks,
      fpDelta:b.fp-a.fp,pairDelta:a.pairN?b.pairHits-a.pairHits:null});
  }
}
save('delta-against-'+(comparator==='guardedDelay'?'delay':comparator),deltas);
const bands=[];
for(const g of group(deltas,cols)) for(const metric of ['cleanDelta','fpDelta','pairDelta']){
  const valid=g.filter(d=>d[metric]!=null && d.mode==='fixed');
  if(!valid.length) continue;
  const units=group(valid,['family']).map(f=>mean(f.map(v=>v[metric])));
  const rng=random(6614);
  const dist=Array.from({length:10000},()=>mean(units.map(()=>units[Math.floor(rng()*units.length)])));
  bands.push({rate:g[0].rate,method:g[0].method,metric,clips:valid.length,families:units.length,
    mean:mean(units),lo:percentile(dist,.025),hi:percentile(dist,.975)});
}
save('paired-families',bands);
// The two partners of a synthetic parent are correlated. Resample the
// parent with both partners intact, and never pool sample rates.
const transferBands=[];
for(const rows of group(pairs.filter(r=>r.mode==='transfer' && r.method!==comparator),['rate','method'])){
  const clustered=group(rows.map(r=>({...r,parent:[r.slice,r.root,r.id.split('_').at(-1)].join('/')})),['parent']);
  const rng=random(83712);
  const success=r=>+(r.timely[4]===2 && r.fp===0);
  const delta=clustered.map(g=>mean(g.map(r=>{
    const a=seen.get([r.mode,r.rate,r.id,comparator].join('/'));
    return a?success(r)-success(a):null;
  }).filter(x=>x!=null))).filter(x=>x!=null);
  if(!delta.length) continue;
  const dist=Array.from({length:10000},()=>mean(delta.map(()=>delta[Math.floor(rng()*delta.length)])));
  transferBands.push({rate:rows[0].rate,method:rows[0].method,parents:delta.length,mean:mean(delta),
    lo:percentile(dist,.025),hi:percentile(dist,.975)});
}
save('paired-parents',transferBands);
const summary={sources,variants,comparator,repeats,equivalent,unique:all.length};
writeFileSync(join(dest,'index.json'),JSON.stringify(summary,null,2));
console.log({repeats,equivalent,unique:all.length});
for(const r of active.filter(r=>r.mode==='fixed'&&r.rate===48000)){
  console.log(r.method,r.tp,r.fp,r.by30,r.clean30,r.pairHits,r.pairNoExtra,r.early,r.late);
}
