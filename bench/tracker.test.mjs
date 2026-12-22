import test from 'node:test';
import assert from 'node:assert/strict';
import {hz,samples} from './audio.mjs';
import {tracker,methods,cacheFrames,cached,policy} from './tracker.mjs';
import {fit} from './evidence.mjs';
import {replay,checkPrefixes,variable,schedules} from './replay.mjs';
import {decode} from './score.mjs';
import {draw} from './synthetic.mjs';
import {trials} from './trials.mjs';

function passage(rate){
  const audio=new Float64Array(samples(rate,340));
  draw(audio,rate,{key:36,on:92,off:samples(rate,220)},{seed:42});
  draw(audio,rate,{key:55,on:samples(rate,91),off:samples(rate,250)},{seed:45,level:.05});
  return audio;
}

test('trailing estimators recover a steady low C, including the 44.1 kHz hop pattern',()=>{
  for(const rate of [44100,48000]){
    const audio=new Float64Array(samples(rate,100));
    draw(audio,rate,{key:36,on:0,off:audio.length});
    for(const mono of [true,false]){
      const frames=cacheFrames(audio,rate,mono);
      assert.equal(frames.length,50);
      frames.forEach((f,i)=>assert.equal(f.u+1,samples(rate,2*(i+1))));
      const frame=frames[35];
      assert(Math.abs(frame.list[0].pitch-36)<.5);
      for(const m of mono?['M']:['A','B','C']){
        const scores=fit(frame,m);
        assert(scores.some(q=>Math.abs(q.pitch-36)<.5 && q.support>.25));
        assert(scores.every(q=>Number.isFinite(q.level) && q.level>=0 && Number.isFinite(q.support)));
      }
    }
  }
});

test('live and cached observations agree across rates, blocks, dry switches and feedback',()=>{
  for(const rate of [44100,48000]){
    const audio=passage(rate);
    for(const method of methods){
      const frames=cacheFrames(audio,rate,method==='M');
      const expected=JSON.stringify(frames);
      for(const feedback of [false,true]){
        const options={feedback};
        const fits=feedback?null:frames.map(f=>fit(f,method));
        const reference=replay(audio,rate,cached(rate,method,frames,options,null,fits),{work:1});
        assert(reference.events.some(e=>e.type==='on'));
        const strip=rows=>rows.map(({a,d,b,...e})=>e);
        for(const [i,blocks] of schedules().entries()){
          const live=replay(audio,rate,tracker(rate,method,options),
            {blocks,work:1,mode:['pass','mute','toggle'][i%3],switches:[4,200,930]});
          assert.equal(live.tap,reference.tap);
          assert.deepEqual(strip(live.events),strip(reference.events));
          if(blocks[0]===64 && blocks.length===1) assert.deepEqual(live.events,reference.events);
          assert(live.events.every(e=>e.u<e.b && e.b<e.a && e.a<=e.d));
          const decoded=decode(live.events);
          assert.deepEqual(decoded.issues,[]);
          assert.equal(decoded.open,0);
          if(method==='M') assert(decoded.voices.every(v=>v.ch===2));
        }
      }
      assert.equal(JSON.stringify(frames),expected,'fit mutated proposals');
    }
  }
});

test('prefix changes and split callbacks cannot alter emitted observations',()=>{
  for(const method of methods){
    const a=passage(48000).slice(0,6400);
    assert.deepEqual(checkPrefixes(a,48000,()=>tracker(48000,method),[2129,4415],variable),[]);
    const r=tracker(48000,method);
    r(a.slice(0,3000),0);
    assert.throws(()=>r(a.slice(4100),4100),/Discontinuity/);
    r.stop(2999);
    assert.deepEqual(r.stop(2999),[]);
    assert.deepEqual(replay(new Float64Array(6400),48000,tracker(48000,method)).events,[]);
  }
});

test('a bend crosses a semitone on one member, dropout grace, release, neutral reuse and overload',()=>{
  const state=policy(48000),out=[];
  const send=(i,...notes)=>state.advance(96*i-1,notes.map(pitch=>({pitch,support:.7,level:.1})),out);
  send(1,36,59); assert.equal(out.length,0);
  send(2,36,59);
  for(let i=3;i<13;i++) send(i,36,59+(i-2)*.2);
  send(13,36); send(14,36,61);
  for(let i=15;i<=25;i++) send(i,36);
  send(26,36,67);send(27,36,67);
  out.push(...state.stop(96*28));
  const capture=decode(out.map((e,i)=>({...e,seq:i+1,d:e.u+1})));
  assert.equal(capture.open,0);
  assert.deepEqual(capture.issues,[]);
  assert.deepEqual(capture.voices.map(v=>[v.key,v.ch]),[[36,2],[59,3],[67,3]]);
  assert.equal(capture.voices[2].initial,67);
  assert.equal(capture.voices[1].off,96*25);
  assert(Math.abs(capture.voices[1].points.at(-1)[1]-61)<.01);
  const many=[36,43,50,57,64,67,78];
  send(29,...many);send(30,...many);
  assert.equal(state.held().length,6);
  assert.equal(state.stop(96*31).filter(e=>e.type==='off').length,6);
});

test('measured callback queue charges work and retains ordered events on a stall',()=>{
  const rate=48000;
  const r=replay(new Float64Array(600),rate,(_,i)=>[{type:'cue',u:i}],
    {blocks:[64],measured:true,stall:{64:300},trace:true});
  assert(r.cost.lateBlocks>0);
  r.records.forEach((x,i)=>{
    const compute=Math.ceil((x.t1-x.t0)*rate/1000);
    assert.equal(x.ready,x.start+compute+x.extra);
    assert.equal(r.events[i].a,x.ready);
    assert(r.events[i].d>=x.ready);
  });
});

test('synthetic grid preserves both orders, repeatable parents and phase offsets',()=>{
  const a=[...trials(48000)];
  assert.equal(a.length,112);
  assert.equal(new Set(a.map(c=>c.ref.id)).size,a.length);
  const grid=a.filter(c=>c.slice==='grid');
  assert.equal(grid.length,80);
  assert.equal(new Set(grid.flatMap(c=>c.ref.parents)).size,3);
  assert(grid.every(c=>c.ref.split==='synthetic' && !c.ref.exclude));
  for(const key of [48,55]){
    const shifts=a.filter(c=>c.ref.id.startsWith('phase-'+key+'-')).map(c=>c.ref.notes[1].on-28800);
    assert.equal(new Set(shifts).size,8);
    assert(Math.max(...shifts)<48000/hz(key));
  }
});
