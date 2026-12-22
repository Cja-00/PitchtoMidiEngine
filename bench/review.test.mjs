import test from 'node:test';
import assert from 'node:assert/strict';
import {blank,differences} from './review.mjs';
import {coherent,challenger} from './challenge.mjs';
import {cacheFrames,tracker} from './tracker.mjs';
import {replay} from './replay.mjs';
import {draw} from './synthetic.mjs';

test('blind packets omit cues, catch incomplete or copied reviews, and enforce exact adjudication boundaries',()=>{
  const audit={files:[{id:'only',rate:48000,sha256:'x',frames:96000,cues:[{key:59,at:1}]}]};
  const a=blank(audit);
  assert(!('cues' in a.clips[0]));
  a.reviewer='First';
  assert.throws(()=>differences(audit,a,a),/Unchecked/);
  a.clips[0].checked=true;
  a.clips[0].events=[{class:'intended',lo:400,on:500,hi:800,initialMidi:59,offLo:900,off:1000,offHi:2000}];
  assert.throws(()=>differences(audit,a,a),/distinct/);
  const b=structuredClone(a);
  b.reviewer='Second';
  const n=b.clips[0].events[0];
  n.on+=144;n.off+=720;n.initialMidi+=.25;
  assert.deepEqual(differences(audit,a,b).flags,[]);
  n.on++;n.off++;n.initialMidi+=.01;
  assert.deepEqual(differences(audit,a,b).flags.map(f=>f.reason),['attack','pitch','release']);
  Object.assign(n,{off:null,offLo:null,offHi:null,censored:true});
  assert(differences(audit,a,b).flags.some(f=>f.reason==='censored release'));
  b.clips[0].events=[];
  assert.equal(differences(audit,a,b).flags[0].reason,'event count');
  b.clips[0].sha256='y';
  assert.throws(()=>differences(audit,a,b),/Changed excerpt/);
});

test('harmonic test requires distinct, adjacent support in the long view',()=>{
  const testPitch=partials=>coherent({norm:1,peaks:partials.map(h=>({ms:32,v:.1,f:h*440}))},69);
  assert(testPitch([1,2,3]));
  assert(!testPitch([1,1,2]));
  assert(!testPitch([2,4,6]));
});

test('interventions preserve the control, never read the changed suffix, and leave no air-gap events',()=>{
  const rate=48000,a=new Float64Array(12000);
  draw(a,rate,{key:48,on:1024,off:5400},{seed:5});
  const b=a.slice(),cut=4441;
  b.fill(.8,cut);
  for(const method of ['A','B','C']){
    const expected=replay(a,rate,tracker(rate,method),{work:1}).events;
    for(const variant of ['base','coherence','novelty']){
      const play=x=>replay(x,rate,challenger(rate,method,cacheFrames(x,rate,false),variant),{work:1}).events;
      const left=play(a),right=play(b);
      if(variant==='base') assert.deepEqual(left,expected);
      assert.deepEqual(left.filter(e=>e.u<cut),right.filter(e=>e.u<cut));
      assert(left.every(e=>e.u>=1024 && e.u<10500));
    }
  }
});
