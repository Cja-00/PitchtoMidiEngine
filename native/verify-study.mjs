// A schedule and voice-lifecycle test independent of the VST3 wrapper.
// Run after building replay-native. Output stays under bench-out.
import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {sha} from '../bench/audio.mjs';
import {rebuilds} from '../bench/duet-cases.mjs';
import {variations} from '../bench/reprise-cases.mjs';
import {trials} from '../bench/trials.mjs';
import {audit} from '../bench/string-cases.mjs';
import {validate} from '../bench/score.mjs';
import {run,deliver,exe} from './screen.mjs';

const name=process.argv[2];
const p6=process.argv[3]==='--p6';
assert(process.argv.length===(p6?4:3));
const modes=p6?[13]:[1,4,5];
assert(name&&/^[\w-]+$/.test(name));
const dir='bench-out/'+name;
mkdirSync(dir);
const build=sha(readFileSync(exe));
const cases=[];
for(const rate of [48000,44100]){
  const chosen=[];
  for(const c of rebuilds(rate))if(c.ref.group==='36_19_-10')chosen.push(c);
  assert.equal(chosen.length,5);
  for(const c of chosen)assert.deepEqual(c.audio.slice(0,c.ref.change),chosen[0].audio.slice(0,c.ref.change));
  const prefix=new Map();
  for(const {ref,audio} of variations(rate)){
    validate(ref);
    const hash=sha(Buffer.from(audio.buffer,0,ref.change*8));
    if(prefix.has(ref.group))assert.equal(hash,prefix.get(ref.group));
    prefix.set(ref.group,hash);
    if(ref.slice==='third'&&ref.db===-8)chosen.push({audio,ref});
  }
  assert.equal(prefix.size,24);
  for(const gen of [trials,audit])for(const c of gen(rate)){
    if(['S02-noise','silence','dense','S02-bend','changedPick_50_67_7'].includes(c.ref.id))chosen.push(c);
  }
  assert.equal(chosen.length,11);
  for(const c of chosen)cases.push({ref:c.ref,audio:Float64Array.from(c.audio,Math.fround)});
}
// Drop arbitrary ID offsets across resets, keeping the ID equivalence relation.
function normalized(raw){
  const ids=new Map();
  return raw.map(([u,k,ch,v,vel,id])=>{
    if(!ids.has(id))ids.set(id,ids.size+1);
    return [u,k,ch,v,vel,ids.get(id)];
  });
}
const rows=[],seen=new Map(),prefixes=new Map();
for(const order of [1,-1]){
  const inputs=order===1?cases:[...cases].reverse();
  for(const mode of order===1?modes:modes.toReversed())for(const width of [32,64,128,256,0]){
    const outputs=run(inputs,mode,width);
    for(const [i,{events:raw,...cost}] of outputs.entries()){
      const item=inputs[i],{rate,id,slice,change}=item.ref;
      deliver(item,raw,width);
      const events=normalized(raw),hash=sha(JSON.stringify(events));
      const key=[mode,rate,id].join('/');
      if(seen.has(key))assert.equal(hash,seen.get(key),key);
      seen.set(key,hash);
      if(id==='silence')assert.deepEqual(raw,[]);
      if(item.ref.group==='36_19_-10'){
        const prefix=events.filter(([u])=>u<change);
        const k=mode+'/'+rate;
        if(prefixes.has(k))assert.deepEqual(prefix,prefixes.get(k));
        prefixes.set(k,prefix);
        if(mode>=4){
          const on=events.filter(e=>e[1]===0),off=events.filter(e=>e[1]===1);
          assert.deepEqual(on.map(e=>e[3]),slice==='pickHigh'?[36,55,36,55]:[36,55,36]);
          assert.deepEqual(on.map(e=>e[2]),slice==='pickHigh'?[2,3,2,3]:[2,3,2]);
          assert.equal(new Set(on.map(e=>e[5])).size,on.length);
          assert.equal(off.length,on.length);
          for(const [j,n] of on.entries()){
            const end=off.find(e=>e[5]===n[5]);
            assert(end&&end[2]===n[2]&&end[3]===n[3]&&end[0]>n[0]);
            if(j>=2){
              const old=off.find(e=>e[5]===on[j-2][5]);
              assert.equal(old[0],n[0]);
              assert(events.indexOf(old)<events.indexOf(n));
            }
            const note=item.ref.notes[j];
            assert(end[0]>=note.off-.02*rate&&end[0]<=note.off+.05*rate);
          }
        }
      }
      rows.push({order,mode,width,rate,id,hash,...cost});
    }
  }
}
assert.equal(build,sha(readFileSync(exe)));
writeFileSync(dir+'/verify.json',JSON.stringify({build,rows}));
for(const mode of modes){
  const a=rows.filter(x=>x.mode===mode);
  const sum=k=>a.reduce((t,v)=>t+v[k],0);
  console.log(mode,a.length,'replays',sum('blocks'),'blocks',sum('misses'),'over budget, mean us',
    (sum('us')/sum('blocks')).toFixed(2),'worst clip p99',Math.max(...a.map(x=>x.p99)),'peak',Math.max(...a.map(x=>x.peak)));
}
