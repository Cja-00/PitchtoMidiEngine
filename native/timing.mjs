// Unpaced Windows smoke screen. Every process call includes a full block,
// with zero padding after the last input. Compare only the shared prefix.
import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import os from 'node:os';
import assert from 'node:assert/strict';
import {sha} from '../bench/audio.mjs';
import {trials} from '../bench/trials.mjs';
import {audit} from '../bench/string-cases.mjs';
import {decays,rebuilds} from '../bench/duet-cases.mjs';

const name=process.argv[2];
assert(name&&/^[\w-]+$/.test(name),'Supply a new output directory name');
const root='bench-out/native/',dir='bench-out/'+name;
const plugin=root+'PitchtoMidiEngine.vst3/Contents/x86_64-win/PitchtoMidiEngine.vst3';
const host=root+'host-test.exe',build=sha(readFileSync(plugin));
const ids=['silence','S01-alone','S01-48-upper','S01-55-bass','S02-bend','S02-noise','repeats',
  'dense','bassPick_36_19_-15','pickHigh_47_19_-10','changedPick_50_67_7','dip_50_19_-21'];
const jobs=[],rows=[],seen=new Map();
for(const rate of [48000,44100]){
  const pool=new Map();
  for(const suite of [trials,decays,rebuilds,audit])for(const c of suite(rate)){
    const id=(c.ref??c.meta).id;
    if(ids.includes(id))pool.set(id,Buffer.from(Float32Array.from(c.audio).buffer));
  }
  assert.equal(pool.size,ids.length);
  for(const mode of [0,1])for(const width of [32,64,128,256,0])
    for(const id of ids)jobs.push({rate,mode,width,id,audio:pool.get(id)});
}
mkdirSync(dir);
for(const pass of [1,2]){
  if(pass===2)jobs.reverse();
  const input=Buffer.concat(jobs.flatMap(({rate,mode,width,audio})=>
    [Buffer.from(new Int32Array([rate,audio.length/4,mode,width]).buffer),audio]));
  const run=spawnSync(host,[plugin,'--timing'],{input,maxBuffer:64*1024*1024});
  if(run.error)throw run.error;
  assert.equal(run.status,0,run.stderr.toString());
  const data=run.stdout.toString().trim().split(/\r?\n/).map(s=>JSON.parse(s));
  assert.equal(data.length,jobs.length);
  data.forEach(({events,...timing},i)=>{
    const {rate,mode,width,id,audio}=jobs[i],key=[rate,mode,id].join('/');
    const hash=sha(JSON.stringify(events));
    if(seen.has(key))assert.equal(hash,seen.get(key),key+' schedule mismatch');
    seen.set(key,hash);
    rows.push({pass,rate,mode,width,id,input:sha(audio),hash,...timing});
  });
}
assert.equal(sha(readFileSync(plugin)),build);
writeFileSync(dir+'/timing.json',JSON.stringify({build,host:sha(readFileSync(host)),cpu:os.cpus()[0].model,
  windows:os.release(),node:process.version,rows}));
for(const width of [32,64,128,256,0]){
  const g=rows.filter(x=>x.width===width);
  const sum=k=>g.reduce((s,x)=>s+x[k],0),max=k=>Math.max(...g.map(x=>x[k]));
  console.log(width||'variable',sum('blocks'),'blocks',sum('misses'),'over budget',
    'mean %',(sum('us')/g.reduce((s,x)=>s+1e4*x.samples/x.rate,0)).toFixed(2),
    'max clip p99 us',max('p99'),'peak us',max('peak'),'worst ratio',max('worstRatio'));
}
console.log(rows.length,'passes, identical event streams across schedules. Host peak working set bytes',
  Math.max(...rows.map(x=>x.peakHostBytes)));
