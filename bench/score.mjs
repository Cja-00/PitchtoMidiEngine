import assert from 'node:assert/strict';
import {samples} from './audio.mjs';

export const deadlines = [5,10,15,20,30,50,80];
const ratio = (n,d) => d ? n/d : null;
const median = a => {
  const s = [...a].sort((x,y)=>x-y);
  return s.length ? (s[Math.floor((s.length-1)/2)] + s[Math.floor(s.length/2)])/2 : null;
};
export function percentile(a,p) {
  return a.length ? [...a].sort((x,y)=>x-y)[Math.ceil(p*a.length)-1] : null;
}
const within = (n,d,rate,window) => d >= (n.lo ?? n.on) && (d-n.on)*1000 <= rate*window;
const correct = (n,x,tol) => Math.abs(n.key - x.initial)*100 <= tol+1e-8;
const near = (a,b) => Math.abs(a-b)<=.500000001;

export function validate(ref) {
  const {notes,rate,frames} = ref;
  assert([44100,48000].includes(rate) && Number.isSafeInteger(frames) && frames>0);
  assert(Array.isArray(notes) && new Set(notes.map(n=>n.id)).size===notes.length,'Invalid reference IDs');
  for (const n of notes) {
    assert(n.id && Number.isFinite(n.key) && n.key>=0 && n.key<=127);
    const times=[n.lo??n.on,n.on,n.hi??n.on,n.offLo??n.off,n.off,n.offHi??n.off];
    assert(times.every((v,i)=>Number.isSafeInteger(v) && v>=(times[i-1]??0) && v<=frames)
           && n.off>n.on,'Invalid reference timing');
    let prev=n.on-1;
    for (const [t,k] of n.curve??[]) {
      assert(Number.isInteger(t) && t>prev && t<n.off && (k===null || Number.isFinite(k)));
      prev=t;
    }
  }
  assert(!ref.exclude && !ref.masks?.length, 'Excluded or ambiguous material must be adjudicated or sliced before scoring');
}

// Capture rows need only d, seq, type, ch and the corresponding MIDI data.
// At equal timestamps the order matters, particularly for immediate channel reuse.
export function decode(events,range=48) {
  const active = new Map(), bends = new Map(), voices = [], issues = [];
  const releasedBent = new Set();
  const rows = events.map(e=>({...e})).sort((a,b)=>a.d-b.d || a.seq-b.seq);
  const flag = (type,e) => issues.push({type,seq:e.seq,d:e.d});
  const shift = ch => ((bends.get(ch)??8192)-8192)*range/8192;
  assert(range>0 && range<=96 && new Set(rows.map(e=>e.seq)).size===rows.length,'Invalid range or duplicate seq');
  for (const e of rows) {
    const {ch,d,key,value} = e;
    assert(Number.isSafeInteger(d) && d>=0 && Number.isSafeInteger(e.seq),'Missing delivery or sequence');
    const times=[e.u==null?null:e.u+1,e.b,e.a,d].filter(t=>t!=null);
    assert(times.every((t,i)=>Number.isSafeInteger(t)&&t>=(times[i-1]??0)), 'Backdated event');
    if (e.type==='reset') {
      for (const v of active.values()) {
        v.cleanup=d;
        flag('panicCleanup',e);
      }
      active.clear();
      bends.clear();
      releasedBent.clear();
      continue;
    }
    assert(Number.isInteger(ch) && ch>=1 && ch<=16,'Expected one-based channel');
    const prev=active.get(ch);
    if (e.type==='bend') {
      assert(Number.isInteger(value) && value>=0 && value<=16383);
      bends.set(ch,value);
      // Even if the word is unchanged, a new bend after Off explicitly
      // initializes that member before the next On at this sample.
      releasedBent.delete(ch);
      if (prev) prev.points.push([d,prev.key+shift(ch)]);
      continue;
    }
    assert(['on','off'].includes(e.type) && Number.isInteger(key) && key>=0 && key<=127,'Invalid event');
    if (e.id!=null && [...active.values()].some(v=>v.id===e.id && v.ch!==ch)) flag('memberChange',e);
    if (e.type==='off' || e.velocity===0) {
      if (!prev || prev.key!==key || (prev.id!=null && e.id!=null && prev.id!==e.id)) {
        flag('orphanOff',e);
      } else {
        prev.off=d;
        active.delete(ch);
        if(shift(ch)!==0) releasedBent.add(ch);
      }
      continue;
    }
    assert(Number.isInteger(e.velocity) && e.velocity>=1 && e.velocity<=127);
    if (prev) {
      prev.cleanup=d;
      flag('occupiedMember',e);
    }
    const initial=key+shift(ch);
    const voice={...e,initial,points:[[d,initial]]};
    voice.staleBend=releasedBent.delete(ch);
    voices.push(voice);
    active.set(ch,voice);
  }
  return {voices,issues,open:active.size};
}

// Successive shortest augmenting paths. A reverse edge can undo an earlier choice.
// Lexicographic costs preserve the timing priority even at sub-cent pitch differences.
function associate(notes,voices,rate,window,tol) {
  const start=notes.length+voices.length, end=start+1;
  const graph=Array.from({length:end+1},()=>[]);
  function edge(from,to,delay=0,cents=0) {
    const f={to,delay,cents,free:true};
    const b={to:from,delay:-delay,cents:-cents,free:false,reverse:f};
    f.reverse=b;
    graph[from].push(f);
    graph[to].push(b);
    return f;
  }
  const choices=[];
  notes.forEach((n,i)=>{
    edge(start,i);
    const next=notes.find(m=>m.on>n.on && Math.abs(m.key-n.key)<1e-7);
    voices.forEach((x,j)=>{
      if (!within(n,x.d,rate,window) || !correct(n,x,tol)) return;
      if (next && x.d>=(next.lo??next.on)) return;
      choices.push([n,x,edge(i,notes.length+j,Math.abs(n.on-x.d),Math.round(1e6*Math.abs(n.key-x.initial)))]);
    });
  });
  voices.forEach((_,j)=>edge(notes.length+j,end));
  for (;;) {
    const prev=[], queue=[start], queued=new Set(queue);
    const time=graph.map(()=>Infinity), error=graph.map(()=>Infinity);
    time[start]=error[start]=0;
    for (let i=0;i<queue.length;i++) {
      const u=queue[i];
      queued.delete(u);
      for (const e of graph[u]) {
        if (!e.free) continue;
        const t=time[u]+e.delay, c=error[u]+e.cents, v=e.to;
        if (t>time[v] || (t===time[v] && c>=error[v])) continue;
        time[v]=t; error[v]=c; prev[v]=e;
        if (!queued.has(v)) { queue.push(v); queued.add(v); }
      }
    }
    if (!prev[end]) break;
    for (let v=end;v!==start;) {
      const e=prev[v];
      e.free=false; e.reverse.free=true; v=e.reverse.to;
    }
  }
  return new Map(choices.filter(([,,e])=>!e.free).map(([n,x])=>[n,x]));
}

function at(points,t,fallback) {
  let lo=0,hi=points?.length??0;
  while (lo<hi) {
    const m=(lo+hi)>>1;
    if (points[m][0]<=t) lo=m+1;
    else hi=m;
  }
  return lo ? points[lo-1][1] : fallback;
}
const live = (x,t) => x && x.d<=t && t<(x.off??x.cleanup??Infinity);
const pitch = (x,t) => at(x.points,t,x.initial);
const target = (n,t) => at(n.curve,t,n.key);
const extent = x=>x.off??x.cleanup??Infinity;

function expression(ref, matches) {
  const errors=[],still=[],moving=[],runs=new Map(),perVoice=[];
  let valid=0,swaps=0;
  const {notes,rate,frames}=ref;
  const histories=new Map(notes.map(n=>[n,[]]));
  for (let i=0,t=0;t<frames;t=samples(rate,++i*5)) {
    const observed=[];
    for (const n of notes) {
      if (t<n.on || t>=n.off) continue;
      const expected=target(n,t);
      if (expected===null) continue;
      valid++;
      const x=matches.get(n);
      if (!live(x,t)) continue;
      const actual=pitch(x,t), diff=100*(actual-expected);
      errors.push(Math.abs(diff));
      (n.curve?moving:still).push(Math.abs(diff));
      observed.push({n,expected,actual});
      histories.get(n).push({t,diff,expected,actual});
    }
    const pairs=new Set();
    for (let a=0;a<observed.length;a++) for (let b=0;b<a;b++) {
      const u=observed[a], v=observed[b];
      if (Math.abs(u.expected-v.expected)<.5 ||
          Math.abs(u.actual-v.expected)>=Math.abs(u.actual-u.expected) ||
          Math.abs(v.actual-u.expected)>=Math.abs(v.actual-v.expected)) continue;
      const key=JSON.stringify([u.n.id,v.n.id]);
      pairs.add(key);
      const count=(runs.get(key)??0)+1;
      runs.set(key,count);
      if (count===3) swaps++;
    }
    for (const k of runs.keys()) if (!pairs.has(k)) runs.delete(k);
  }
  for (const [n,h] of histories) {
    if (!h.length) continue;
    const size=Math.ceil(h.length/5);
    const early=median(h.slice(0,size).map(p=>p.diff)),late=median(h.slice(-size).map(p=>p.diff));
    const peak=h.reduce((p,q)=>Math.abs(q.expected-n.key)>Math.abs(p.expected-n.key)?q:p);
    const half=(peak.expected-n.key)/2;
    const crossing=field=>h.find(p=>(p[field]-n.key)/half>=1)?.t;
    const a=crossing('actual'), b=crossing('expected');
    perVoice.push({id:n.id,observed:h.length,driftCents:late-early,tailBiasCents:late,
      halfLagMs:half && a!=null && b!=null?(a-b)*1000/rate:null,peakErrorCents:peak.diff});
  }
  return {coverage:ratio(errors.length,valid),validFrames:valid,observedFrames:errors.length,
    medianAbsCents:median(errors),p95AbsCents:percentile(errors,.95),
    stillMaxCents:still.length?still.reduce((a,b)=>Math.max(a,b)):null,
    motionRmsCents:moving.length?Math.sqrt(moving.reduce((s,x)=>s+x*x,0)/moving.length):null,
    swaps,perVoice};
}

export function score(ref,events,{window=80,tol=50,range=48}={}) {
  validate(ref);
  const {rate,frames}=ref;
  const ms=s=>1000*s/rate;
  const notes=[...ref.notes].sort((a,b)=>a.on-b.on || String(a.id).localeCompare(String(b.id)));
  const {voices,issues,open}=decode(events,range);
  const matches=associate(notes,voices,rate,window,tol);
  const matched=new Set(matches.values());
  const extras=voices.filter(x=>!matched.has(x));
  const tp=matches.size,fp=extras.length,fn=notes.length-tp;
  const delays=[],releaseErrors=[];
  const tags={octave:0,thirdPartial:0,retrigger:0,duplicate:0,wrongFirst:0,lateAttack:0,
              earlyOff:0,lateOff:0,hanging:voices.filter(x=>x.off==null).length,inheritedBend:0};
  const tagged=extras.map(x=>{
    const labels=new Set();
    for (const n of notes) {
      const paired=matches.get(n);
      if (within(n,x.d,rate,window) && paired && correct(n,x,tol)) labels.add('duplicate');
      if (x.d<(n.lo??n.on) || x.d>=n.off) continue;
      const k=target(n,x.d);
      if (k===null) continue;
      if (near(Math.abs(k-x.initial),12)) labels.add('octave');
      if (near(x.initial-k,12*Math.log2(3))) labels.add('thirdPartial');
      if (paired && x.d>=paired.d && near(k,x.initial)) labels.add('retrigger');
      if (!paired && correct(n,x,tol) && ms(x.d-n.on)>window) labels.add('lateAttack');
    }
    for (const label of labels) tags[label]++;
    return {seq:x.seq,d:x.d,pitch:x.initial,labels:[...labels]};
  });
  const wrong=new Set();
  const timely=(n,t)=>{
    const x=matches.get(n);
    return !!x && ms(x.d-n.on)<=t && x.d<(n.offHi??n.off);
  };
  const perNote=notes.map(n=>{
    const x=matches.get(n);
    if (!x) return {id:n.id,matched:false};
    const delay=ms(x.d-n.on);
    delays.push(Math.max(0,delay));
    if (extras.some(e=>within(n,e.d,rate,window) && !correct(n,e,tol) &&
       (e.d<x.d || (e.d===x.d && e.seq<x.seq)))) {
      wrong.add(n);
      tags.wrongFirst++;
    }
    if (x.off!=null) {
      releaseErrors.push(ms(x.off-n.off));
      if (ms(x.off-(n.offLo??n.off)) < -20) tags.earlyOff++;
      if (ms(x.off-(n.offHi??n.off)) > 50) tags.lateOff++;
      if (ms(x.off-(n.offHi??n.off)) > 200) tags.hanging++;
    }
    return {id:n.id,matched:true,seq:x.seq,ch:x.ch,d:x.d,velocity:x.velocity,
      wrongFirst:wrong.has(n),signedDelayMs:delay,
      intervalMs:[ms(x.d-(n.hi??n.on)),ms(x.d-(n.lo??n.on))],
      offErrorMs:x.off==null?null:ms(x.off-n.off),
      unresolvedMs:x.off==null?ms(Math.max(0,(x.cleanup??frames)-n.off)):null};
  });
  for (const x of voices) {
    if (x.staleBend && notes.some(n=>within(n,x.d,rate,window) && n.key===x.key))
      tags.inheritedBend++;
  }
  const curve=deadlines.map(t=>{
    const hit=notes.filter(n=>timely(n,t));
    return {ms:t,count:hit.length,fraction:ratio(hit.length,notes.length),
      cleanFraction:ratio(hit.filter(n=>!wrong.has(n)).length,notes.length)};
  });

  const chords={30:{eligible:0,complete:0,short:0},50:{eligible:0,complete:0,short:0}};
  const groups=new Map();
  for (const n of notes) if (n.group!=null) {
    if (!groups.has(n.group)) groups.set(n.group,[]);
    groups.get(n.group).push(n);
  }
  for (const group of groups.values()) for (const [deadline,row] of Object.entries(chords)) {
    const first=Math.min(...group.map(n=>n.on));
    const t=Math.max(...group.map(n=>n.on))+samples(rate,Number(deadline));
    if (group.some(n=>n.off<=t)) {row.short++;continue;}
    row.eligible++;
    const held=notes.filter(n=>n.on<=t && n.off>t);
    if (group.every(n=>timely(n,Number(deadline))) &&
        voices.filter(x=>live(x,t)).length===held.length &&
        held.every(n=>live(matches.get(n),t) && target(n,t)!=null && near(pitch(matches.get(n),t),target(n,t))) &&
        !extras.some(x=>x.d>=first && x.d<=t)) row.complete++;
  }
  const joint={eligible:0,success:0};
  for (const u of notes.filter(n=>n.key===48 || n.key===55)) {
    const bass=notes.find(n=>n.key===36 && n.on<u.off && n.off>u.on);
    if (!bass) continue;
    joint.eligible++;
    const x=matches.get(bass),y=matches.get(u);
    if (!x || !y || !timely(u,30)) continue;
    const from=Math.max(bass.on,u.on,x.d,y.d), to=Math.min(bass.off,u.off);
    if (from>=to || extent(x)<to || extent(y)<to || x.ch===y.ch) continue;
    if (extras.some(e=>e.d>=Math.max(bass.on,u.on) && e.d<to &&
       (correct(u,e,tol)||correct(bass,e,tol)))) continue;
    if (!near(pitch(x,from),36) || x.points.some(([t,k])=>t>=from && t<to && !near(k,36))) continue;
    joint.success++;
  }
  return {id:ref.id,rate,frames,settings:{window,tol,range},attacks:notes.length,tp,fp,fn,
    precision:ratio(tp,tp+fp),recall:ratio(tp,tp+fn),f1:ratio(2*tp,2*tp+fp+fn),
    falsePerMinute:fp*60*rate/frames,missRate:ratio(fn,notes.length),
    medianMs:median(delays),p95Ms:percentile(delays,.95),medianOffMs:median(releaseErrors),
    curve,tags,joint,chords,expression:expression(ref,matches),
    open,issues,extras:tagged,perNote};
}
