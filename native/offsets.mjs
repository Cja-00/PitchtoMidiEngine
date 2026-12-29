// Change source alignment and gain separately. Derivatives share parents.
import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {rebuilds} from '../bench/duet-cases.mjs';
import {sha} from '../bench/audio.mjs';
import {exe,measure,run,report} from './screen.mjs';
const name=process.argv[2];
const p6=process.argv[3]==='--p6';
assert(process.argv.length===(p6?4:3));
const modes=p6?[0,5,13]:[1,5];
assert(name&&/^[\w-]+$/.test(name));
const dir='bench-out/'+name,build=sha(readFileSync(exe)),rows=[];
mkdirSync(dir);
for(const rate of [48000,44100]){
  const parents=Array.from(rebuilds(rate)).filter(c=>
    ['36_19_-10','41_12_-17','47_7_-10'].includes(c.ref.group));
  assert.equal(parents.length,15);
  for(const [offset,db] of [[0,0],[3,0],[31,0],[61,0],[0,6],[0,-12]]){
    const items=parents.map(({ref,audio})=>{
      const x=new Float64Array(audio.length+offset);
      for(let i=0;i<audio.length;i++)x[i+offset]=Math.fround(audio[i]*10**(db/20));
      assert(x.every(v=>Math.abs(v)<1));
      const notes=ref.notes.map(n=>({...n,on:n.on+offset,off:n.off+offset}));
      return {audio:x,ref:{...ref,frames:x.length,change:ref.change+offset,notes}};
    });
    for(const mode of modes){
      const data=run(items,mode),prefixes=new Map();
      for(const [i,item] of items.entries()){
        const {ref}=item;
        const prefix=data[i].events.filter(e=>e[0]<ref.change).map(e=>e.slice(0,5));
        if(prefixes.has(ref.group))assert.deepEqual(prefix,prefixes.get(ref.group));
        prefixes.set(ref.group,prefix);
        rows.push({...measure(item,data[i],mode,'offsets'),offset,db});
      }
    }
  }
  for(const mode of modes)report(rows.filter(r=>r.mode===mode&&r.rate===rate));
}
assert.equal(build,sha(readFileSync(exe)));
writeFileSync(dir+'/offsets.json',JSON.stringify({build,rows}));
