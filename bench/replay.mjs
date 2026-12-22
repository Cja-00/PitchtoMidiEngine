import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {percentile} from './score.mjs';
import {samples,random} from './audio.mjs';

export const variable=[32,128,64,256,48,96,192];
export function schedules(seed=71) {
  const rng=random(seed), shuffled=[...variable];
  for (let i=shuffled.length-1;i>0;i--) {
    const j=Math.floor(rng()*(i+1));
    [shuffled[i],shuffled[j]]=[shuffled[j],shuffled[i]];
  }
  return [[32],[64],[128],[256],variable,shuffled];
}

// Scripts are timing fixtures, deliberately independent of pitch and score labels.
// Each entry is released only once its required final sample has arrived.
export function scripted(script) {
  const sorted=script.map(({seq,d,a,b,...e},i)=>({...e,order:i}))
    .sort((x,y)=>x.u-y.u || x.order-y.order);
  let i=0;
  return (block,start)=>{
    const out=[];
    while (i<sorted.length && sorted[i].u<start+block.length) {
      const {order,...e}=sorted[i++];
      out.push(e);
    }
    return out;
  };
}

function waitUntil(t) {
  const diff=t-performance.now();
  if (diff>2) Atomics.wait(sleepCell,0,0,diff-1);
  while (performance.now()<t) { /* short remainder of paced run */ }
}
const sleepCell=new Int32Array(new SharedArrayBuffer(4));

export function replay(audio,rate,processBlock,options={}) {
  const {blocks=[64],work=0,stall={},cut=-1,mode='pass',switches=[],paced=false,trace=false}=options;
  assert(blocks.length && blocks.every(n=>Number.isSafeInteger(n)&&n>0));
  assert(Number.isInteger(work) && work>=0 && ['pass','mute','toggle'].includes(mode));
  const costs=[], records=[], events=[], boundaries=[], tap=createHash('sha256');
  const dry=new Float64Array(audio.length);
  const ramp=samples(rate,5);
  let gain=mode==='mute'?0:1, dest=gain, delta=0, remaining=0, control=0;
  let index=0, ready=0, lateBlocks=0, misses=0, maxBacklog=0, peakRss=process.memoryUsage.rss();
  const initialRss=peakRss, cpu=process.cpuUsage(), startTime=performance.now();
  for (let i=0;i<audio.length;) {
    const size=blocks[index++%blocks.length];
    const end=Math.min(audio.length,i+size);
    const parts=i<cut && cut<end ? [cut,end] : [end];
    for (const b of parts) {
      // A copy prevents an implementation from reading the suffix via .buffer.
      const block=audio.slice(i,b);
      const width=b-i;
      tap.update(Buffer.from(block.buffer,block.byteOffset,block.byteLength));
      if (paced) waitUntil(startTime+1000*b/rate);
      const t0=performance.now();
      const out=processBlock(block,i,rate);
      const t1=performance.now();
      const extra=stall[b]??0;
      assert(Number.isInteger(extra) && extra>=0);
      const elapsedUs=(t1-t0)*1000;
      costs.push(elapsedUs);
      const arrival=paced?Math.max(b,Math.ceil((t0-startTime)*rate/1000)):b;
    const compute=paced||options.measured?Math.ceil(elapsedUs*rate/1e6):work;
      const start=Math.max(arrival,ready);
      ready=start+compute+extra;
      maxBacklog=Math.max(maxBacklog,start-b);
      const deadline=b+(b<end?end-b:blocks[index%blocks.length]);
      if (ready>deadline) lateBlocks++;
      if (ready>b+width) misses++;
      boundaries.push(b);
      if (trace) records.push({i,b,arrival,start,ready,t0,t1,deadline,extra});
      for (const e of out) {
        assert(Number.isInteger(e.u) && e.u>=0 && e.u<b,'Invalid latest dependency');
        if (e.target!=null) assert(e.u>=e.target+(e.lookahead??0),'Uncharged lookahead');
        events.push({...e,seq:events.length+1,b,a:ready});
      }
      for (;i<b;i++) {
        if (mode==='toggle' && switches[control]===i) {
          dest=1-dest;
          delta=(dest-gain)/ramp;
          remaining=ramp;
          control++;
        }
        if (remaining>0) {
          gain+=delta;
          if (--remaining===0) gain=dest;
        }
        dry[i]=audio[i]*gain;
      }
      if (index%128===0) peakRss=Math.max(peakRss,process.memoryUsage.rss());
    }
  }
  // Continue only the sink clock to drain late decisions. Never feed padding.
  let cursor=0;
  for (const e of events) {
    while (boundaries.at(-1)<e.a) boundaries.push(boundaries.at(-1)+blocks[index++%blocks.length]);
    while (boundaries[cursor]<e.a) cursor++;
    e.d=boundaries[cursor];
  }
  const endRss=process.memoryUsage.rss();
  return {events,dry,tap:tap.digest('hex'),records,cost:{
    clock:paced?'paced':options.measured?'measured callback':'simulated',blocks,work,stall,callbacks:costs.length,misses,lateBlocks,
    maxBacklog,callbackUs:costs.reduce((total,t)=>total+t,0),
    medianUs:percentile(costs,.5),p95Us:percentile(costs,.95),p99Us:percentile(costs,.99),
    maxUs:percentile(costs,1),wallMs:performance.now()-startTime,cpuUs:process.cpuUsage(cpu),
    initialRss,endRss,sampledPeakRss:Math.max(endRss,peakRss)
  }};
}

// Check emitted observations even when the delivering callback straddles the cut.
export function checkPrefixes(audio,rate,factory,cuts,blocks) {
  const failures=[];
  for (const p of cuts) {
    assert(p>0 && p<audio.length);
    const quiet=audio.slice(), loud=audio.slice(), alternate=audio.slice();
    quiet.fill(0,p);
    loud.fill(.99,p);
    for(let j=p;j<alternate.length;j++) alternate[j]=j%2?.75:-.75;
    for (const cut of [-1,p]) {
      const traces=[quiet,loud,alternate].map(x=>replay(x,rate,factory(),{blocks,cut})
        .events.filter(e=>e.u<p || e.a<=p));
      if (traces.slice(1).some(t=>JSON.stringify(t)!==JSON.stringify(traces[0]))) failures.push({p,cut});
    }
  }
  return failures;
}
