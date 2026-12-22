import assert from 'node:assert/strict';
import {samples} from './audio.mjs';

// WinMM logs share a high-resolution counter. Never use the planned wire time
// as an observed timestamp or align captures using their first Note On.
export function portEvents(log,boundary) {
  const {rate,ticksPerSecond,epoch}=log;
  assert(['sent','received'].includes(boundary) && Number.isSafeInteger(epoch) && ticksPerSecond>0);
  const received=boundary==='received';
  const rows=received?log.received:log.messages;
  assert(Array.isArray(rows),'Requested boundary was not captured');
  const messages=[];
  for (const row of rows) {
    if (!received) assert(row.result===0 && row.sentTicks!=null,'Source send failed');
    const ticks=received?row.ticks-epoch:row.sentTicks;
    assert(Number.isSafeInteger(ticks));
    const status=row.word & 255;
    if (ticks<0 || ![128,144,176,224].includes(status&240)) continue;
    messages.push({seq:messages.length+1,d:Math.ceil(ticks*rate/ticksPerSecond),
      bytes:[status,(row.word>>8)&127,(row.word>>16)&127]});
  }
  return fromWire({messages});
}

// The 500 ms setup interval is part of this file, unlike the relative times on the card.
export function probe(rate,{gap=0,swap=false,transpose=0,memberRange=48,prebend=false}={}) {
  assert([44100,48000].includes(rate) && Number.isInteger(gap) && gap>=0 && gap<rate*.1);
  const sample=ms=>samples(rate,ms+500);
  const a=swap?3:2, b=swap?2:3;
  const messages=[];
  const add=(d,status,ch,x,y)=>messages.push({d,seq:messages.length+1,bytes:[status+ch-1,x,y]});
  const rpn=(ch,parameter,value)=>{
    const cc=(id,v)=>add(0,176,ch,id,v);
    cc(101,0);cc(100,parameter);cc(6,value);
    if (parameter===0) cc(38,0);
    cc(101,127);cc(100,127);
  };
  rpn(1,6,6);
  rpn(1,0,2);
  for (let ch=2;ch<=7;ch++) rpn(ch,0,memberRange);
  const bend=(t,ch,st)=>{
    // The wire motion always assumes ±48. A different RPN tests range mismatch.
    const w=Math.round(8192+8192*st/48);
    add(t,224,ch,w&127,w>>7);
  };
  const on=(t,ch,k)=>add(t,144,ch,k+transpose,96);
  const off=(t,ch,k)=>add(t,128,ch,k+transpose,0);
  const ramp=(ms,ch,from,to)=>{
    for(let i=0;i<=40;i++) bend(sample(ms+5*i),ch,from+(to-from)*i/40);
  };
  bend(sample(0),a,0); on(sample(0),a,60);
  bend(sample(200),b,prebend?1:0); on(sample(200),b,64);
  ramp(400,b,prebend?1:0,2);
  ramp(800,a,0,-1);
  off(sample(1200),b,64);
  bend(sample(1200)+gap,b,0); on(sample(1200)+gap,b,69);
  ramp(1400,a,-1,0);
  off(sample(1800),a,60); off(sample(2000),b,69);
  return {kind:'phase2-mpe-v1',rate,memberRange,gap,swap,transpose,prebend,messages};
}

export function fromWire({messages}) {
  const out=[];
  for (const {seq,d,bytes} of messages) {
    const [status,x,y]=bytes;
    const base={d,seq,ch:(status&15)+1,bytes};
    switch (status&240) {
      case 128: case 144:
        out.push({...base,type:(status&240)===128||!y?'off':'on',key:x,velocity:y});
        break;
      case 224: out.push({...base,type:'bend',value:x+128*y}); break;
      case 176: break; // Preserve setup in raw capture, require explicit range for scoring.
      default: throw new Error('Unexpected MIDI status');
    }
  }
  return out;
}

// Independent expected trajectories use musical times, not decoded wire data.
export function probeRef(rate,{gap=0,transpose=0,prebend=false}={}) {
  const t=ms=>samples(rate,ms+500);
  function note(id,key,on,off,curve,delay=0) {
    const n={id,key:key+transpose,on:t(on)+delay,off:t(off)};
    if (curve) n.curve=Array.from({length:(off-on)/5},(_,i)=>{
      const ms=on+i*5;
      return [t(ms),key+transpose+curve(ms)];
    });
    return n;
  }
  const b=note('B',64,200,1200,x=>x<400?(prebend?1:0):x>600?2:
      (prebend?1:0)+(prebend?1:2)*(x-400)/200);
  if (prebend) b.key++;
  return {id:'MPE-reference',rate,frames:3*rate,notes:[
    note('A',60,0,1800,x=>x<=800?0:x<=1000?-(x-800)/200:x<=1400?-1:x<1600?(x-1600)/200:0),
    b,note('C',69,1200,2000,null,gap)]};
}

function vlq(n) {
  const a=[n&127];
  while ((n>>>=7)>0) a.unshift(128|(n&127));
  return a;
}

// Format 0, one tick per source sample using a quarter second per quarter note.
export function midiFile(wire) {
  const header=Buffer.alloc(22);
  header.write('MThd'); header.writeUInt32BE(6,4);
  header.writeUInt16BE(1,10);
  header.writeUInt16BE(wire.rate/4,12);
  header.write('MTrk',14);
  const track=[0,255,81,3,3,208,144];
  let last=0;
  for (const {d,bytes} of wire.messages) {
    assert(d>=last);
    track.push(...vlq(d-last),...bytes);
    last=d;
  }
  track.push(0,255,47,0);
  header.writeUInt32BE(track.length,18);
  return Buffer.concat([header,Buffer.from(track)]);
}
