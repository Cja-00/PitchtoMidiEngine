import test from 'node:test';
import assert from 'node:assert/strict';
import {overlaps} from './overlap-cases.mjs';
import {challenge} from './separation-challenge.mjs';
import {interference} from './line-cases.mjs';
import {stream,variants} from './articulation.mjs';
import {stream as old,variants as controls} from './prediction-plus.mjs';
import {checkPrefixes,replay,schedules,variable} from './replay.mjs';
import {decode,score} from './score.mjs';
import {fixtures} from './synthetic.mjs';
import {samples} from './audio.mjs';

const rates=[44100,48000];
const pick='picks_48_85_0',ring='picks_48_85_1',pair='sameBand_36_12_-12_hi';
const cases=new Map();
function select(rate,id){
  if(!cases.has(rate)){
    const keep=[pair,pick,ring,'single-36-third','single-36-even','noise-null-hum60','single-36-stiff',
      'noise-36-hum60','noise-36-hum50','noise-50-hum60','noise-50-hum50',
      'sameBand_36_12_-12_lo','brighter_36_19_-6_lo','brighter_36_19_-6_hi'];
    const map=new Map();
    for(const item of overlaps(rate)) if(keep.includes(item.ref.id)) map.set(item.ref.id,item);
    assert.equal(map.size,keep.length);
    cases.set(rate,map);
  }
  return cases.get(rate).get(id);
}
function run({ref,audio},method,options={}){
  const play=replay(audio,ref.rate,stream(ref.rate,variants[method]),{blocks:[64],work:1,...options});
  const result=score(ref,play.events);
  assert.deepEqual(result.issues,[]);
  assert.equal(result.open,0);
  return {...play,result};
}

test('paired parents, attack offsets and perturbations are reproducible across challenge families',()=>{
  for(const rate of rates){
    let parent,count=0;
    for(const c of challenge(rate)){
      if(c.slice==='parent'){parent=c;count++;continue;}
      assert.deepEqual(c.ref.notes[0],parent.ref.notes[0]);
      assert.equal(c.ref.notes[1].on,c.ref.notes[0].on);
      assert.notEqual(c.audio,parent.audio);
      assert.deepEqual(c.audio.slice(0,c.ref.notes[1].on),parent.audio.slice(0,c.ref.notes[1].on));
      assert(c.audio.some((v,i)=>Math.abs(v-parent.audio[i])>.001));
    }
    assert.equal(count,24);
  }
});

test('shared series on simultaneous attacks use independent voices through either mute order',()=>{
  for(const rate of rates) for(const id of [pair,'sameBand_36_12_-12_lo',
    'brighter_36_19_-6_lo','brighter_36_19_-6_hi']){
    const c=select(rate,id);
    const {events,result:s}=run(c,'unique');
    assert.deepEqual([s.tp,s.fp,s.curve[4].count,s.joint.success],[2,0,2,1],id+' '+rate);
    const [a,b]=decode(events).voices;
    assert.notEqual(a.id,b.id);
    assert.notEqual(a.ch,b.ch);
    assert.equal(a.d,b.d);
    assert.equal(a.off<b.off,id.endsWith('_lo'));
    assert(events.every(e=>e.u<e.b && e.b<e.a && e.a<=e.d));
  }
});

test('strong even or third partials, stiffness and two-component hum stay separate from genuine pairs',()=>{
  for(const rate of rates) for(const id of ['single-36-even','single-36-third','single-36-stiff','noise-null-hum60']){
    const c=select(rate,id);
    const {result:s}=run(c,'unique');
    assert.deepEqual([s.tp,s.fp],[c.ref.notes.length,0],id+' '+rate);
    if(id==='single-36-even') assert(run(c,'chain').result.fp>0);
  }
});

test('re-pick decisions preserve the bass member and release before reuse',()=>{
  for(const rate of rates) for(const id of [pick,ring]){
    const c=select(rate,id);
    const {events,result}=run(c,'unique');
    const notes=decode(events).voices;
    assert.equal(notes.filter(x=>x.key===36).length,1);
    assert.equal(result.tags.inheritedBend,0);
    assert.equal(result.fp,0);
    if(id===pick){
      assert(events.some(e=>e.type==='on' && e.why==='repick'));
      assert.equal(result.tp,6);
      assert.equal(result.tags.earlyOff+result.tags.lateOff,0);
    }
    assert(notes.filter(x=>x.key===48).every(n=>n.ch!==notes[0].ch && n.off<=notes[0].off));
    assert(result.tp>=run(c,'cautious').result.tp);
  }
});

test('short-cycle lock follows the high bend without attacking the intermediate pitches',()=>{
  for(const rate of rates) for(const c of fixtures(rate)) if(c.ref.id==='S02-range'){
    const prior=run(c,'reference').result;
    const after=run(c,'high').result;
    assert.equal(after.tp,c.ref.notes.length);
    assert.equal(after.fp,0);
    assert(after.expression.motionRmsCents<prior.expression.motionRmsCents);
    assert(after.expression.coverage>=prior.expression.coverage);
  }
});

test('two-component interference alone cannot keep a played voice alive',()=>{
  for(const rate of rates) for(const key of [36,50]) for(const f of [50,60]){
    const c=select(rate,'noise-'+key+'-hum'+f);
    const {result:s}=run(c,'shield');
    assert.deepEqual([s.tp,s.fp,s.tags.earlyOff,s.tags.lateOff],[1,0,0,0]);
    if(key===36 && f===60){
      const factory=()=>stream(rate,variants.shield);
      const cuts=[30,39,73,1014,1040].map(ms=>samples(rate,ms));
      assert.deepEqual(checkPrefixes(c.audio,rate,factory,cuts,variable),[]);
      const p=factory();
      p(c.audio.slice(0,samples(rate,600)),0);
      assert.equal(p.stop(samples(rate,600)-1).filter(e=>e.type==='off').length,1);
    }
  }
});

test('a third mains component releases cleanly without cutting normal level C2 or D3',()=>{
  for(const rate of rates) for(const c of interference(rate)){
    if(c.slice!=='rich' || c.ref.level!==.09) continue;
    const {result:s}=run(c,'threeLine');
    assert.equal(s.tp,1);
    assert.equal(s.tags.earlyOff,0);
  }
});

test('articulation stays causal and deterministic with diagnostics, overload and irregular blocks',()=>{
  const strip=events=>events.map(({b,a,d,...e})=>e);
  for(const rate of rates) for(const id of [pair,pick]){
    const c=select(rate,id);
    const factory=observe=>stream(rate,variants.unique,observe);
    const expected=run(c,'unique').events;
    const diagnostic=[];
    const seen=replay(c.audio,rate,factory(f=>diagnostic.push(f)),{blocks:[64],work:1});
    assert.deepEqual(seen.events,expected);
    if(id===pair) assert(diagnostic.some(f=>f.series?.k===2));
    const time=ms=>samples(rate,ms);
    const cuts=(id===pair?[76,99,102,328]:[224,299,315,413]).map(time);
    assert.deepEqual(checkPrefixes(c.audio.slice(0,cuts.at(-1)+257),rate,()=>factory(),cuts,variable),[]);
    for(const blocks of schedules()){
      const got=replay(c.audio,rate,factory(),{blocks,work:1});
      assert.deepEqual(strip(got.events),strip(expected));
    }
    const at=64*Math.ceil(c.ref.notes[0].on/64);
    const late=run(c,'unique',{stall:{[at]:time(42)}}).events;
    assert.deepEqual(strip(late),strip(expected));
    assert(late.some((e,i)=>e.d>expected[i].d));
    const process=factory();
    const end=time(id===pair?170:250),events=process(c.audio.slice(0,end),0);
    const active=events.filter(e=>e.type==='on').length-events.filter(e=>e.type==='off').length;
    assert.equal(process.stop(end-1).filter(e=>e.type==='off').length,active);
    assert.deepEqual(process.stop(end-1),[]);
    assert.throws(()=>process(c.audio,0),/discontinuity/);
    assert.deepEqual(factory()(new Float64Array(time(80)),0),[]);
    const original=replay(c.audio,rate,old(rate,controls.softCombined),{blocks:[64],work:1});
    assert.deepEqual(run(c,'reference').events,original.events);
  }
});
