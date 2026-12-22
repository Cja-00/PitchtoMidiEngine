// Local, session-specific Phase 2 checks. No detector, no holdout and no playback.
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {decodeWav,sha,hz} from './audio.mjs';
import {digest,rms,magnitude,db} from './inspection.mjs';
import {replay,scripted,schedules} from './replay.mjs';
import {mix} from './stems.mjs';

const root='recordings/dev';
const folder=process.argv[2]??'date-A';
assert(/^[A-Za-z0-9_-]+$/.test(folder));
const out=join('bench-out',folder);
assert(!existsSync(out),'Use a new output name');
const sheet=readFileSync(join(root,'session.txt'),'utf8');
assert(sheet.includes('date-A, 2026-12-21') && sheet.includes('= dev'));
const rate=48000, s=sec=>Math.round(sec*rate);
const names=['N01','N02','N02-G3-firm-03','N03','N04','N05','N06','N07','B01'];
const lines=sheet.split(/\r?\n/);
const sessionHash=sha(sheet);
const manifest=[], packet=[], partials=[], pairs=[], runs=[], candidates=[];
const files=new Map();
const fixed=(n,d=2)=>n===null?null:+n.toFixed(d);
function read(name,hash) {
  const wav=decodeWav(readFileSync(join(root,name+'.wav')));
  assert.equal(wav.sha256,hash,'Changed source '+name);
  assert(wav.rate===rate && wav.format===1 && wav.bits===24);
  return wav;
}
function master(name) {
  const i=lines.findIndex(l=>l.startsWith(name+'.wav | date-A / dev /'));
  assert(i>=0,name);
  const body=lines.slice(i+1);
  const hash=body.find(l=>/^SHA-256 = /.test(l)).split(' = ')[1].trim();
  const file=read(name,hash);
  files.set(name,file);
  const {frames,rails,sha256,peak}=file;
  manifest.push({name,frames,rails,sha256,peakDB:fixed(db(peak))});
  return body;
}

function verifyReplay(id,audio,cues) {
  const tap=digest(audio);
  const markers=cues.map(t=>({u:t,type:'cue'}));
  assert(cues.every(t=>t>=0 && t<audio.length),id);
  // The offline marks drive only the scripted clock. No expected note is scored.
  for (const [index,blocks] of schedules().entries()) {
    const mode=['pass','mute','toggle'][index%3];
    const r=replay(audio,rate,scripted(markers),{blocks,work:1,mode,
      switches:[100,500,550,1500]});
    assert.equal(r.tap,tap,id);
    assert.deepEqual(r.events.map(e=>e.u),cues);
    if (mode==='pass') assert.equal(digest(r.dry),tap);
    if (mode==='mute') assert(r.dry.every(x=>x===0));
    if (mode==='toggle') assert.equal(digest(r.dry.subarray(2000)),digest(audio.subarray(2000)));
    let b=0,k=0;
    const next=()=>{ const size=blocks[k++%blocks.length]; b=b<audio.length?Math.min(audio.length,b+size):b+size; };
    for (const e of r.events) {
      while (b<=e.u) next();
      assert.equal(b,e.b);
      assert.equal(e.a,b+1);
      assert.equal(e.d,b<audio.length?Math.min(audio.length,b+blocks[k%blocks.length]):b+blocks[k%blocks.length]);
    }
    runs.push({id,blocks,mode,frames:audio.length,tap,
      events:r.events.length,delivery:sha(JSON.stringify(r.events)),callbacks:r.cost.callbacks});
  }
}

function cue(file,id,key,at,comment) {
  const frame=s(at);
  const row={file,id,key,sourceFrame:frame,excerptFrame:null,comment};
  packet.push(row);
  return row;
}
function inspectStem(name,id,key,t,comment) {
  const row=cue(name,id,key,t,comment);
  const a=files.get(name).audio;
  const on=row.sourceFrame;
  const level=(x,y)=>rms(a,on+s(x),on+s(y));
  const body=level(.1,.4);
  const pre=level(-.25,-.05);
  const profile=[-.015,0,.015].map(dt=>fixed(db(level(dt,dt+.1))));
  candidates.push({id,key,source:name,on,preDB:fixed(db(pre)),contrastDB:fixed(db(body/pre)),
    sustainDB:fixed(db(level(1.15,1.3))),first100msDB:profile,
    timingSpreadDB:fixed(Math.max(...profile)-Math.min(...profile))});
}
function inspectPartial(id,source,t) {
  // Compare the same bands in bass-only, natural harmonic and upper-entry cases.
  const a=files.get(source).audio;
  for(const offset of [.1,.4,.8,1.2]) {
    const start=s(t+offset),end=start+s(.25);
    const amps=[1,2,3].map(k=>magnitude(a,start,end,rate,hz(36)*k));
    partials.push({id,offset,bass:fixed(db(amps[0])),octave:fixed(db(amps[1])),
      third:fixed(db(amps[2])),octaveDB:fixed(db(amps[1]/amps[0])),thirdDB:fixed(db(amps[2]/amps[0]))});
  }
}
function inspectPair(id,name,t) {
  const a=files.get(name).audio;
  const before=s(t-.35),after=s(t+.1);
  const levels=start=>[1,2,3,4,5,6].map(k=>magnitude(a,start,start+s(.25),rate,k*hz(36)));
  const pre=levels(before),post=levels(after);
  const delta=post.map((x,i)=>fixed(db(x/pre[i])));
  pairs.push({id,upper:name==='N03'?48:55,changeDB:delta,sharedChangeDB:delta[name==='N03'?1:2],
    bassChangeDB:delta[0],rmsChangeDB:fixed(db(rms(a,after,after+s(.25))/rms(a,before,before+s(.25))))});
}

const before=read('checks/Tuning-before',lines.find(l=>l.startsWith('SHA-256 = ')).split(' = ')[1].trim());
for (const name of names) {
  const text=master(name), {audio,rails}=files.get(name);
  assert.equal(rails,name==='N02'?281:name==='N03'?3405:0);
  if(name==='N01' || name==='N02') {
    const count=name==='N01'?15:11;
    const rows=text.filter(l=>/^\d\d \| /.test(l)).slice(0,count);
    assert.equal(rows.length,count);
    for(const l of rows) {
      const col=l.split(' | ');
      const id=name+'-'+col[0];
      if(name==='N01') {
        const t=parseFloat(col[2]);
        inspectStem(name,id,36,t,col[1]+(col[0]==='15'?' / no release':''));
        inspectPartial(id,name,t);
      } else {
        inspectStem(name,id,col[1]==='G3'?55:48,Number(col[4]),col[3]);
      }
    }
    const safe=name==='N02'?audio.subarray(0,s(65)):audio;
    assert(safe.every(x=>Math.abs(x)<.99999988));
    verifyReplay(name,safe,packet.filter(r=>r.file===name).map(r=>r.sourceFrame));
    continue;
  }
  if (name==='N02-G3-firm-03') {
    inspectStem(name,'N02-12R',55,2.99,'replacement');
    verifyReplay(name,audio,[s(2.99)]);
    continue;
  }
  const rows=text.filter(l=>l.startsWith(name+'-') && /^[BN]\d\d-[AB]?\d+\.wav \| \d+ \| /.test(l));
  assert.equal(rows.length,({N03:6,N04:6,N05:18,N06:6,N07:3,B01:3})[name],name);
  let last=0;
  for(const l of rows) {
    const c=l.split(' | ').map(x=>x.trim());
    const id=c[0].slice(0,-4),start=Number(c[1]),end=Number(c[2]);
    const child=read('excerpts/'+id,c.at(-1));
    assert(start>=last && end>start && end<=audio.length);
    last=end;
    assert.equal(child.frames,end-start);
    assert.equal(child.rails,0);
    assert.equal(digest(audio.subarray(start,end)),digest(child.audio),'PCM mismatch '+id);
    const marker=(key,t,comment)=>{
      const row=cue(name,id,key,t,comment);
      row.excerptFrame=row.sourceFrame-start;
    };
    const t=Number(c[3]);
    if(name==='N03'||name==='N04') {
      marker(36,t,id==='N03-A3'?'final bass mute unknown':'bass');
      marker(name==='N03'?48:55,Number(c[4]),'upper / verify damping order');
      inspectPair(id,name,Number(c[4]));
    } else if(name==='N05') {
      const upper=c[4]==='C3'?48:55;
      const keys=c[5]==='upper first'?[upper,36]:[36,upper];
      const gap=c[6]==='unresolved'?0:Number(c[6].replace('~',''))/1000;
      marker(keys[0],t,c[5]+' / first cue');
      marker(keys[1],t+gap,gap?'second cue estimated from spacing':'shared cue only / resolve separately');
    } else if(name==='N06') {
      marker(c[4].includes('harmonic')?48:36,t,c[4]);
      inspectPartial(id,name,t);
    } else if(name==='N07') {
      marker(36,t,'held through burst');
      c[5].split(',').forEach(v=>marker(55,Number(v),'picked repeat'));
      c[7].split(',').forEach((v,i)=>marker([57,55,53,52][i],Number(v),'closing line'));
    } else {
      marker(50,t,'held D3');
      marker(59,Number(c[4]),'bend toward C4 / retain ID');
    }
    const marks=packet.filter(r=>r.id===id);
    verifyReplay(id,child.audio,marks.map(r=>r.excerptFrame));
    manifest.push({name:id,parent:name,start,end,sha256:child.sha256});
  }
}
assert.equal(packet.length,126);

// Stress the descriptive before/after comparison. Windows overlap and are not extra takes.
const sensitivity=[];
for (const {id,upper} of pairs) {
  const marks=packet.filter(r=>r.id===id);
  const t=marks[1].sourceFrame,lag=t-marks[0].sourceFrame;
  const bassOnly=packet.filter(r=>r.file==='N01' && !r.comment.includes('tone sweep'));
  for (const anchor of [null,...bassOnly]) {
    const center=anchor ? anchor.sourceFrame+lag : t;
    const a=files.get(anchor?'N01':marks[0].file).audio;
    for(const ms of [100,250,400]) for (const shift of [-20,0,20]) {
      const left=center+s((shift-100)/1000);
      const right=center+s((shift+100)/1000);
      const width=s(ms/1000);
      const f=hz(36)*(upper===48?2:3);
      // Look only at the predefined shared line, never select a winning pitch.
      const change=db(magnitude(a,right,right+width,rate,f)/magnitude(a,left-width,left,rate,f));
      sensitivity.push({id,control:anchor?.id??null,ms,shift,change:fixed(change,4)});
    }
  }
}
const ranges=pairs.map(p=>{
  const changes=sensitivity.filter(r=>r.id===p.id && !r.control).map(r=>r.change);
  const controls=sensitivity.filter(r=>r.id===p.id && r.control && r.ms===250 && r.shift===0).map(r=>r.change);
  assert.equal(controls.length,12);
  return {id:p.id,min:fixed(Math.min(...changes)),max:fixed(Math.max(...changes)),
    bassOnlyMin:fixed(Math.min(...controls)),bassOnlyMax:fixed(Math.max(...controls))};
});

// In-memory dimensional check only. No new audio, scoring labels or evaluation split.
const grids=[],phase=[];
for(const ids of [['N01-06','N02-03','N02-02'],['N01-11','N02-09','N02-12R']]) {
  const inputs=ids.map(id=>{
    const {key,source,on}=candidates.find(r=>r.id===id);
    const a=files.get(source).audio;
    const excerpt=a.slice(on,on+s(1.3));
    assert.equal(excerpt.length,s(1.3));
    assert(excerpt.every(x=>Math.abs(x)<.99999));
    return {key,rate,session:'date-A',split:'dev',performance:source,sha256:digest(excerpt),on:0,audio:excerpt};
  });
  const seen=new Set();
  for (const {audio,ref} of mix(inputs)) {
    const [bass,upper]=ref.notes;
    const intended=inputs.find(x=>x.key===upper.key).audio;
    const delta=db(upper.gain*rms(intended,0,4800)/(bass.gain*rms(inputs[0].audio,0,4800)));
    assert(Math.abs(delta-ref.db)<1e-9 && upper.on-bass.on===48*ref.dt);
    assert.equal(upper.off<bass.off,ref.first==='upper');
    assert(audio.every(x=>Math.abs(x)<=.900001));
    assert(!seen.has(ref.id));
    seen.add(ref.id);
    // At +500 ms both windows are inside the bass sustain. The dry bass uses
    // the exact same samples and attenuation as the mixture.
    let versusBassDB=null;
    if(ref.dt===500){
      const lo=upper.on+s(.05),hi=lo+s(.25),f=hz(36)*(upper.key===48?2:3);
      const base=bass.gain*magnitude(inputs[0].audio,lo-bass.on,hi-bass.on,rate,f);
      versusBassDB=fixed(db(magnitude(audio,lo,hi,rate,f)/base));
    }
    grids.push({ids,case:ref.id,peakDB:fixed(db(audio.reduce((p,x)=>Math.max(p,Math.abs(x)),0))),
      levelsDB:fixed(delta),versusBassDB,hash:digest(audio)});
  }
  assert.equal(seen.size,80);

  // Change the upper entry by a fraction of its nominal period while keeping
  // isolated RMS, the bass, the envelopes and each upper's analysis age fixed.
  for (const key of [48,55]) for(const level of [0,-6,-12,-18]) {
    const bass=inputs[0].audio,upper=inputs.find(i=>i.key===key).audio;
    const gain=rms(bass,0,4800)*10**(level/20)/rms(upper,0,4800);
    const f=hz(36)*(key===48?2:3);
    const changes=[];
    for (let j=0;j<16;j++) {
      const lag=s(.5)+Math.round(rate*j/(16*hz(key)));
      const lo=s(.05),hi=s(.30);
      const mixed=Float64Array.from(upper.subarray(lo,hi),(x,i)=>bass[lag+lo+i]+gain*x);
      const ratio=magnitude(mixed,0,mixed.length,rate,f)/magnitude(bass,lag+lo,lag+hi,rate,f);
      changes.push({lag,changeDB:fixed(db(ratio),4)});
    }
    const levels=changes.map(r=>r.changeDB);
    phase.push({ids,key,level,changes,min:Math.min(...levels),max:Math.max(...levels),
      decreases:levels.filter(v=>v<0).length});
  }
}
// Development-only diagnostics. Compare early mixed RMS with the *same*
// bass samples, for each combination, at the existing benchmark checkpoints.
const early=[], delayed=[];
for(const p of phase){
  const bass=candidates.find(row=>row.id===p.ids[0]);
  const upper=candidates.find(row=>row.id===p.ids[p.key===48?1:2]);
  const samplesFor=row=>files.get(row.source).audio.subarray(row.on,row.on+s(1.3));
  const a=samplesFor(bass), b=samplesFor(upper);
  const gain=rms(a,0,4800)/rms(b,0,4800)*10**(p.level/20);
  for(const {lag} of p.changes) {
    // A rough cue can include pre-attack silence. Slide the measurement
    // while leaving both waveforms and their 100 ms calibration unchanged.
    for (const offset of [0,15,30]) {
      const start=48*offset,end=start+48*30;
      let baseline=0,mixed=0;
      for (let j=start;j<end;j++) {
        baseline+=a[j+lag]**2;
        mixed+=(a[j+lag]+gain*b[j])**2;
      }
      const changeDB=fixed(10*Math.log10(mixed/baseline),6);
      assert(Number.isFinite(changeDB));
      delayed.push({bass:bass.id,upper:upper.id,key:p.key,level:p.level,lag,offset,changeDB});
    }
    let plain=0,combined=0,increment=0,j=0;
    for(const ms of [10,20,30,50,80,100]) {
      for(;j<48*ms;j++){
        plain+=a[j+lag]**2;
        combined+=(a[j+lag]+gain*b[j])**2;
        increment+=(gain*b[j])**2;
      }
      const change=10*Math.log10(combined/plain);
      assert(Number.isFinite(change));
      early.push({bass:bass.id,upper:upper.id,key:p.key,level:p.level,lag,ms,
        relativeDB:fixed(10*Math.log10(increment/plain),4),changeDB:fixed(change,6)});
    }
  }
}
assert.equal(early.length,1536);
assert.deepEqual(delayed.filter(r=>!r.offset).map(r=>r.changeDB),early.filter(r=>r.ms===30).map(r=>r.changeDB));
const summary={sessionHash,before:before.sha256,files:manifest.length,reviewCues:packet.length,
  replays:runs.length,checks:runs.reduce((n,r)=>n+r.events,0),callbacks:runs.reduce((n,r)=>n+r.callbacks,0)};
mkdirSync(out,{recursive:true});
const save=(name,x)=>writeFileSync(join(out,name),x,{flag:'wx'});
save('inspection.json',JSON.stringify({summary,manifest,partials,pairs,candidates,runs,ranges,sensitivity,grids,phase,early,delayed},null,2));
save('review.csv','source,trial,intendedMidi,cueSampleInSource,cueSampleInExcerpt,context,onLo,onBest,onHi,offLo,offBest,offHi,reviewer,notes\n'+
  packet.map(r=>[r.file,r.id,r.key,r.sourceFrame,r.excerptFrame,r.comment,'','','','','','','',''].join(',')).join('\n')+'\n');
console.log(summary);
console.table(phase.map(({ids,key,level,min,max,decreases})=>({bass:ids[0],key,level,min,max,decreases})));
console.log('M01 dry runs',grids.length,'maximum peak dBFS',Math.max(...grids.map(g=>g.peakDB)));
console.log('Changes vs matched bass at +500 ms, dB (C3 then G3, 0/-6/-12/-18 each, two groups)',
  grids.filter(g=>g.versusBassDB!=null && g.case.endsWith('_bass')).map(g=>g.versusBassDB));
