// Compare offline screens only on complete, paired, identical inputs.
import assert from 'node:assert/strict';
import {readJSON,random} from '../bench/audio.mjs';
import {percentile} from '../bench/score.mjs';

const [first,second,...names]=process.argv.slice(2);
assert([first,second].every(k=>/^(?:[0-9]|1[0-5])$/.test(k))&&first!==second&&names.length);
const sessions=names.map(name=>{
  assert(/^[\w-]+$/.test(name));
  return readJSON('bench-out/'+name+'/screen.json');
});
assert.equal(new Set(sessions.map(x=>x.build)).size,1,'Do not pool different binaries');
const rows=sessions.flatMap(s=>s.rows);
const sum=(xs,f)=>xs.reduce((s,x)=>s+f(x),0);
const fmt=x=>x==null?'n/a':x.toFixed(2);
const key=x=>[x.set,x.rate,x.id].join('/');
function stats(g){
  const delays=g.flatMap(x=>x.perNote.filter(n=>n.matched).map(n=>Math.max(0,n.signedDelayMs)));
  const pitch=g.map(x=>x.expression.p95AbsCents).filter(x=>x!=null);
  const n=k=>sum(g,x=>x[k]);
  const ratio=(a,b)=>100*sum(g,x=>x.expression[a])/sum(g,x=>x.expression[b]);
  return [n('complete'),n('by30'),n('attacks'),n('extra'),n('miss'),n('early'),n('late'),n('open'),
    fmt(percentile(delays,.5)),fmt(percentile(delays,.95)),fmt(ratio('observedFrames','validFrames')),
    fmt(percentile(pitch,.5)),sum(g,x=>x.expression.swaps)].join(' ');
}
// Each parent contributes equally. Never bootstrap the DI remixes, which
// share source material across the apparent groups.
function interval(a,b){
  const groups=new Map();
  for(let i=0;i<a.length;i++){
    const key=a[i].group;
    assert(key&&key===b[i].group);
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(b[i].complete-a[i].complete);
  }
  const means=[...groups.values()].map(g=>sum(g,x=>x)/g.length);
  const seed=184421,rng=random(seed);
  const average=fn=>100*sum(means,fn)/means.length;
  const draws=Array.from({length:10000},()=>average(()=>means[Math.floor(rng()*means.length)]));
  return [means.length,average(x=>x),percentile(draws,.025),percentile(draws,.975)].map(fmt).join(' ');
}

console.log('complete timely attacks extra missed early late open matched-p50-ms p95-ms coverage-% median-clip-p95-cents swaps');
for(const set of new Set(rows.map(x=>x.set)))for(const rate of [48000,44100]){
  const group=mode=>rows.filter(x=>x.rate===rate&&x.set===set&&x.mode===Number(mode))
    .sort((a,b)=>a.id.localeCompare(b.id));
  const a=group(first),b=group(second);
  if(!a.length&&!b.length)continue;
  assert.equal(new Set(a.map(key)).size,a.length,'Duplicate comparisons');
  assert.deepEqual(a.map(key),b.map(key),'Missing comparison partner');
  let changed=0;
  a.forEach((x,i)=>{
    assert.equal(x.tap,b[i].tap,key(x));
    assert.deepEqual(x.intended,b[i].intended,key(x));
    if(x.eventHash!==b[i].eventHash)changed++;
  });
  console.log(set,rate,a.length,'changed',changed);
  if(set==='dev')continue;
  console.log(first,stats(a));
  console.log(second,stats(b));
  if(['variations','rebuilds','decays'].includes(set))
    console.log('parent count, mean change in complete %, descriptive interval',interval(a,b));
}
