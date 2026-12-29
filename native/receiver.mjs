// Windows-only. Direct local sender -> mapped VST3 receiver, without an audio device.
import {spawnSync} from 'node:child_process';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {encodeWav,hz,sha} from '../bench/audio.mjs';

const [name,path]=process.argv.slice(2);
const phase6=path==='--p6';
assert(name&&/^[\w-]+$/.test(name),'Supply a new output directory name');
const root=phase6?'bench-out/p6-native':'bench-out/native',dir=join('bench-out',name);
const bundle=phase6?'PitchtoMidiEngine P6.vst3':'PitchtoMidiEngine.vst3';
const sender=join(phase6?join(root,bundle):path??join(root,bundle),'Contents/x86_64-win',bundle);
const synth=join(process.env.CommonProgramFiles,'VST3/Surge Synth Team/Surge XT.vst3/Contents/x86_64-win/Surge XT.vst3');
const host=join(root,'receiver-test.exe');
const manifest={sender:sha(readFileSync(sender)),receiver:sha(readFileSync(synth)),host:sha(readFileSync(host)),rows:[]};
mkdirSync(dir);
const targets=[[600,60],[800,60,64],[1200,60,66],[1600,59,66],[1800,59,69],[2200,60,69],[2400,69]];
function peak(audio,rate,time,key){
  const n=rate/10,start=Math.round(time*rate/1000)-n/2;
  const x=Float64Array.from(audio.subarray(start,start+n),(v,i)=>v*(1-Math.cos(2*Math.PI*i/n)));
  const [lo,hi]=key<63?[230,286]:key<69?[310,393]:[405,475];
  let best=0,freq=0;
  function probe(f){
    const c=2*Math.cos(2*Math.PI*f/rate);
    let p=0,q=0;
    for(const v of x){const u=v+c*p-q;q=p;p=u;}
    const power=q*q+p*p-c*p*q;
    if(power>best){best=power;freq=f;}
  }
  for(let f=lo;f<=hi;f++)probe(f);
  const mid=freq;
  for(let k=-20;k<=20;k++)probe(mid+k/20);
  return {time,key,freq,db:10*Math.log10(best/n**2),cents:1200*Math.log2(freq/hz(key))};
}
for(const rate of [48000,44100])for(const width of phase6?[32,64,128,256]:[64,128,256])for(const mode of [2,3,1,0]){
  const id=[rate,width,['channel','expression','straight','grouped'][mode]].join('-');
  const raw=join(dir,id+'.f32');
  const p=spawnSync(host,[sender,synth,String(rate),String(width),String(mode),raw],{encoding:'utf8',timeout:30000});
  if(p.error)throw p.error;
  assert.equal(p.status,0,p.stdout+p.stderr);
  const b=readFileSync(raw),x=new Float32Array(b.buffer,b.byteOffset,b.length/4);
  assert(x.length===4*rate&&x.every(Number.isFinite));
  writeFileSync(join(dir,id+'.wav'),encodeWav(x,rate));
  const peaks=targets.flatMap(([time,...keys])=>keys.map(key=>peak(x,rate,time,key)));
  const tail=x.subarray(Math.round(3.8*rate)).reduce((s,v)=>Math.max(s,Math.abs(v)),0);
  const matches=peaks.filter(p=>p.db>-65&&Math.abs(p.cents)<=5).length;
  const ok=matches===peaks.length&&tail<1e-4;
  console.log(id,matches+'/'+peaks.length,'tail',tail.toFixed(6),'worst cents',Math.max(...peaks.map(p=>Math.abs(p.cents))).toFixed(2));
  manifest.rows.push({rate,width,mode,id,log:p.stdout,audio:sha(b),peaks,tail,matches,ok});
  writeFileSync(join(dir,'receiver.json'),JSON.stringify(manifest,null,2));
  if(mode===0&&!ok)process.exitCode=1;
}
assert.equal(manifest.sender,sha(readFileSync(sender)));
