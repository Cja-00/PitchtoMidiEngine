import test from 'node:test';
import assert from 'node:assert/strict';
import {decodeWav,encodeWav,hz,samples,sha} from './audio.mjs';
import {replay,scripted,schedules,checkPrefixes,variable} from './replay.mjs';
import {fixtures,anchors} from './synthetic.mjs';
import {audit,mix} from './stems.mjs';

for(const rate of [44100,48000]) {
  test(rate+' Hz, impulse at varied offsets, lookahead and partition invariance',()=>{
    for(const blocks of schedules()) {
      const positions=new Set();
      let b=0;
      for(const size of blocks) {
        for(const offset of [0,1,Math.floor(size/2),size-1]) positions.add(b+offset);
        b+=size;
      }
      const audio=new Float64Array(2*b+111);
      const peaks=[...positions];
      for(const p of peaks) audio[p]=.5;
      const pass=replay(audio,rate,(input,i)=>{
        assert.equal(input.byteLength,input.buffer.byteLength);
        return Array.from(input.entries()).filter(([,x])=>x).map(([j])=>({u:i+j}));
      },{blocks,trace:true});
      assert.deepEqual(pass.events.map(e=>e.u),peaks);
      assert.deepEqual(pass.dry,audio);
      assert.equal(pass.records.at(-1).b,audio.length);
      const events=peaks.map(t=>({target:t,lookahead:90,u:t+90}));
      const result=replay(audio,rate,scripted(events),{blocks,work:1,trace:true});
      assert.equal(result.events.length,events.length);
      for (const e of result.events) {
        const j=result.records.findIndex(row=>row.b>e.u);
        assert.equal(e.b,result.records[j].b);
        assert.equal(e.a,e.b+1);
        assert.equal(e.d,result.records[j+1]?.b??audio.length+blocks[result.records.length%blocks.length]);
      }
    }
  });

  test(rate+' Hz, split and unsplit prefixes reject illegal future normalization',()=>{
    const input=Float64Array.from({length:510},(_,i)=>.2*Math.sin(i));
    const cuts=[63,64,65,97,222,321];
    const good=()=> (x,i)=>Array.from(x,(value,j)=>({u:i+j,value}));
    assert.deepEqual(checkPrefixes(input,rate,good,cuts,variable),[]);
    // Fault 1 lies about the input dependency of the first sample of each block.
    const bad=()=> (x,i)=>[{u:i,value:Math.max(...x)}];
    const faults=checkPrefixes(input,rate,bad,cuts,variable);
    assert(faults.length>0);
    assert(faults.every(f=>f.cut===-1));
    // Fault 2 waits for the whole file and then falsely declares the maximum as known at u=0.
    const global=()=>{
      let peak=0;
      return (x,i)=>{
        peak=Math.max(peak,...x);
        return i+x.length===510 ? [{u:0,value:peak}]:[];
      };
    };
    assert.equal(checkPrefixes(input,rate,global,cuts,variable).length,2*cuts.length);
  });

  test(rate+' Hz, identical analysis feed and script while dry path reverses',()=>{
    const audio=new Float64Array(1200).fill(.75);
    const switches=[45,480,530], rows=[{u:128},{u:600}];
    const play=mode=>replay(audio,rate,scripted(rows),{mode,switches,blocks:variable});
    const pass=play('pass'),mute=play('mute'),toggle=play('toggle');
    for (const r of [mute,toggle]) {
      assert.equal(r.tap,pass.tap);
      assert.deepEqual(r.events,pass.events);
    }
    assert.deepEqual(pass.dry,audio);
    assert(mute.dry.every(x=>x===0));
    assert.equal(toggle.dry[44],.75);
    assert.equal(toggle.dry[420],0);
    assert(toggle.dry[529]>toggle.dry[530] && toggle.dry[529]>0);
    assert.equal(toggle.dry.at(-1),0);
    for(let i=1;i<audio.length;i++) assert(Math.abs(toggle.dry[i]-toggle.dry[i-1])<=.75/samples(rate,5)+1e-12);
  });
}

test('stalled worker rolls through multiple boundaries and reset discards backlog',()=>{
  const audio=new Float64Array(129);
  const play=stall=>replay(audio,48000,scripted([{u:63},{u:64},{u:128}]),{stall});
  const stalled=play({64:150});
  assert.deepEqual(stalled.events.map(e=>e.a),[214,214,214]);
  assert.deepEqual(stalled.events.map(e=>e.d),[257,257,257]);
  assert(stalled.cost.misses>0 && stalled.cost.maxBacklog>=86);
  assert.deepEqual(play({}).events.map(e=>e.d),[64,128,129]);
  assert.throws(()=>replay(audio,48000,scripted([{u:5,target:4,lookahead:9}])),/lookahead/);
});

test('PCM24 roundtrip, metadata, stereo and truncation rejection',()=>{
  const x=Float64Array.from([-.987,-.01,.98]);
  const wav=encodeWav(x,44100), d=decodeWav(wav);
  assert.equal(wav.length,54);
  assert.equal(d.bits,24);
  assert(d.audio.every((a,i)=>Math.abs(a-x[i])<2e-7));
  assert.throws(()=>decodeWav(wav.subarray(0,50)));
  wav.writeUInt16LE(2,22);
  assert.throws(()=>decodeWav(wav),/mono/);
});

test('two-rate synthetic intent, known nonzero samples, exact collision and bend landmarks',()=>{
  for(const rate of [44100,48000]) {
    const all=new Map(Array.from(fixtures(rate),c=>[c.ref.id,c]));
    assert.equal(all.size,16);
    const pure=all.get('S01-pure-C3'),even=all.get('S01-even-C2');
    assert.deepEqual(pure.audio,even.audio);
    assert.notEqual(pure.ref.notes[0].key,even.ref.notes[0].key);
    assert(pure.ref.exclude && even.ref.exclude);
    assert.equal(all.get('S01-timbre').ref.notes.length,1);
    assert.equal(all.get('S02-bend').ref.notes[1].curve[100][1],61);
    assert.equal(all.get('S02-bend').ref.notes[1].curve[200][1],59);
    assert.deepEqual(all.get('S02-range').ref.notes.map(n=>n.key),anchors);
    for (const {audio,ref} of all.values()) {
      const d=decodeWav(encodeWav(audio,rate));
      assert.equal(d.frames,ref.frames);
      assert.equal(d.rails,0);
      assert.equal(d.peak===0,ref.id==='silence');
    }
    const i=samples(rate,10);
    const expected=.13*Math.exp(-i/(.8*rate))*Math.sin(2*Math.PI*130.8127826502993*i/rate);
    assert(Math.abs(expected-pure.audio[samples(rate,100)+i])<1e-10);
  }
});

test('M01 controlled offsets, RMS, common headroom and parent isolation',()=>{
  const rate=48000;
  const stems=[36,48,55].map((key,i)=>({
    key,rate,on:0,performance:'p'+i,session:'A',split:'dev',sha256:sha(String(i)),
    audio:Float64Array.from({length:rate*2},(_,j)=>.6*Math.sin(2*Math.PI*hz(key)*j/rate))
  }));
  const names=new Set(), gains=new Set();
  for(const {audio,ref} of mix(stems)) {
    const [bass,upper]=ref.notes;
    assert.equal(upper.on-bass.on,ref.dt*48);
    assert.equal(upper.off<bass.off,ref.first==='upper');
    assert(audio.every(x=>Math.abs(x)<=.900001));
    const rms=n=>Math.sqrt(stems.find(s=>s.key===n.key).audio.subarray(0,4800).reduce((s,x)=>s+x*x,0)/4800)*n.gain;
    assert(Math.abs(20*Math.log10(rms(upper)/rms(bass))-ref.db)<1e-9);
    names.add(ref.id); gains.add(ref.commonGain);
  }
  assert.equal(names.size,80);
  assert.equal(gains.size,1);
  assert.throws(()=>audit([...stems,{...stems[0],session:'B',split:'holdout'}]),/Cross-partition/);
});
