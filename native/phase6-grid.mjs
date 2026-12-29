// P6 Windows wrapper. Test block alignment, truncation and different futures.
// No audio driver needed. Run from the repository root.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';
import {strings} from '../bench/string-cases.mjs';
import {rebuilds} from '../bench/duet-cases.mjs';
import {sha} from '../bench/audio.mjs';
import {decode,score} from '../bench/score.mjs';

const [name,build='p6-native']=process.argv.slice(2);
assert([name,build].every(n=>n&&/^p6-[\w-]+$/.test(n)));
const root=join('bench-out',build);
const module=join(root,'PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3');
const host=join(root,'host-test.exe'),dir=join('bench-out',name);
process.env.PITCH_REPLAY=join(root,'replay-native.exe');
const {run,exe}=await import('./screen.mjs');
const hashes=()=>[module,host,exe].map(p=>sha(readFileSync(p)));
const seed=0x504d4506,files=hashes();
mkdirSync(dir);
const schedules=[32,64,128,256,0,-1];
function* widths(width){
  let state=seed;
  const a=[32,128,64,256,48,96,192];
  while(true){
    if(width>0){yield width;continue;}
    if(width<0)for(let i=6;i>0;i--){
      state=(Math.imul(1664525,state)+1013904223)>>>0;
      const j=state%(i+1);[a[i],a[j]]=[a[j],a[i]];
    }
    yield* a;
  }
}
function positions(rate,w,warm){
  const stream=widths(w);
  let t=0;
  while(t<(warm?rate:0)) t+=stream.next().value;
  if(w>0)return [t,t+1,t+w/2,t+w-1];
  const result=[];
  for(let i=0;i<7;i++){
    t+=stream.next().value;
    result.push(t-1,t,t+1);
  }
  return result;
}
function move(c,pad,warm,width){
  const {audio,ref}=c;
  const start=Math.min(...ref.notes.map(n=>n.on));
  assert(audio.subarray(0,start).every(v=>v===0));
  const add=pad-start;
  const mix=new Float64Array(audio.length+add+3);
  mix.set(Float32Array.from(audio.subarray(start)),pad);
  const notes=ref.notes.map(n=>({...n,on:n.on+add,off:n.off+add,
    curve:n.curve?.map(([t,v])=>[t+add,v])}));
  return {audio:mix,ref:{...ref,notes,frames:mix.length},pad,width,warm};
}
function invoke(batch,mode){
  const items=batch.flatMap(({ref,audio,width})=>[
    Buffer.from(Int32Array.from([ref.rate,audio.length,mode,width]).buffer),
    Buffer.from(Float32Array.from(audio).buffer)]);
  const proc=spawnSync(host,[module,'--timing'],{input:Buffer.concat(items),maxBuffer:64*1024*1024});
  if(proc.error)throw proc.error;
  assert.equal(proc.status,0,proc.stderr.toString());
  const parsed=proc.stdout.toString().trim().split(/\r?\n/).map(JSON.parse);
  assert.equal(parsed.length,batch.length);
  return parsed;
}
function normalized(events){
  const ids=new Map();
  return events.map(([u,t,ch,x,y,id])=>{
    if(t===2)return [u,t,ch,x];
    if(!ids.has(id))ids.set(id,ids.size+1);
    return [u,t,ch,x,y,ids.get(id)];
  });
}
function wire(events){
  return events.map(([u,k,c,x,y,z])=>{
    if(k===2){
      assert.equal(x,129);
      return [u,2,c+1,y+128*z];
    }
    return [u,k,c+1,x,y,z];
  });
}
function deliver(c,data){
  // For every native event charge through its containing input block.
  // Separate performance tests measure CPU wall time and scheduler slips.
  const clock=widths(c.width),ends=[];
  let ix=0,t=0;
  while(t<c.audio.length){
    t=Math.min(c.audio.length,t+clock.next().value);
    ends.push(t);
  }
  assert.equal(ends.length,data.blocks);
  assert.equal(data.samples,c.audio.length);
  const events=wire(data.events).map(([u,type,ch,k,v,id],seq)=>{
    while(u>=ends[ix])ix++;
    assert(u>=1&&ends[ix]>u);
    return {seq,d:ends[ix],u:u-1,ch,id,type:['on','off','bend'][type],
      ...(type===2?{value:k}:{key:k,velocity:v})};
  });
  const state=decode(events);
  assert.deepEqual(state.issues,[]);
  assert.equal(state.open,0);
  const s=score(c.ref,events);
  return {by30:s.curve[4].count,tp:s.tp,fp:s.fp,attacks:c.ref.notes.length,
    early:s.tags.earlyOff,late:s.tags.lateOff,abs95:s.expression.p95AbsCents,
    swaps:s.expression.swaps};
}
const rows=[],seen=new Map(),prefix=new Map();
for(const rate of [48000,44100]){
  const test=Array.from(strings(rate)).find(c=>c.ref.id==='upperBend_36_2_-15_lo');
  assert(test);
  const variants=Array.from(rebuilds(rate)).filter(c=>c.ref.group==='36_19_-10');
  assert.equal(variants.length,5);
  for(const width of schedules){
    const cases=[false,true].flatMap(warm=>positions(rate,width,warm).map(p=>move(test,p,warm,width)));
    for(const {audio,ref} of variants)cases.push({audio:Float64Array.from(audio,Math.fround),
      ref,width,warm:false,pad:0,change:ref.change});
    const direct=run(cases,13),muted=invoke(cases,0),unity=invoke(cases,2);
    // Bit 2 toggles the dry, bit 3 aliases channel buffers, bit 4 runs the capture ring.
    const toggled=invoke(cases,4|8|16);
    for(const [i,c] of cases.entries()){
      const {events,...cost}=muted[i];
      const actual=wire(events),fingerprint=sha(JSON.stringify(actual));
      assert.deepEqual(events,unity[i].events);
      assert.deepEqual(events,toggled[i].events);
      const desired=direct[i].events.filter(([u])=>u+1<c.audio.length).map(([u,...e])=>[u+1,...e]);
      assert.deepEqual(normalized(actual),normalized(desired),c.ref.id);
      const input=sha(Buffer.from(Float32Array.from(c.audio).buffer));
      if(seen.has(input))assert.equal(fingerprint,seen.get(input));
      seen.set(input,fingerprint);
      if(c.change){
        const before=actual.filter(([u])=>u<=c.change);
        assert(before.length>0);
        if(prefix.has(rate))assert.deepEqual(before,prefix.get(rate));
        prefix.set(rate,before);
      }
      rows.push({rate,width,id:c.ref.id,input,pad:c.pad,warm:c.warm,fingerprint,events,
        cost,pass:unity[i].us,toggle:toggled[i].us,...deliver(c,muted[i])});
    }
    const slice=rows.filter(r=>r.rate===rate&&r.width===width);
    const total=k=>slice.reduce((s,x)=>s+x[k],0);
    console.log(rate,width,slice.length,'cases',total('by30'),'timely',total('tp'),'matches',
      total('attacks'),'attacks',total('fp'),'extras',total('swaps'),'swaps');
    writeFileSync(join(dir,'grid.json'),JSON.stringify({files,seed,rows}));
  }
}
assert.deepEqual(hashes(),files);
console.log(rows.length*3,'plugin renders, exact paired events and source clock verified');
