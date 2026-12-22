import test from 'node:test';
import assert from 'node:assert/strict';
import {score,decode} from './score.mjs';
import {probe,probeRef,fromWire,midiFile,portEvents} from './probe.mjs';
import {readJSON} from './audio.mjs';
import {replay,scripted} from './replay.mjs';

const ref={rate:48000,frames:48000,notes:[{id:'a',key:36,on:4800,off:24000}]};
const on=(ms,key=36,ch=2)=>({type:'on',ch,key,velocity:90,d:4800+48*ms,o:4800});
const off=(ms,key=36,ch=2)=>({type:'off',ch,key,d:4800+48*ms});
const seq=rows=>rows.map((r,i)=>({...r,seq:i+1}));
const run=(rows,r=ref)=>score(r,seq(rows));
const count=(s,t)=>s.curve.find(p=>p.ms===t).count;

test('measured send and receipt use separate clocks relative to a common epoch',()=>{
  const log={epoch:123000,rate:48000,ticksPerSecond:1000000,
    messages:[{word:0x603c91,d:0,sentTicks:1000,result:0}],
    received:[{word:0x603c91,ticks:126001}]};
  assert.equal(portEvents(log,'sent')[0].d,48);
  assert.equal(portEvents(log,'received')[0].d,145);
  assert.equal(portEvents(log,'received')[0].ch,2);
  assert.throws(()=>portEvents({...log,received:undefined},'received'));
});

test('hand-authored N03 sample clocks, script, deadlines and joint outcome',()=>{
  const r=readJSON(new URL('./fixtures/N03.ref.json',import.meta.url));
  const rows=readJSON(new URL('./fixtures/N03.events.json',import.meta.url));
  const result=replay(new Float64Array(r.frames),48000,scripted(rows),{work:24});
  assert.deepEqual(result.events,rows);
  const s=score(r,result.events);
  assert.deepEqual([10,20,30,50].map(t=>count(s,t)),[0,0,1,2]);
  assert.equal(s.joint.success,1);
  assert.equal(s.chords[30].complete,0);
  assert.equal(s.chords[50].complete,1);
  assert.equal(s.p95Ms,1600/48);
  assert.throws(()=>run([{...on(1),a:4900}]),/Backdated/);
});

test('opaque events, exact two-note delivery, complete expression and order',()=>{
  const r={...ref,notes:[ref.notes[0],{id:'b',key:48,on:4800,off:24000}]};
  const s=run([on(0),on(0,48,3),off(400),{...on(400,48,3),velocity:0}],r);
  assert.deepEqual([s.tp,s.fp,s.fn,s.open,s.expression.coverage,s.expression.stillMaxCents],[2,0,0,0,1,0]);
  assert.equal(s.issues.length,0);
  assert.equal(s.joint.success,1);
});

test('late starts and no-output control retain all attacks',()=>{
  const s=run([on(41),off(400)]);
  assert.deepEqual([s.tp,count(s,30),count(s,50),s.medianMs],[1,0,1,41]);
  assert.equal(run([on(80)]).tp,1);
  const late=run([on(81),off(400)]);
  assert.deepEqual([late.tp,late.fp,late.fn,late.tags.lateAttack],[0,1,1,1]);
  const mute=run([]);
  assert.deepEqual([mute.medianMs,mute.recall,mute.precision,mute.missRate],[null,0,null,1]);
  assert.equal(run([on(20)],{...ref,notes:[{...ref.notes[0],off:5600}]}).curve.at(-1).count,0);
});

test('wrong octave then correct attack vs a bend-only correction',()=>{
  const s=run([on(0,48),off(5,48),on(25),off(400)]);
  assert.deepEqual([s.tp,s.fp,s.tags.octave,s.tags.wrongFirst,count(s,30),s.curve[4].cleanFraction],[1,1,1,1,1,0]);
  const b=run([on(0,48),{type:'bend',ch:2,value:6144,d:5000},off(400,48)]);
  assert.deepEqual([b.tp,b.fp,b.fn],[0,1,1]);
});

test('60 ms repeat cannot be credited to first onset, duplicate is an extra',()=>{
  const r={...ref,notes:[{...ref.notes[0],off:7680},{id:'b',on:7680,off:24000,key:36}]};
  const s=run([on(70),on(75,36,3),off(200,36,3),off(400)],r);
  assert.deepEqual([s.tp,s.fn,s.fp,s.perNote[0].matched,s.tags.duplicate],[1,1,1,false,1]);
  assert.equal(s.curve[1].fraction,.5);
});

test('maximum-cardinality pairing can displace a closer match and respects pitch tolerance',()=>{
  const r={...ref,notes:[{...ref.notes[0],key:36.5},{id:'b',key:36,on:4896,off:24000}]};
  const rows=seq([on(0),on(3,37,3),on(5)]);
  const s=score(r,rows);
  assert.deepEqual(s.perNote.map(n=>n.seq),[1,3]);
  const late=run([on(2),on(6,37,3)],r);
  assert.deepEqual(late.perNote.map(n=>n.seq),[2,1]);
  assert.equal(score(r,rows,{tol:25}).tp,1);
});

test('silence, panic cleanup, missing release, early/late cuts and malformed traces',()=>{
  const s=run([on(0),{type:'reset',d:40000}],{...ref,notes:[]});
  assert.deepEqual([s.fp,s.recall,s.tags.hanging,s.open,s.falsePerMinute],[1,null,1,0,60]);
  assert.equal(s.issues[0].type,'panicCleanup');
  assert.equal(run([on(0),off(379)]).tags.earlyOff,1);
  const late=run([on(0),off(601)]);
  assert.equal(late.tags.hanging,1);
  assert.equal(late.tags.lateOff,1);
  assert.equal(run([off(3)]).issues[0].type,'orphanOff');
  assert.throws(()=>decode([{...on(0),seq:1},{...off(2),seq:1}]));
  assert.throws(()=>run([on(1)],{...ref,exclude:'ambiguous'}));
});

test('independently scripted member bends, swap for ≥3 frames, release and stale reuse',()=>{
  const w=probe(48000),r=probeRef(48000);
  const rows=fromWire(w);
  const s=score(r,rows);
  assert.equal(s.tp,3);
  assert.equal(s.expression.swaps,0);
  assert(s.expression.motionRmsCents<.3);
  const corrupt=rows.filter(e=>!(e.type==='bend' && e.ch===3 && e.d===81600));
  const bad=score(r,corrupt);
  assert.deepEqual([bad.tags.inheritedBend,bad.fp,bad.fn],[1,1,1]);
  const wrong=run([on(0),on(0,48,3),{type:'bend',ch:2,value:10240,d:9600},
    {type:'bend',ch:3,value:6144,d:9600},off(400),off(400,48,3)],
    {...ref,notes:[ref.notes[0],{...ref.notes[0],key:48,id:'b'}]});
  assert.equal(wrong.expression.stillMaxCents,1200);
  assert.equal(wrong.expression.swaps,1);
  const leak=rows.map(e=>e.ch===3 && e.type==='bend'?{...e,ch:2}:e);
  assert(score(r,leak).expression.motionRmsCents>20);
});

test('probe variants, 14-bit byte order and exact sample tick timing in exported SMF',()=>{
  for (const rate of [44100,48000]) for (const opts of [{},{gap:1},{gap:64},{prebend:true},{transpose:5,swap:true}]) {
    const w=probe(rate,opts),r=probeRef(rate,opts), s=score(r,fromWire(w));
    assert.equal(s.tp,3);
    assert.equal(s.open,0);
    assert(s.expression.motionRmsCents<.3);
    assert.deepEqual(w.messages[0].bytes,[176,101,0]);
    assert(w.messages.some(e=>e.bytes[1]===85 && e.bytes[2]===66));
    const file=midiFile(w);
    assert.equal(file.readUInt16BE(12),rate/4);
    assert.equal(file.readUInt32BE(18),file.length-22);
    let t=0,p=29;
    for(const m of w.messages) {
      let len=0,b;
      do {b=file[p++]; len=len*128+(b&127);} while (b&128);
      t+=len;
      assert.equal(t,m.d);
      assert.deepEqual([...file.subarray(p,p+3)],m.bytes);
      p+=3;
    }
  }
});
