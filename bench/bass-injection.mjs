// Local paired development diagnostic only. The source excerpt is never
// assumed to be silent or fully labelled. No source or mixture PCM is saved.
import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import os from 'node:os';
import {cards} from './cards.mjs';
import {samples,sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {pluck} from './overlap-cases.mjs';
import {stream,variants} from './bass-prediction.mjs';
import {variants as prior} from './excitation.mjs';
import {replay} from './replay.mjs';
import {decode} from './score.mjs';

function rms(x,start,count){
  let a=0;
  for(let i=start;i<start+count;i++) a+=x[i]*x[i];
  return Math.sqrt(a/count);
}
export function* additions(audio,meta){
  assert(meta.card==='N01' && meta.split==='dev' && meta.rate===48000);
  const rate=meta.rate,s=t=>samples(rate,t);
  const from=Math.max(0,meta.cues[0].at-s(200));
  const on=meta.cues[0].at-from+s(560)+Number(meta.id.slice(-2))*17;
  const off=on+s(240),length=off+s(180),parent=audio.slice(from,from+length);
  assert.equal(parent.length,length);
  const base=rms(parent,on-s(80),s(80));
  assert(base>0);
  yield {parent,from,on,off,base};
  for(const key of [48,55]){
    const upper=new Float64Array(length);
    const seed=48521+key+Number(meta.id.slice(-2));
    pluck(upper,rate,{key,on,off},{seed,position:.15,stiff:.000028,count:16,limit:3400});
    for(const db of [-12,-18,-24]){
      const scale=base*10**(db/20)/rms(upper,on,s(80));
      const mix=parent.slice();
      for(let i=on;i<off;i++) mix[i]+=scale*upper[i];
      assert(mix.every(x=>Math.abs(x)<1));
      yield {mix,from,on,off,base,key,db,scale,seed};
    }
  }
}

// Apply one common gain to the whole group, including its control. Skip
// the entire group at gains where any mixture would clip. Never normalize
// individual variants or give the scale, timing or source ID to the engine.
export function* gainStudy(audio,meta){
  const group=[...additions(audio,meta)];
  let peak=0;
  for(const x of group) for(const z of x.parent??x.mix) peak=Math.max(peak,Math.abs(z));
  for(const gainDb of [-6,0,6,12]){
    const gain=10**(gainDb/20);
    if(peak*gain>=1) continue;
    for(const x of group){
      const key=x.parent?'parent':'mix';
      yield {...x,[key]:x[key].map(v=>v*gain),gainDb,peak};
    }
  }
}

function run(name,methods,vary=false){
  assert(name && /^[\w-]+$/.test(name) && methods.length && new Set(methods).size===methods.length);
  const configs=Object.fromEntries(methods.map(m=>{
    const c=variants[m]??prior[m];
    assert(c && typeof c==='object');
    return [m,c];
  }));
  const dir=join('bench-out',name);
  mkdirSync(dir);
  const inputs=[],rows=[],traces=[];
  for(const {audio,meta} of cards()){
    if(meta.card!=='N01') continue;
    const controls=new Map();
    const series=vary?gainStudy:additions;
    for(const {parent,mix,...input} of series(audio,meta)){
      const {on,off,key,db}=input,signal=parent??mix,rate=meta.rate,id=meta.id;
      const pcmHash=digest(signal);
      inputs.push({id,source:meta.sourceHash,excerpt:meta.sha256,session:meta.session,pcmHash,...input});
      for(const [method,c] of Object.entries(configs)){
        let used=0,checks=0,best=Infinity;
        const processor=stream(rate,c,f=>{
          if(f.u>=on && f.u<on+samples(rate,30)){
            if(f.advanced) used++;
            if(f.forecast){checks++;best=Math.min(best,f.forecast.relative);}
          }
        });
        const {events,tap}=replay(signal,rate,processor,{blocks:[64],work:1});
        assert.equal(tap,pcmHash);
        const {voices,issues}=decode(events);
        assert.deepEqual(issues,[]);
        const gain=vary?{gainDb:input.gainDb}:{};
        traces.push({method,id,key,db,...gain,events});
        if(parent){controls.set(method,{voices,events});continue;}
        const original=controls.get(method);
        const prefix=e=>e.u<on;
        assert.deepEqual(events.filter(prefix),original.events.filter(prefix));
        const same=v=>Math.abs(v.initial-key)<=.5 && v.d>=on && v.d<off;
        const hit=voices.find(same),before=original.voices.find(same);
        const late=v=>v && (v.d-on)/rate*1000;
        const timely=v=>+(!!v && late(v)<=30);
        const windowStarts=vs=>vs.filter(v=>v.d>=on && v.d<off+samples(rate,80)).length;
        const paired=timely(hit) && !timely(before);
        rows.push({id,method,key,db,...gain,timely:timely(hit),background:timely(before),
          paired:+paired,delay:late(hit)??null,release:hit?.off==null?null:(hit.off-off)*1000/rate,
          excess:windowStarts(voices)-windowStarts(original.voices)-Number(!!hit),
          used,checks,best:Number.isFinite(best)?best:null});
      }
    }
  }
  assert.equal(rows.filter(x=>!x.gainDb).length,90*methods.length);
  assert.equal(rows.length,inputs.filter(x=>x.key).length*methods.length);
  const modules=['bass-injection','bass-prediction','duet','partial-life','cards','audio','overlap-cases','synthetic','replay',
    'inspection','score','continuation','independence','excitation','articulation','shared','prediction-plus','evidence'];
  const code=Object.fromEntries(modules.map(n=>[n,sha(readFileSync(new URL('./'+n+'.mjs',import.meta.url)))]));
  writeFileSync(join(dir,'injections.json'),JSON.stringify({node:process.version,cpu:os.cpus()[0].model,
    platform:os.release(),code,configs,inputs,rows,traces}),{flag:'wx'});
  const sum=(g,k)=>g.reduce((a,b)=>a+b[k],0);
  for(const method of methods) for(const gainDb of new Set(rows.map(x=>x.gainDb))) for(const db of [-12,-18,-24]){
    const g=rows.filter(r=>r.method===method && r.db===db && r.gainDb===gainDb);
    console.log(method,db,'gain',gainDb??0,'paired',sum(g,'paired'),'of',g.length,'background',sum(g,'background'),
      'other start delta',sum(g,'excess'),'forecast used',g.filter(r=>r.used).length);
  }
}
if(process.argv[2]==='--dev'){
  const args=process.argv.slice(4);
  run(process.argv[3],args.filter(x=>x!=='--gain-study'),args.includes('--gain-study'));
}
