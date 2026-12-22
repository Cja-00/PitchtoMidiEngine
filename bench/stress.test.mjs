import test from 'node:test';
import assert from 'node:assert/strict';
import {random,hz} from './audio.mjs';
import {magnitude} from './inspection.mjs';
import {score} from './score.mjs';
import {replay,scripted} from './replay.mjs';

test('fixed-frequency inspection has known amplitude and phase cancellation at both rates',()=>{
  for (const rate of [44100,48000]) {
    const f=hz(48);
    const y=Float64Array.from({length:rate},(_,i)=>.4*Math.sin(2*Math.PI*f*i/rate));
    const tone=x=>magnitude(x,0,rate,rate,f);
    assert(Math.abs(tone(y)-.4)<1e-6);
    const quiet=y.map(x=>-.5*x);
    assert(Math.abs(tone(y.map((x,i)=>x+quiet[i]))-.2)<1e-6);
    assert(tone(y.map((x,i)=>x-y[i]))===0);
  }
});

// Independent small exhaustive assignment, including short repeated pitches.
// A solver that always takes the nearest pitch or earliest time cannot pass.
function oracle(notes,events,rate) {
  const best=[Infinity,Infinity,Infinity];
  function enumerate(i,used,n,time,cents) {
    if (i===notes.length) {
      if (n<best[0] || (n===best[0] && (time<best[1] || (time===best[1] && cents<best[2]))))
        best.splice(0,3,n,time,cents);
      return;
    }
    enumerate(i+1,used,n+1,time,cents);
    const r=notes[i];
    for (const e of events) {
      if (used.has(e.seq) || Math.abs(r.key-e.key)>.5 ||
          e.d<r.on || e.d-r.on>.08*rate ||
          notes.some(x=>x.key===r.key && x.on>r.on && x.on<=e.d)) continue;
      used.add(e.seq);
      enumerate(i+1,used,n,time+e.d-r.on,cents+Math.abs(r.key-e.key)*100);
      used.delete(e.seq);
    }
  }
  enumerate(0,new Set(),0,0,0);
  return best;
}

test('independent matching oracle on 600 dense, repeated or fractional attack groups',()=>{
  const rng=random(671);
  const draw=n=>Math.floor(rng()*n);
  for(const rate of [44100,48000]) for(let i=0;i<300;i++){
    const notes=Array.from({length:4},(_,j)=>({
      id:'note'+j,key:48+draw(9)/4,on:draw(2800),off:5700
    }));
    const events=Array.from({length:5},(_,j)=>({
      type:'on',seq:j+1,ch:j+2,key:48+draw(3),d:draw(5400),velocity:80
    }));
    const result=score({notes,frames:6000,rate},events);
    let time=0,cents=0;
    for (const n of notes) {
      const entry=result.perNote.find(v=>v.id===n.id);
      if (!entry.matched) continue;
      time+=entry.d-n.on;
      cents+=Math.abs(n.key-events[entry.seq-1].key)*100;
    }
    assert.deepEqual([result.fn,time,cents],oracle(notes,events,rate));
    assert.equal(result.fp+result.tp,events.length);
    for(const d of result.curve) assert.equal(d.fraction,d.count/notes.length);
  }
});

test('arbitrary partitions, zero and nonzero work, short tails and queue stalls across 400 schedules',()=>{
  const rng=random(351);
  const draw=n=>Math.floor(n*rng());
  for(const rate of [44100,48000]) for(let i=0;i<200;i++) {
    const blocks=Array.from({length:1+draw(9)},()=>32+draw(225));
    const frames=1300+draw(3000), audio=new Float64Array(frames);
    const work=draw(145), boundaries=[], stall={};
    let t=0,k=0;
    while(t<frames) {
      t=Math.min(t+blocks[k++%blocks.length],frames);
      boundaries.push(t);
      if (draw(4)===0) stall[t]=draw(900);
    }
    const queue=boundaries.map((t,i)=>({u:t-1,i}));
    const result=replay(audio,rate,scripted(queue),{blocks,work,stall});
    let ready=0;
    assert.equal(result.events.length,queue.length);
    for (const e of result.events) {
      ready=Math.max(ready,boundaries[e.i])+work+(stall[boundaries[e.i]]??0);
      while (boundaries.at(-1)<ready) boundaries.push(boundaries.at(-1)+blocks[k++%blocks.length]);
      assert.equal(e.a,ready);
      assert.equal(e.d,boundaries.find(b=>b>=ready));
    }
  }
});
