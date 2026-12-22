// Authorized development cards only. Separate cutoff from a failure to release.
// The silence extension must never change the original event prefix.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {cards} from '../bench/cards.mjs';
import {sha} from '../bench/audio.mjs';
const name=process.argv[2];
assert(name&&/^[\w-]+$/.test(name));
const dir=join('bench-out',name),exe='bench-out/native/replay-native.exe',rate=48000;
mkdirSync(dir);
const rows=[],build=sha(readFileSync(exe));
for(const c of cards()){
  const audio=Float64Array.from(c.audio,Math.fround),n=audio.length;
  for(const mode of [0,1]){
    const chunks=[];
    for(const pad of [0,rate*2]){
      chunks.push(Buffer.from(new Int32Array([rate,n+pad,mode,pad?0:64]).buffer),Buffer.from(audio.buffer));
      if(pad)chunks.push(Buffer.alloc(pad*8));
    }
    const run=spawnSync(exe,[],{input:Buffer.concat(chunks),maxBuffer:8*1024*1024});
    assert.equal(run.status,0,run.stderr?.toString());
    const [before,after]=run.stdout.toString().trim().split(/\r?\n/).map(s=>JSON.parse(s).events);
    const noIDs=a=>a.map(e=>e.slice(0,5));
    assert.deepEqual(noIDs(after.filter(e=>e[0]<n)),noIDs(before));
    const open=a=>a.reduce((s,e)=>s+(e[1]===0)-(e[1]===1),0);
    const tail=after.filter(e=>e[0]>=n);
    rows.push({id:(c.ref??c.meta).id,mode,open:open(before),remaining:open(after),
      newStarts:tail.filter(e=>e[1]===0).length,lastOffMs:Math.max(0,...tail.filter(e=>e[1]===1).map(e=>1000*(e[0]+1-n)/rate)),tail});
  }
}
assert.equal(build,sha(readFileSync(exe)));
writeFileSync(join(dir,'release.json'),JSON.stringify({build,rows}));
for(const mode of [0,1]){
  const g=rows.filter(x=>x.mode===mode),sum=k=>g.reduce((s,x)=>s+x[k],0);
  console.log(mode,g.length,'cards, open at cut',sum('open'),'new starts',sum('newStarts'),
    'open after 2 s',sum('remaining'),'latest off ms',Math.max(...g.map(x=>x.lastOffMs)));
  if(sum('remaining'))process.exitCode=1;
}
