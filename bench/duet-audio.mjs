// Controlled envelopes on two unreviewed, locally authorized DI excerpts.
// Only the imposed upper actions are targets. This is separate from M01.
import {writeFileSync,readFileSync,mkdirSync} from 'node:fs';
import assert from 'node:assert/strict';
import {join} from 'node:path';
import os from 'node:os';
import {cards} from './cards.mjs';
import {sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {stream,variants} from './bass-prediction.mjs';
import {variants as prior} from './excitation.mjs';
import {replay} from './replay.mjs';
import {decode} from './score.mjs';

function rms(signal,start){
  let total=0;
  assert(start>=0 && start+3840<=signal.length);
  for(let i=start;i<start+3840;i++) total+=signal[i]**2;
  return Math.sqrt(total/3840);
}
const source=({meta})=>({id:meta.id,hash:meta.sha256,parent:meta.sourceHash});

export function* actions(low,uppers,fifths=false){
  const {meta,audio}=low;
  for(const {meta:m} of [low,...uppers])
    assert(m.rate===48000 && m.session==='date-A' && m.split==='dev');
  const i=Number(meta.id.slice(-2));
  const first=fifths?uppers.filter(v=>v.meta.cues[0].key===48)
    .findIndex(v=>v.meta.id===meta.id):i-1;
  assert(first>=0 && Number.isInteger(i));
  const start=Math.max(0,meta.cues[0].at-9600),on=meta.cues[0].at-start+26880+i*17;
  const change=on+8640,off=on+20160;
  const parent=audio.slice(start,start+off+10560);
  assert.equal(parent.length,off+10560);
  const base=rms(parent,on-3840);
  assert(base>0);
  const info={bass:source(low),start,on,change,off};
  yield {signal:parent,input:{...info,kind:'control'}};
  for(const key of fifths?[55]:[48,55]){
    const list=uppers.filter(v=>v.meta.cues[0].key===key);
    assert.equal(list.length,6);
    for(const db of fifths?[-6,-12,-18]:[-12,-18]){
      const amount=base*10**(db/20);
      for(const kind of fifths?['hold','pick','fast67','fast101']:['hold','pick']){
        const signal=parent.slice(),targets=[];
        const draw=(card,begin,end)=>{
          const index=card.meta.cues[0].at+9600;
          const gain=amount/rms(card.audio,index);
          assert(Number.isFinite(gain) && index>=0 && index+end-begin<=card.audio.length);
          for(let j=begin;j<end;j++){
            const ramp=Math.min(1,(j-begin)/144,(end-j)/288);
            signal[j]+=ramp*gain*card.audio[index+j-begin];
          }
          targets.push({begin,end,index,gain,source:source(card)});
        };
        const count=kind==='hold'?1:kind==='pick'?2:4;
        const gap=kind==='fast67'?3216:kind==='fast101'?4848:8640;
        for(let j=0;j<count;j++){
          const card=list[(first+j*(fifths?1:2))%6];
          draw(card,on+j*gap,j===count-1?off:on+(j+1)*gap+432);
        }
        assert(signal.every(x=>Math.abs(x)<1));
        yield {signal,input:{...info,change:on+gap,kind,key,db,targets}};
      }
    }
  }
}

function compare(input,voices,control){
  const {key,on,off,targets}=input;
  const window=v=>v.d>=on && v.d<off+3840;
  const hit=(v,t)=>Math.abs(v.initial-key)<=.5 && v.d>=t.begin && v.d-t.begin<=1440;
  const matched=targets.map(t=>control.some(v=>hit(v,t))?null:voices.find(v=>hit(v,t)));
  const ok=matched.map((v,i)=>!!v && v.off!=null && v.off>=targets[i].end-960 && v.off<=targets[i].end+2400);
  return {first:+!!matched[0],second:+!!matched[1],timely:matched.filter(Boolean).length,
    correct:ok.filter(Boolean).length,open:matched.filter(v=>v && v.off==null).length,
    background:targets.filter(t=>control.some(v=>hit(v,t))).length,
    other:voices.filter(window).length-matched.filter(Boolean).length-control.filter(window).length};
}

function run(name,methods,fifths){
  assert(name && /^[\w-]+$/.test(name) && methods.length && methods.length===new Set(methods).size);
  const configs=Object.fromEntries(methods.map(m=>{
    const c=variants[m]??prior[m];
    assert(c && typeof c==='object');
    return [m,c];
  }));
  const dir=join('bench-out',name);
  mkdirSync(dir);
  const all=[...cards()].filter(c=>['N01','N02'].includes(c.meta.card));
  const uppers=all.filter(c=>c.meta.card==='N02'),rows=[],traces=[],inputs=[];
  const bases=fifths?uppers.filter(c=>c.meta.cues[0].key===48):all.filter(c=>c.meta.card==='N01');
  for(const low of bases){
    const controls=new Map(),holds=new Map();
    for(const {signal,input} of actions(low,uppers,fifths)){
      const hash=digest(signal);
      inputs.push({...input,hash});
      for(const m of methods){
        const {events,tap}=replay(signal,48000,stream(48000,configs[m]),{blocks:[64],work:1});
        assert.equal(tap,hash);
        const {voices,issues}=decode(events);
        assert.deepEqual(issues,[]);
        const index=inputs.length-1;
        traces.push({m,index,events});
        if(input.kind==='control'){controls.set(m,{voices,events});continue;}
        const {kind,key,db}=input;
        const cut=kind==='hold'?input.on:input.change;
        const before=kind==='hold'?controls.get(m).events:holds.get(m);
        assert.deepEqual(events.filter(e=>e.u<cut),before.filter(e=>e.u<cut));
        if(kind==='hold') holds.set(m,events);
        rows.push({method:m,index,id:low.meta.id,kind,key,db,...compare(input,voices,controls.get(m).voices)});
      }
    }
  }
  assert.equal(rows.length,(fifths?72:120)*methods.length);
  const modules=['duet-audio','duet','partial-life','bass-prediction','cards','audio','replay','inspection',
    'score','continuation','independence','excitation','articulation','shared','prediction-plus','evidence'];
  const code=Object.fromEntries(modules.map(n=>[n,sha(readFileSync(new URL('./'+n+'.mjs',import.meta.url)))]));
  writeFileSync(join(dir,'paired.json'),JSON.stringify({node:process.version,cpu:os.cpus()[0].model,
    platform:os.release(),code,configs,fifths,inputs,rows,traces}),{flag:'wx'});
  for(const m of methods){
    const a=rows.filter(v=>v.method===m);
    console.log(m,Object.fromEntries(['timely','second','correct','open','background','other'].map(k=>
      [k,a.reduce((s,v)=>s+v[k],0)])));
  }
}
if(process.argv[2]==='--dev'){
  const fifths=process.argv[4]==='--fifths';
  run(process.argv[3],process.argv.slice(fifths?5:4),fifths);
}
