import test from 'node:test';
import assert from 'node:assert/strict';
import {samples} from './audio.mjs';
import {strings,transfer} from './string-cases.mjs';
import {stream,variants} from './independence.mjs';
import {score,decode} from './score.mjs';
import {replay,checkPrefixes,variable,schedules} from './replay.mjs';

const rates=[44100,48000],bend='upperBend_50_3_-15_hi',tail='tail_48_79_8';
const cache=new Map();
function fixture(rate,id){
  if(!cache.has(rate)){
    const examples=new Map();
    let count=0;
    for(const c of strings(rate)){
      count++;
      if([bend,tail,'one_36_evenFade','one_43_thirdFade','sustain_48_bend',
        'fade_50_2_-6_hi','detune_43_2_-15_hi','lowerBend_43_3_-15_lo'].includes(c.ref.id))
        examples.set(c.ref.id,c);
    }
    assert.equal(count,210);
    cache.set(rate,examples);
  }
  return cache.get(rate).get(id);
}
const tracker=(rate,observe)=>stream(rate,variants.combinedMotion,observe);
function play({ref,audio},options={},observe){
  const run=replay(audio,ref.rate,tracker(ref.rate,observe),{work:1,blocks:[64],...options});
  const result=score(ref,run.events);
  assert.deepEqual(result.issues,[]);
  assert.equal(result.open,0);
  assert.equal(result.tags.inheritedBend,0);
  assert.equal(result.expression.swaps,0);
  return {...run,result};
}
test('separate upper movement stays on one member and leaves the bass in tune',()=>{
  for(const rate of rates){
    const c=fixture(rate,bend);
    const log=[];
    const {events,result:s}=play(c,{},e=>log.push(e));
    assert.deepEqual([s.curve[4].count,s.fp,s.tags.earlyOff,s.tags.lateOff],[2,0,0,0]);
    assert(s.expression.motionRmsCents<20 && s.expression.stillMaxCents<10);
    assert(s.expression.coverage>.92);
    const [low,upper]=decode(events).voices;
    assert.notEqual(low.ch,upper.ch);
    assert(upper.off<low.off && upper.points.length>15);
    assert(log.some(f=>f.carrier && f.carrier.bands.length>=3));
    assert.deepEqual(events,play(c).events);
  }
});
test('relative decay, slight detuning and an actual single string keep distinct releases',()=>{
  for(const rate of rates) for(const id of ['fade_50_2_-6_hi','detune_43_2_-15_hi',
    'one_36_evenFade','one_43_thirdFade','sustain_48_bend']){
    const c=fixture(rate,id);
    const {result:s}=play(c);
    assert.deepEqual([s.tp,s.fp,s.tags.earlyOff,s.tags.lateOff],[c.ref.notes.length,0,0,0],id);
  }
});
test('quiet attacks over ringing tails preserve the bass and order Off before member reuse',()=>{
  for(const rate of rates){
    const c=fixture(rate,tail),{events,result:s}=play(c);
    assert.deepEqual([s.curve[4].count,s.fp,s.tags.earlyOff,s.tags.lateOff],[6,0,0,0]);
    const [bass,...picks]=decode(events).voices;
    assert.equal(bass.key,36);
    assert.equal(new Set(picks.map(v=>v.id)).size,5);
    for(const [i,x] of picks.entries()){
      assert.equal(x.key,48);
      assert(bass.d<x.d && bass.off>x.off && x.ch!==bass.ch);
      if(i) assert(picks[i-1].off<=x.d);
    }
    assert(events.some(e=>e.why==='repick'&&e.type==='on'));
  }
});
test('identical prefixes and variable callback sizes preserve motion events through overload and stop',()=>{
  const strip=events=>events.map(({a,b,d,...event})=>event);
  for(const rate of rates) for(const id of [bend,tail,'fade_50_2_-6_hi']){
    const c=fixture(rate,id),factory=()=>tracker(rate);
    const standard=play(c).events;
    const cuts=(id===tail?[229,307,334]:[92,104,324,559]).map(t=>samples(rate,t));
    assert.deepEqual(checkPrefixes(c.audio.slice(0,cuts.at(-1)+200),rate,factory,cuts,variable),[]);
    for(const blocks of schedules()) assert.deepEqual(strip(play(c,{blocks}).events),strip(standard));
    const block=64*Math.ceil(c.ref.notes.at(-1).on/64);
    const queued=play(c,{stall:{[block]:samples(rate,42)}}).events;
    assert.deepEqual(strip(queued),strip(standard));
    assert(queued.some((e,i)=>e.d>standard[i].d));
    const engine=factory(),end=samples(rate,255);
    const first=engine(c.audio.slice(0,end),0);
    assert.equal(engine.stop(end-1).filter(e=>e.type==='off').length,
      first.reduce((n,e)=>n+(e.type==='on')-(e.type==='off'),0));
    assert.deepEqual(engine.stop(end-1),[]);
    assert.throws(()=>engine(c.audio,0),/discontinuity/);
    assert.deepEqual(factory()(new Float64Array(end),0),[]);
  }
});
test('the extra phase comparison changes only later upper attacks',()=>{
  const rate=48000;
  let previous,pairs=0;
  const ids=new Set();
  for(const c of transfer(rate)){
    assert(!ids.has(c.ref.id));
    ids.add(c.ref.id);
    if(c.slice==='samePhase') previous=c;
    if(c.slice!=='newPhase') continue;
    pairs++;
    assert.deepEqual(c.ref.notes,previous.ref.notes);
    const cut=c.ref.notes[2].on;
    assert.deepEqual(previous.audio.slice(0,cut),c.audio.slice(0,cut));
    assert(c.audio.some((x,i)=>i>cut && Math.abs(x-previous.audio[i])>.001));
  }
  assert.equal(pairs,12);
  assert.equal(ids.size,240);
});

test('coherent resets are detected without re-attacking a moving upper neighbour',()=>{
  for(const rate of rates){
    const c=[...transfer(rate)].find(x=>x.ref.id==='samePhase_36_92_12');
    for(const clip of [c,fixture(rate,'sustain_48_bend')]){
      const factory=()=>stream(rate,variants.phaseReset);
      const trial=replay(clip.audio,rate,factory(),{work:1,blocks:[64]});
      const s=score(clip.ref,trial.events);
      assert.deepEqual([s.curve[4].count,s.fp,s.tags.earlyOff,s.tags.lateOff,s.open],
        [clip.ref.notes.length,0,0,0,0]);
      const cuts=[303,322,339].map(ms=>samples(rate,ms));
      assert.deepEqual(checkPrefixes(clip.audio.slice(0,cuts.at(-1)+257),rate,factory,cuts,variable),[]);
    }
  }
});
