import assert from 'node:assert/strict';
import test from 'node:test';
import {samples} from './audio.mjs';
import {decays,sustains,rebuilds} from './duet-cases.mjs';
import {audit} from './string-cases.mjs';
import {actions} from './duet-audio.mjs';
import {stream,variants} from './bass-prediction.mjs';
import {decode,score,validate} from './score.mjs';
import {checkPrefixes,replay,schedules,variable} from './replay.mjs';

const rates=[44100,48000],cache=new Map();
const cases=['bassPick','repick','upperMute','restart','dip','bassDip'];
const factory=rate=>stream(rate,variants.pairJoint);
const eventsOnly=events=>events.map(({a,b,d,...decisions})=>decisions);
function fixture(rate,kind){
  if(!cache.has(rate)){
    const set=new Map();
    for(const c of decays(rate)){
      if(c.ref.group==='36_19_-15') set.set(c.slice,c);
      if(c.ref.group==='50_7_-9') set.set(c.slice+'Fifth',c);
    }
    cache.set(rate,set);
  }
  return cache.get(rate).get(kind);
}
test('paired actions share the input until the intervention and long rings stay finite',()=>{
  for(const rate of rates) for(const [source,total] of [[decays,270],[sustains,102],[rebuilds,90]]){
    let group,parent;
    const seen=new Set();
    for(const {audio,ref} of source(rate)){
      assert(!seen.has(ref.id));
      seen.add(ref.id);validate(ref);
      assert(audio.length===ref.frames && audio.every(v=>Number.isFinite(v)&&Math.abs(v)<1));
      if(group!==ref.group){group=ref.group;parent=audio;continue;}
      const cut=ref.change??ref.notes[1].on;
      assert.deepEqual(parent.subarray(0,cut),audio.subarray(0,cut));
      assert.notDeepEqual(parent.subarray(cut),audio.subarray(cut));
    }
    assert.equal(seen.size,total);
  }
});
test('both re-pick orders renew only the affected ID, and level dips retain both voices',()=>{
  for(const rate of rates) for(const kind of cases){
    const {audio,ref}=fixture(rate,kind);
    const trace=[];
    const result=replay(audio,rate,stream(rate,variants.pairJoint,t=>trace.push(t)),{blocks:[64],work:1});
    const s=score(ref,result.events),{voices,issues}=decode(result.events);
    assert.deepEqual(issues,[]);
    assert.deepEqual([s.curve[4].count,s.fp,s.tags.earlyOff,s.tags.lateOff,s.open],
      [ref.notes.length,0,0,0,0],kind+' '+rate);
    assert(trace.some(t=>t.duet?.partials?.lines>=3));
    assert(trace.every(t=>!t.duet || Number.isFinite(t.duet.gain)));
    assert.equal(new Set(voices.map(v=>v.id)).size,voices.length);
    assert.notEqual(voices[0].ch,voices[1].ch);
    if(voices.length===3){
      const i=kind==='bassPick'?0:1;
      assert.equal(voices[2].ch,voices[i].ch);
      assert(voices[i].off<=voices[2].d);
      assert(voices[1-i].off>voices[2].d);
      assert(voices[2].d>=ref.notes[2].on);
      const start=result.events.findIndex(e=>e.type==='on' && e.id===voices[2].id);
      assert.equal(result.events[start-1].type,'bend');
      assert.equal(result.events[start-1].ch,voices[2].ch);
    }
    assert.deepEqual(result.events,replay(audio,rate,factory(rate),{blocks:[64],work:1}).events);
  }
});
test('pair and retired upper state use only past audio, including stalls and dry switches',()=>{
  for(const rate of rates) for(const kind of ['restart','bassPick']){
    const {audio,ref}=fixture(rate,kind),t=ref.change;
    const cuts=[-4,13,34,58].map(ms=>t+samples(rate,ms));
    assert.deepEqual(checkPrefixes(audio.slice(0,cuts.at(-1)+400),rate,()=>factory(rate),cuts,variable),[]);
    const reference=replay(audio,rate,factory(rate),{blocks:[64],work:1});
    assert.deepEqual(reference.dry,audio);
    for(const blocks of schedules()){
      const other=replay(audio,rate,factory(rate),{mode:'mute',blocks,work:1});
      assert(other.dry.every(z=>z===0));
      assert.deepEqual(eventsOnly(reference.events),eventsOnly(other.events));
    }
    const late=replay(audio,rate,factory(rate),{blocks:[64],work:1,mode:'toggle',switches:[t,t+700],
      stall:{[64*Math.ceil(t/64)]:samples(rate,95)}});
    assert(late.events.some((e,i)=>e.d>reference.events[i].d));
    assert.deepEqual(eventsOnly(late.events),eventsOnly(reference.events));
  }
});
test('a fifth can identify re-picks in either order without losing the other voice',()=>{
  for(const rate of rates) for(const kind of ['bassPickFifth','repickFifth']){
    const {audio,ref}=fixture(rate,kind);
    const trace=[];
    const run=()=>stream(rate,variants.pairRenew);
    const {events}=replay(audio,rate,stream(rate,variants.pairRenew,t=>trace.push(t)),{blocks:[64],work:1});
    const s=score(ref,events);
    assert.deepEqual([s.curve[4].count,s.fp,s.open,s.tags.earlyOff,s.tags.lateOff],[3,0,0,0,0]);
    assert(trace.some(t=>t.duet?.root?.lines>=2));
    assert.deepEqual(eventsOnly(events),eventsOnly(replay(audio,rate,run(),{blocks:variable,work:1}).events));
    const cuts=[ref.change,ref.change+samples(rate,17)];
    assert.deepEqual(checkPrefixes(audio.slice(0,cuts.at(-1)+500),rate,run,cuts,variable),[]);
  }
});
test('a new bass estimate is causal across both release orders and further picking',()=>{
  for(const rate of rates){
    const run=observe=>stream(rate,variants.pairSplit,observe);
    let prefix;
    for(const {audio,ref,slice} of rebuilds(rate)){
      if(ref.group!=='47_19_-10') continue;
      const trace=[];
      const {events}=replay(audio,rate,run(t=>trace.push(t)),{blocks:[64],work:1});
      const head=events.filter(e=>e.u<ref.change);
      if(!prefix) prefix=head;
      assert.deepEqual(head,prefix);
      const original=replay(audio,rate,stream(rate,variants.pairRenew),{blocks:[64],work:1});
      const attack=head.find(e=>e.type==='on' && e.why==='lower attack');
      assert(attack);
      assert.deepEqual(events.filter(e=>e.u<=attack.u),original.events.filter(e=>e.u<=attack.u));
      const frames=trace.filter(t=>t.duet?.fresh);
      assert(frames.length>=10 && frames.every(t=>Object.values(t.duet.fresh).every(
        v=>typeof v==='boolean'||Number.isFinite(v))));
      assert.deepEqual(eventsOnly(events),eventsOnly(replay(audio,rate,run(),{blocks:variable,work:1}).events));
      if(slice==='pickHigh'){
        const cuts=[attack.u+1,ref.change,ref.change+samples(rate,19)];
        assert.deepEqual(checkPrefixes(audio.slice(0,cuts.at(-1)+500),rate,run,cuts,variable),[]);
      }
      if(['carry','stopLow','stopHigh'].includes(slice)||slice==='pickHigh' && rate===48000){
        const s=score(ref,events);
        assert.deepEqual([s.curve[4].count,s.fp,s.open,s.tags.earlyOff,s.tags.lateOff],[ref.notes.length,0,0,0,0]);
      }
    }
    assert(prefix);
  }
});
test('close bass bands do not veto the upper run in a fifth with unchanged lower phase',()=>{
  for(const rate of rates){
    const target=[...audit(rate)].find(x=>x.ref.id==='changedPick_50_67_7');
    const {ref,audio}=target,trace=[];
    const run=observe=>stream(rate,variants.pairSelective,observe);
    const {events}=replay(audio,rate,run(t=>trace.push(t)),{blocks:[64],work:1});
    const s=score(ref,events);
    assert(trace.some(t=>t.closeBass?.lines>=2));
    assert.deepEqual([s.curve[4].count,s.fp,s.open,s.tags.earlyOff,s.tags.lateOff],[6,0,0,0,0]);
    const {voices,issues}=decode(events);
    assert.deepEqual(issues,[]);
    assert(voices.slice(1).every(v=>v.ch===voices[1].ch && voices[0].off>v.d));
    assert.deepEqual(eventsOnly(events),eventsOnly(replay(audio,rate,run(),{blocks:variable,work:1}).events));
    const cuts=[ref.notes[2].on,ref.notes[3].on+samples(rate,18)];
    assert.deepEqual(checkPrefixes(audio.slice(0,cuts.at(-1)+500),rate,run,cuts,variable),[]);
  }
});
test('stop during an overlap drains both members exactly once and fresh silence stays silent',()=>{
  for(const rate of rates){
    const {audio,ref}=fixture(rate,'repick'),a=factory(rate);
    a(audio.slice(0,ref.change),0);
    const off=a.stop(ref.change-1).filter(x=>x.type==='off');
    assert.equal(off.length,2);
    assert.notEqual(off[0].ch,off[1].ch);
    assert.deepEqual(a.stop(ref.change-1),[]);
    assert.throws(()=>a(audio,0),/discontinuity/);
    assert.deepEqual(factory(rate)(new Float64Array(rate),0),[]);
  }
});
test('local envelope recipe is paired and rejects non-development inputs',()=>{
  const make=(key,i)=>({meta:{rate:48000,session:'date-A',split:'dev',id:'sample-0'+i,
    cues:[{key,at:9600}]},audio:Float64Array.from({length:80000},(_,j)=>.04*Math.cos(j*.011*i))});
  const low=make(36,1),tops=Array.from({length:12},(_,i)=>make(i%2?48:55,i+1));
  const [parent,...mixes]=actions(low,tops);
  assert.equal(mixes.length,8);
  for(let i=0;i<8;i+=2){
    const {input,signal}=mixes[i];
    assert.deepEqual(signal.slice(0,input.on),parent.signal.slice(0,input.on));
    assert.deepEqual(signal.slice(0,input.change),mixes[i+1].signal.slice(0,input.change));
    assert.deepEqual(signal.slice(input.off),parent.signal.slice(input.off));
  }
  const c3=tops.find(t=>t.meta.cues[0].key===48);
  const [base,...fifths]=actions(c3,tops,true);
  assert.equal(fifths.length,12);
  for(let i=0;i<12;i+=4) for(const {input,signal} of fifths.slice(i,i+4)){
    assert.equal(input.key,55);
    assert.deepEqual(signal.slice(0,input.on),base.signal.slice(0,input.on));
    assert.deepEqual(signal.slice(0,input.change),fifths[i].signal.slice(0,input.change));
    const targets=input.targets;
    assert.equal(targets.length,input.kind==='hold'?1:input.kind==='pick'?2:4);
    assert.equal(new Set(targets.map(t=>t.source.id)).size,targets.length);
    for(let j=1;j<targets.length;j++){
      assert.equal(targets[j].begin-targets[j-1].begin,input.change-input.on);
      assert.equal(targets[j-1].end-targets[j].begin,432);
    }
    assert.deepEqual(signal.slice(input.off),base.signal.slice(input.off));
  }
  tops[0].meta.split='holdout';
  assert.throws(()=>[...actions(low,tops)]);
  assert.throws(()=>[...actions(c3,tops,true)]);
});
