import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import assert from 'node:assert/strict';
import {random,readJSON,sha} from './audio.mjs';
import {percentile,deadlines} from './score.mjs';

const folder=process.argv[2];
assert(/^[\w-]+$/.test(folder));
const root=join('bench-out',folder),manifest=readJSON(join(root,'manifest.json'));
const reports=process.argv[3];
if(reports) assert(/^[\w-]+$/.test(reports));
const output=reports?join(root,reports):root;
if(reports) mkdirSync(output);
const rows=JSON.parse(gunzipSync(readFileSync(join(root,'rows.json.gz'))));
const {base,mode,methods}=manifest;
const metric=(a,b)=>b?a/b:null;
const round=x=>typeof x==='number'?+x.toFixed(4):x;
const sum=(a,f)=>a.reduce((s,v)=>s+f(v),0);
const mean=a=>metric(sum(a,x=>x),a.length);
const max=a=>a.length?Math.max(...a):null;
function median(list){
  list.sort((a,b)=>a-b);
  const i=Math.floor(list.length/2);
  return !list.length?null:list.length%2?list[i]:(list[i-1]+list[i])/2;
}
function by(array,columns){
  const map=new Map();
  for(const r of array){
    const k=columns.map(c=>r[c]).join('|');
    if(!map.has(k)) map.set(k,[]);
    map.get(k).push(r);
  }
  return [...map.values()];
}
function csv(file,values){
  if(!values.length) return;
  const keys=Object.keys(values[0]);
  const lines=values.map(row=>keys.map(k=>round(row[k])).join(','));
  writeFileSync(join(output,file+'.csv'),[keys.join(','),...lines,''].join('\n'),{flag:'wx'});
}
const totals=g=>{
  const {method,variant,threshold,rate}=g[0];
  const count=k=>sum(g,r=>r[k]);
  const minutes=count('frames')/rate/60;
  const attacks=count('attacks'),tp=count('tp'),fp=count('fp'),fn=count('fn');
  assert.equal(tp+fn,attacks);
  const tags=k=>sum(g,r=>r.tags[k]);
  const delays=g.flatMap(r=>r.delays),offs=g.flatMap(r=>r.offs);
  const values=k=>g.map(r=>r[k]).filter(x=>x!=null);
  const attribution=g.flatMap(r=>r.attribution??[]);
  const n30=countAt(g,4);
  return {rate,method,variant,threshold,takes:g.length,minutes,attacks,tp,fp,fn,
    tp25:g[0].tp25==null?null:count('tp25'),tp50ms:g[0].tp50ms==null?null:count('tp50ms'),
    pairN:sum(g,r=>r.id==='repeats'?0:r.eligible),pairHits:sum(g,r=>r.id==='repeats'?0:r.joint),
    precision:metric(tp,tp+fp),recall:metric(tp,attacks),f1:metric(2*tp,2*tp+fp+fn),
    fpMin:fp/minutes,octaves:tags('octave'),thirds:tags('thirdPartial'),retrigger:tags('retrigger'),
    wrongFirst:tags('wrongFirst'),eligible:count('eligible'),joint:count('joint'),
    ...Object.fromEntries(deadlines.map((ms,i)=>['by'+ms,countAt(g,i)])),
    clean30:sum(g,r=>r.clean[4]),all30:metric(n30,attacks),
    equalTake30:mean(g.filter(r=>r.attacks).map(r=>r.timely[4]/r.attacks)),
    medianMs:median(delays),p95Ms:percentile(delays,.95),offN:offs.length,offMedian:median(offs),
    offAbs95:percentile(offs.map(Math.abs),.95),early:tags('earlyOff'),late:tags('lateOff'),
    hanging:tags('hanging'),open:count('open'),issues:count('issues'),swaps:count('swaps'),
    meanTakeCoverage:mean(values('coverage')),meanTakeP95Cents:mean(values('pitch95')),
    motionRmsMean:mean(values('motion')),stillMax:max(values('stillMax')),
    ...Object.fromEntries(['proposed','listed','supported','delivered'].map(field=>
      [field,attribution.length?attribution.filter(a=>a[field]).length:null]))};
};
function countAt(group,i){return sum(group,r=>r.timely[i]);}
function collect(g,cols=['rate','method','variant','threshold']){
  return by(g,cols).map(group=>({...Object.fromEntries(cols.map(c=>[c,group[0][c]])),...totals(group)}));
}
function interval(groups){
  const rng=random(514);
  const means=Array.from({length:10000},()=>mean(groups.map(()=>groups[Math.floor(rng()*groups.length)])));
  return [percentile(means,.025),percentile(means,.975)];
}
function family(id){
  if(id.startsWith('S01-')) return 'S01';
  if(id.startsWith('S02-bend') || id==='S02-vibrato') return 'motion';
  if(id.startsWith('grid_')) return 'grid';
  if(id.startsWith('phase-')) return 'phase';
  return id;
}
function paired(){
  const deltas=[],bands=[];
  for(const rate of [48000,44100]){
    const group=rows.filter(r=>r.rate===rate && r.threshold===base.threshold);
    const alternatives=mode==='policy'?['confirm4','grace10']:['coherence','novelty'];
    const pairs=mode!=='frozen'
      ?methods.flatMap(m=>alternatives.map(v=>[m,'base',m,v]))
      :[...['M','B','C'].map(m=>['A','feedback',m,'feedback']),
        ...['A','B','C'].map(m=>[m,'frozen',m,'feedback'])];
    for(const [a,v,b,u] of pairs){
      const left=group.filter(r=>r.method===a && r.variant===v);
      const right=group.filter(r=>r.method===b && r.variant===u);
      const name=b+'-'+u+'_minus_'+a+'-'+v;
      const differences=left.map(x=>{
        const y=right.find(r=>r.id===x.id);
        assert(y && x.attacks===y.attacks && x.eligible===y.eligible);
        const d={rate,name,id:x.id,family:family(x.id),timely30:metric(y.timely[4]-x.timely[4],x.attacks),
          n30:y.timely[4]-x.timely[4],extraStarts:y.fp-x.fp,joint:y.joint-x.joint,
          jointN:x.eligible,pairDelta:x.eligible===1?y.joint-x.joint:null,streamChanged:x.events!==y.events};
        deltas.push(d);
        return d;
      });
      for(const field of ['timely30','extraStarts','pairDelta']){
        const eligible=differences.filter(r=>r[field]!=null && (field!=='joint'||r.jointN));
        const units=by(eligible,['family']).map(g=>mean(g.map(r=>r[field])));
        const [lo,hi]=interval(units);
        bands.push({rate,name,field,families:units.length,clips:eligible.length,
          equalFamilyDelta:mean(units),lo,hi});
      }
    }
  }
  csv('paired',deltas);csv('descriptive',bands);
}
if(mode==='dev'){
  assert.equal(rows.length,85*4);
  const summary=by(rows,['card','method']).map(g=>{
    const cues=g.flatMap(r=>r.cues);
    const starts=sum(g,r=>r.starts);
    return {card:g[0].card,method:g[0].method,clips:g.length,seconds:sum(g,r=>r.frames/r.rate),
      cues:cues.length,starts,nearPitchInList:cues.filter(q=>q.seen).length,
      nearKeyOn:cues.filter(q=>q.nearbyOns).length};
  });
  csv('diagnostics',summary);
  csv('clips',rows.map(r=>({id:r.id,method:r.method,seconds:r.frames/r.rate,starts:r.starts,
    cues:r.cues.length,nearPitchInList:r.cues.filter(q=>q.seen).length,nearKeyOn:r.cues.filter(q=>q.nearbyOns).length})));
  console.table(summary.filter(r=>['N01','N03','N04','N07'].includes(r.card)));
  console.table(rows.filter(r=>r.id==='Z01-idle-30s').map(r=>({method:r.method,starts:r.starts})));
}else if(mode==='cost'){
  assert.equal(rows.length,192);
  for(const r of rows) r.blocks=r.cost.blocks.join('-');
  const summary=by(rows,['rate','method','blocks']).map(g=>{
    const {rate,method,blocks}=g[0];
    const costs=g.map(r=>r.cost);
    const width=costs[0].blocks.length===1?+blocks:null;
    const p99=max(costs.map(c=>c.p99Us));
    const traced=g.filter(r=>r.withTrace);
    return {rate,method,blocks,callbacks:sum(costs,c=>c.callbacks),worstClipP99Us:p99,
      halfBudgetUs:width?width*5e5/rate:null,maxUs:max(costs.map(c=>c.maxUs)),
      late:sum(costs,c=>c.lateBlocks),misses:sum(costs,c=>c.misses),
      maxBacklogSamples:max(costs.map(c=>c.maxBacklog)),maxRssDeltaMiB:max(g.map(r=>r.increment))/1048576,
      cpuMs:sum(costs,c=>(c.cpuUs.user+c.cpuUs.system)/1000),
      withTraceP99:max(traced.map(r=>r.withTrace.p99Us)),by30:countAt(g,4),attacks:sum(g,r=>r.attacks),fp:sum(g,r=>r.fp)};
  });
  csv('cost',summary);
  console.table(summary.filter(r=>r.blocks==='64').map(r=>({m:r.method,hz:r.rate,p99:round(r.worstClipP99Us),max:round(r.maxUs),misses:r.misses,late:r.late})));
}else{
  assert.equal(rows.length,224*(mode==='frozen'?85:methods.length*3));
  const active=rows.filter(r=>r.attacks);
  const summary=collect(active);
  csv('active',summary);
  csv('slices',collect(rows,['slice','rate','method','variant','threshold']));
  csv('noise',collect(rows.filter(r=>!r.attacks),['id','rate','method','variant','threshold']));
  csv('takes',rows.filter(r=>r.threshold===base.threshold).map(r=>({id:r.id,...totals([r])})));
  const grid=rows.filter(r=>r.slice==='grid');
  for(const r of grid){
    const [,pitch,offset,db,first]=r.id.split('_');
    Object.assign(r,{pitch,offset,db,first});
  }
  for(const field of ['first','pitch','db','offset']) csv('grid-'+field,collect(grid,[field,'rate','method','variant','threshold']));
  paired();
  console.table(summary.filter(r=>r.rate===48000 && [base.threshold,.8].includes(r.threshold) && r.variant!=='frozen')
    .map(r=>({method:r.method,variant:r.variant,t:r.threshold,N:r.attacks,fp:r.fp,fpMin:round(r.fpMin),tp:r.tp,by30:r.by30,joint:r.joint})));
}
console.log(mode,rows.length,sha(JSON.stringify(manifest.code)));
