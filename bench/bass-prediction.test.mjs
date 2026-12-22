import test from 'node:test';
import assert from 'node:assert/strict';
import {samples} from './audio.mjs';
import {factors,arrivals,proofs} from './bass-cases.mjs';
import {gainStudy} from './bass-injection.mjs';
import {trials} from './trials.mjs';
import {stream,variants} from './bass-prediction.mjs';
import {variants as old} from './excitation.mjs';
import {decode,score,validate} from './score.mjs';
import {replay,variable,schedules,checkPrefixes} from './replay.mjs';

const rates=[44100,48000],cache=new Map();
function example(rate,id){
  const key=rate+'/'+id;
  if(!cache.has(key)){
    const source=/^(change|moving)/.test(id)?proofs:id.includes('Change')?arrivals:factors;
    const clip=source(rate).find(c=>c.ref.id===id);
    assert(clip,id);
    cache.set(key,clip);
  }
  return cache.get(key);
}
function play(c,config,options={},observe){
  const r=replay(c.audio,c.ref.rate,stream(c.ref.rate,config,observe),{blocks:[64],work:1,...options});
  const s=score(c.ref,r.events);
  assert.deepEqual(s.issues,[]);
  return {...r,s};
}
const clean=({a,b,d,...x})=>x;
test('paired gain changes preserve the signal ratio and omit clipping groups together',()=>{
  const meta={id:'N01-01',rate:48000,card:'N01',split:'dev',cues:[{at:9600}]};
  const audio=Float64Array.from({length:60000},(_,i)=>.02*Math.sin(2*Math.PI*65.41*i/meta.rate));
  const groups=[...gainStudy(audio,meta)];
  assert.equal(groups.length,4*7);
  const power=a=>a.reduce((total,v)=>total+v*v,0);
  for(const gainDb of [-6,0,6,12]){
    const [base,...cases]=groups.filter(x=>x.gainDb===gainDb);
    const {parent,on}=base;
    assert.equal(cases.length,6);
    assert.equal(parent[101],audio[101]*10**(gainDb/20));
    const denom=power(parent.slice(on-3840,on));
    for(const {mix,db} of cases){
      assert.deepEqual(mix.slice(0,on),parent.slice(0,on));
      const num=power(mix.slice(on,on+3840).map((v,i)=>v-parent[on+i]));
      assert(Math.abs(10*Math.log10(num/denom)-db)<1e-8);
    }
  }
  audio[0]=.4;
  const limited=[...gainStudy(audio,meta)];
  assert.equal(limited.length,3*7);
  assert(limited.every(x=>x.gainDb!==12));
});
test('quiet entry banks have valid timing and exact paired mono prefixes',()=>{
  for(const rate of rates) for(const [source,size] of [[factors,276],[arrivals,156],[proofs,126]]){
    const ids=new Set();
    let parent=null;
    for(const c of source(rate)){
      const {ref,audio}=c;
      assert(!ids.has(ref.id));
      ids.add(ref.id);
      validate(ref);
      assert.equal(audio.length,ref.frames);
      assert(audio.every(x=>Number.isFinite(x)&&Math.abs(x)<1));
      if(ref.id.startsWith('complete_36_')||ref.id.startsWith('changeEntry_36_8719')||
         ref.id.startsWith('changeOnly_36_8719')||ref.id.includes('Change_36_45131'))
        cache.set(rate+'/'+ref.id,c);
      if(ref.slice==='parent'||ref.slice==='fifthOnly'||ref.slice.endsWith('Only')) parent=c;
      if(ref.slice==='entry'||ref.slice.endsWith('Entry')||ref.slice==='lowerThird'){
        const cut=ref.notes.at(-1).on;
        assert.equal(ref.group,parent.ref.group);
        assert.deepEqual(parent.audio.slice(0,cut),audio.slice(0,cut));
        assert(audio.some((z,i)=>i>cut&&z!==parent.audio[i]));
      }
    }
    assert.equal(ids.size,size);
  }
});
test('frequency-dependent prediction exposes quiet C3 and G3 over stiff C2 in both mute orders',()=>{
  for(const rate of rates) for(const interval of [12,19]) for(const mute of ['low','high']){
    const c=example(rate,'complete_36_'+interval+'_-18_'+mute);
    assert.equal(play(c,old.verifiedStrike).s.tp,1);
    for(const method of ['guardedBank','slicedBank','carriedBank','historyBank','riseBank']){
      const frames=[];
      const {events,s}=play(c,variants[method],{},f=>frames.push(f));
      assert.deepEqual([s.curve[4].count,s.fp,s.open,s.tags.inheritedBend],[2,0,0,0],method+' '+c.ref.id);
      const [low,high]=decode(events).voices;
      assert.notEqual(low.id,high.id);
      assert.notEqual(low.ch,high.ch);
      assert.equal(low.key,36);
      assert.equal(high.key,36+interval);
      const prior=frames.filter(f=>f.advanced && f.u<c.ref.notes[1].on);
      assert(prior.length>=8 && prior.some(f=>f.magnitude<.025*f.rms));
      if(interval===19) assert.deepEqual([s.tags.earlyOff,s.tags.lateOff],[0,0]);
    }
  }
});
test('a coherent boost alone is rejected, a subsequent independent pick can still enter',()=>{
  for(const rate of rates){
    for(const id of ['evenChange_36_45131','thirdChange_36_45131','changeOnly_36_8719_12']){
      const c=example(rate,id),trace=[];
      const {s}=play(c,variants.carriedBank,{},f=>trace.push(f));
      assert.deepEqual([s.tp,s.fp,s.open],[1,0,0],id);
      assert(trace.some(f=>f.reason==='coherent growth'));
    }
    const c=example(rate,'changeEntry_36_8719_12'),trace=[];
    assert.equal(play(c,variants.slicedBank).s.tp,1);
    const {s}=play(c,variants.carriedBank,{},f=>trace.push(f));
    assert.deepEqual([s.curve[4].count,s.fp],[2,0]);
    assert(trace.some(f=>f.forecast?.carried));
  }
});
test('forecast changes only with the prefix, survives stalls and resets all voice state',()=>{
  for(const rate of rates){
    for(const [id,method] of [['complete_36_19_-18_high','historyBank'],['changeEntry_36_8719_12','carriedBank'],
      ['changeEntry_36_8719_12','riseBank'],['movingEntry_36_8719_12','driftBank']]){
      const c=example(rate,id),config=variants[method],factory=()=>stream(rate,config);
      const {events}=play(c,config);
      const at=c.ref.notes[1].on,block=64*Math.ceil(at/64);
      const cuts=[at-samples(rate,19),at,at+samples(rate,12),at+samples(rate,26)];
      assert.deepEqual(checkPrefixes(c.audio.slice(0,cuts.at(-1)+400),rate,factory,cuts,variable),[]);
      for(const blocks of schedules()){
        const r=play(c,config,{mode:'mute',blocks});
        assert(r.dry.every(z=>z===0));
        assert.deepEqual(r.events.map(clean),events.map(clean));
      }
      const overloaded=play(c,config,{stall:{[block]:samples(rate,60)},mode:'toggle',switches:[1,at]});
      assert.deepEqual(overloaded.events.map(clean),events.map(clean));
      assert(overloaded.events.some((e,i)=>e.d>events[i].d));
      const a=factory(),end=at+samples(rate,34);
      const held=decode(a(c.audio.slice(0,end),0).map((e,i)=>({...e,d:end,seq:i+1}))).open;
      assert.equal(a.stop(end-1).filter(e=>e.type==='off').length,held);
      assert.deepEqual(a.stop(end-1),[]);
      assert.throws(()=>a(c.audio,0),/discontinuity/);
      assert.deepEqual(factory()(new Float64Array(c.audio.length),0),[]);
      assert.deepEqual(play(c,config).events,events);
    }
  }
});

test('shared phase correction preserves a quiet octave when the lower string wavers',()=>{
  for(const rate of rates){
    const entry=example(rate,'movingEntry_36_8719_12');
    const parent=example(rate,'movingOnly_36_8719_12');
    const {s}=play(entry,variants.driftBank);
    assert.deepEqual([s.curve[4].count,s.fp,s.tags.earlyOff,s.tags.lateOff,s.open],[2,0,0,0,0]);
    assert.equal(play(parent,variants.driftBank).s.fp,0);
  }
});

test('a missed sustain must not be reissued when the upper stops',()=>{
  for(const rate of rates){
    const c=trials(rate).find(x=>x.ref.id==='grid_55_-30_-18_upper');
    assert(play(c,variants.alignedBank).s.fp>0);
    for(const name of ['guardedBank','slicedBank','historyBank','riseBank','levelBank']){
      const {s}=play(c,variants[name]);
      assert.deepEqual([s.fp,s.open,s.curve[4].count],[0,0,2]);
    }
  }
});
