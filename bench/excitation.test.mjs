import test from 'node:test';
import assert from 'node:assert/strict';
import {samples} from './audio.mjs';
import {score,decode,validate} from './score.mjs';
import {replay,schedules,checkPrefixes,variable} from './replay.mjs';
import {gestures,audit,crossings} from './string-cases.mjs';
import {overlaps} from './overlap-cases.mjs';
import {trials} from './trials.mjs';
import {stream,variants} from './excitation.mjs';
import {variants as previous} from './independence.mjs';

const rates=[44100,48000];
const glide='glidePick_36_147_12',hold='glideHold_36_147_12',flutter='flutterPick_43_91_12';
const cache=new Map();
function fixture(rate,id){
  if(!cache.has(rate)) cache.set(rate,new Map());
  const examples=cache.get(rate);
  if(!examples.has(id)){
    const source=id.startsWith('wavering')?audit:id.startsWith('picks_')?overlaps:gestures;
    for(const c of source(rate)){
      if([glide,hold,flutter,'picks_55_60_0','wavering_45_67_19'].includes(c.ref.id))
        examples.set(c.ref.id,c);
      if(c.ref.id===id) break;
    }
  }
  assert(examples.has(id),id);
  return examples.get(id);
}
function play(c,settings=variants.verifiedStrike,options={},observe){
  const rate=c.ref.rate;
  return replay(c.audio,rate,stream(rate,settings,observe),{work:1,blocks:[64],...options});
}
const strip=events=>events.map(({a,b,d,...e})=>e);
test('motion pairs have the same prefix and pitch at the instant of the second attack',()=>{
  for(const rate of rates) for(const source of [gestures,crossings]){
    const ids=new Set();
    let prior;
    for(const c of source(rate)){
      const {ref,audio}=c;
      validate(ref);
      assert(!ids.has(ref.id));
      ids.add(ref.id);
      if([glide,hold,flutter].includes(ref.id)){
        if(!cache.has(rate)) cache.set(rate,new Map());
        cache.get(rate).set(ref.id,c);
      }
      assert(audio.every(x=>Math.abs(x)<1));
      if(c.slice.endsWith('Hold')){ prior=c; continue; }
      assert.equal(prior.ref.id,ref.id.replace('Pick','Hold'));
      const next=ref.notes[2],cut=next.on;
      assert.deepEqual(prior.audio.slice(0,cut),audio.slice(0,cut));
      assert(audio.some((x,i)=>i>cut && Math.abs(x-prior.audio[i])>.001));
      assert(ref.notes[1].off>cut);
      const first=prior.ref.notes[1];
      if(first.curve){
        assert.deepEqual(next.curve[0],[cut,next.key]);
        const [t0,k0]=first.curve.findLast(([t])=>t<=cut);
        const [t1,k1]=first.curve.find(([t])=>t>cut);
        assert(Math.abs(k0+(k1-k0)*(cut-t0)/(t1-t0)-next.key)<.01);
      }else assert.equal(first.key,next.key);
    }
    assert.equal(ids.size,source===gestures?108:90);
  }
});

test('batched lag search, shorter fit and prepared tables preserve the original events',()=>{
  for(const rate of rates) for(const id of [glide,flutter,'picks_55_60_0','wavering_45_67_19']){
    const c=fixture(rate,id);
    const original=play(c,previous.phaseReset).events;
    for(const config of [variants.grouped,variants.shorterFit,variants.quick])
      assert.deepEqual(play(c,config).events,original,id);
  }
});

test('reject sustained vibrato resets and keep genuinely damped re-picks',()=>{
  for(const rate of rates){
    const neg=fixture(rate,'wavering_45_67_19');
    assert(score(neg.ref,play(neg,previous.phaseReset).events).fp>0);
    for(const c of [neg,fixture(rate,'picks_55_60_0'),fixture(rate,hold)]){
      const s=score(c.ref,play(c).events);
      assert.deepEqual([s.curve[4].count,s.fp,s.tags.earlyOff,s.tags.lateOff,s.open],
        [c.ref.notes.length,0,0,0,0],c.ref.id);
    }
  }
});

test('a second pick during movement reuses its member without disturbing the bass',()=>{
  for(const rate of rates) for(const id of [glide,flutter]){
    const c=fixture(rate,id),observations=[];
    const {events}=play(c,variants.verifiedStrike,{},f=>observations.push(f));
    const s=score(c.ref,events);
    assert.deepEqual(s.issues,[]);
    assert.deepEqual([s.curve[4].count,s.fp,s.open,s.tags.inheritedBend,s.expression.swaps],[3,0,0,0,0]);
    const [low,first,next]=decode(events).voices;
    assert.equal(first.ch,next.ch);
    assert.notEqual(first.id,next.id);
    assert.equal(first.off,next.d);
    assert.notEqual(low.ch,next.ch);
    assert(low.d<first.d && low.off>next.off);
    const i=events.findIndex(e=>e.type==='on' && e.id===next.id);
    assert.deepEqual(events.slice(i-3,i+1).map(e=>e.type),['off','bend','bend','on']);
    assert.equal(events[i-2].value,8192);
    assert.equal(events[i].why,'carrier attack');
    const earlier=play(c,variants.relativeStrike).events.find(e=>e.type==='on'&&e.why==='carrier attack');
    assert(Math.abs(events[i].u-earlier.u-samples(rate,4))<=1);
    assert.equal(events[i].o,events[i].u);
    assert(events[i].d>earlier.d);
    assert(observations.some(f=>f.excitation?.probe && f.excitation.pass));
    assert.deepEqual(play(c).events,events);
  }
});

test('the second observation vetoes a spurious octave when the upper string is muted',()=>{
  for(const rate of rates){
    const c=trials(rate).find(x=>x.ref.id==='grid_48_150_0_upper');
    const fast=play(c,variants.relativeStrike).events;
    assert(fast.some(e=>e.why==='carrier attack'));
    const s=score(c.ref,play(c).events);
    assert.deepEqual([s.curve[4].count,s.fp,s.open,s.tags.earlyOff,s.tags.lateOff],[2,0,0,0,0]);
  }
});

test('the attack check is causal under changing futures, block boundaries, stalls and reset',()=>{
  assert.throws(()=>stream(96000,variants.relativeStrike),/Unsupported/);
  for(const rate of rates){
    const c=fixture(rate,glide),factory=()=>stream(rate,variants.verifiedStrike);
    const {events}=play(c);
    const cut=c.ref.notes[2].on;
    const attack=events.find(e=>e.type==='on'&&e.why==='carrier attack');
    const cuts=[cut-1,cut,attack.u-1,attack.u+1,cut+samples(rate,29)];
    assert.deepEqual(checkPrefixes(c.audio.slice(0,cuts.at(-1)+317),rate,factory,cuts,variable),[]);
    for(const blocks of schedules()){
      const r=play(c,variants.verifiedStrike,{blocks,mode:'mute'});
      assert.deepEqual(strip(r.events),strip(events));
      assert(r.dry.every(x=>x===0));
    }
    const block=64*Math.ceil(cut/64);
    const busy=play(c,variants.verifiedStrike,{stall:{[block]:samples(rate,57)},mode:'toggle',switches:[1,cut]});
    assert.deepEqual(strip(busy.events),strip(events));
    assert(busy.events.some((e,i)=>e.d>events[i].d));
    const engine=factory(),end=cut+samples(rate,60);
    engine(c.audio.slice(0,end),0);
    assert.equal(engine.stop(end-1).filter(e=>e.type==='off').length,2);
    assert.deepEqual(engine.stop(end-1),[]);
    assert.throws(()=>engine(c.audio,0),/discontinuity/);
    assert.deepEqual(factory()(new Float64Array(end),0),[]);
  }
});
