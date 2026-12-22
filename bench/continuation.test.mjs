import test from 'node:test';
import assert from 'node:assert/strict';
import {checkPrefixes,replay,variable,schedules} from './replay.mjs';
import {configurations} from './continuation.mjs';
import {variants,stream} from './prediction-plus.mjs';
import {fixtures,draw} from './synthetic.mjs';
import {stress} from './prediction-stress.mjs';
import {score,decode} from './score.mjs';
import {samples} from './audio.mjs';

const options=[configurations.guardedDelay,configurations.guardedRaw,
  configurations.guardedTable,variants.locked,variants.softStrict,variants.precise,
  variants.combined,variants.softCombined,variants.softAligned,variants.smooth];
const strip=events=>events.map(({b,a,d,...e})=>e);

test('fresh per-note tuning on the same member does not inherit a previous bend',()=>{
  const ref={rate:48000,frames:5000,notes:[
    {id:'a',key:48,on:0,off:2000},{id:'b',key:50,on:2000,off:4000}]};
  const on=(key,d)=>({type:'on',key,d,velocity:64,ch:2});
  const off=(key,d)=>({type:'off',key,d,ch:2});
  function reuse(extra){
    return score(ref,[on(48,0),{type:'bend',d:1000,ch:2,value:8220},off(48,2000),
      ...extra,on(50,2000),off(50,4000)].map((e,i)=>({...e,seq:i+1})));
  }
  const stale=reuse([]);
  assert.equal(stale.tags.inheritedBend,1);
  for(const value of [8192,8210,8220]){
    const fresh=reuse([{type:'bend',d:2000,ch:2,value}]);
    assert.equal(fresh.tags.inheritedBend,0);
    assert.equal(fresh.tp,stale.tp);
  }
  assert.equal(reuse([{type:'reset',d:2000}]).tags.inheritedBend,0);
});

test('a genuine upper is retained while a change to C2 partials stays a single note',()=>{
  for(const rate of [44100,48000]) for(const {ref,audio} of fixtures(rate)){
    if(!ref.id.startsWith('S01-') || ref.exclude) continue;
    const a=replay(audio,rate,stream(rate,configurations.guardedDelay),{work:1});
    const s=score(ref,a.events);
    assert.equal(s.tp,s.attacks,ref.id+' '+rate);
    assert.equal(s.open,0);
    assert.equal(s.joint.success,s.joint.eligible);
    if(ref.id==='S01-timbre') assert.equal(s.fp,0);
    assert(a.events.every(e=>e.u<e.b && e.b<e.a && e.a<=e.d));
  }
});

test('independent onset and phase tracking maintain one channel per simultaneous moving voice',()=>{
  for(const rate of [44100,48000]) for(const {ref,audio} of fixtures(rate)){
    if(!['S02-bend','S02-vibrato'].includes(ref.id)) continue;
    const a=replay(audio,rate,stream(rate,variants.locked),{work:1});
    const s=score(ref,a.events);
    assert.deepEqual([s.tp,s.fp,s.open,s.issues.length,s.expression.swaps],[2,0,0,0,0]);
    assert(s.expression.coverage>.94 && s.expression.motionRmsCents<40);
    const [low,high]=decode(a.events).voices;
    assert.notEqual(low.ch,high.ch);
    assert(high.points.length>10);
  }
});

test('changed futures and split callbacks preserve tentative observations and event histories',()=>{
  const rate=44100;
  const audio=new Float64Array(samples(rate,158));
  draw(audio,rate,{key:36,on:117,off:samples(rate,140)},{seed:4});
  draw(audio,rate,{key:48,on:samples(rate,75),off:samples(rate,120)},{seed:83});
  const cuts=[97,782,3528,4496,5961];
  for(const option of options){
    const factory=()=>stream(rate,option);
    assert.deepEqual(checkPrefixes(audio,rate,factory,cuts,variable),[]);
    const ref=[];
    replay(audio,rate,stream(rate,option,f=>ref.push(f)),{blocks:variable});
    for(const cut of cuts){
      const prefix=[];
      replay(audio.slice().fill(.55,cut),rate,stream(rate,option,f=>prefix.push(f)),{blocks:variable});
      assert.deepEqual(prefix.filter(x=>x.u<cut),ref.filter(x=>x.u<cut));
    }
  }
});

test('dry switching, schedules, reset and stops are independent of the detector',()=>{
  const rate=48000;
  const audio=new Float64Array(11000);
  draw(audio,rate,{key:36,on:123,off:audio.length},{seed:4});
  for(const option of options){
    const baseline=replay(audio,rate,stream(rate,option),{work:1});
    assert(baseline.events.some(e=>e.type==='on'));
    for(const [i,blocks] of schedules().entries()){
      const process=stream(rate,option);
      const run=replay(audio,rate,process,{blocks,work:1,mode:i%2?'mute':'toggle',switches:[142,166,2200]});
      assert.equal(run.tap,baseline.tap);
      assert.deepEqual(strip(run.events),strip(baseline.events));
      const count=decode(run.events).open;
      const reset=process.stop(audio.length-1);
      assert.equal(reset.filter(e=>e.type==='off').length,count);
      assert.deepEqual(process.stop(audio.length-1),[]);
      assert.throws(()=>process(audio,0),/discontinuity/);
      assert.deepEqual(replay(new Float64Array(512),rate,stream(rate,option)).events,[]);
    }
  }
});

test('weak-fundamental stress changes only the intended bass partial and preserves the gain budget',()=>{
  for(const rate of [44100,48000]){
    const gen=stress(rate);
    for(let j=0;j<80;j++){
      const [a,b,c]=[gen.next().value,gen.next().value,gen.next().value];
      assert.deepEqual(a.ref.notes,b.ref.notes);
      assert.deepEqual(a.ref.notes,c.ref.notes);
      const bass=a.ref.notes[0];
      let diff=0;
      for(let i=0;i<a.audio.length;i+=17){
        const delta=a.audio[i]-c.audio[i];
        if(i<bass.on || i>=bass.off) assert.equal(delta,0);
        assert(Math.abs(a.audio[i]-b.audio[i]-(1-b.ref.scale)*delta)<1e-10);
        diff+=delta*delta;
      }
      assert(diff>.001);
    }
  }
});

test('combined stream preserves its bass through quiet entries across gain, onset offsets and stalls',()=>{
  for(const rate of [48000,44100]) for(const key of [48,55]) for(const offset of [0,1,31,63,127,255]){
    const on=samples(rate,50)+offset,upper=on+samples(rate,160);
    const audio=new Float64Array(samples(rate,520));
    const level=offset&1?.04:.10;
    draw(audio,rate,{key:36,on,off:samples(rate,420)},{seed:83,level});
    draw(audio,rate,{key,on:upper,off:samples(rate,315)},{seed:91,level:level*.25});
    const play=stall=>replay(audio,rate,stream(rate,variants.combined),{blocks:[64],work:1,stall});
    const normal=play({}),queued=play({[64*Math.ceil(upper/64)]:samples(rate,45)});
    assert.deepEqual(strip(normal.events),strip(queued.events));
    const a=decode(normal.events);
    assert.equal(a.open,0);
    assert.equal(a.issues.length,0);
    const bass=a.voices.find(x=>x.key===36),next=a.voices.find(x=>x.key===key);
    assert(bass && next && bass.d<upper && bass.off>upper+samples(rate,100));
    assert(next.d>upper && next.ch!==bass.ch);
    const delayed=queued.events.find(e=>e.seq===next.seq);
    assert(delayed.d>=upper+samples(rate,45));
  }
});
