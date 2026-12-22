// Causal Phase 4 alternatives. Only the mixed stream is visible.
import {stream as previous,variants as controls,rearm} from './articulation.mjs';
import {separateSeries} from './shared.mjs';
import {hz} from './audio.mjs';

const control=controls.unique;
const coupled={...control,difference:'coupled'};
const carriers={...coupled,guide:'carriers'};
const decay={...carriers,evolve:true};
const owned={...carriers,pattern:'owned'};
const staggered={...owned,staggered:true};
const flowing={...staggered,pattern:'flowing'};
const smooth={...owned,evolve:'smooth'};
const collapse={...owned,evolve:'collapse'};
const evidence={...staggered,pattern:'evidence'};
const combined={...evidence,difference:'conservative',evolve:'collapse'};
export const variants={
  control,
  amplitude:{...control,difference:'amplitude'},
  phase:{...control,difference:'phase'},
  coupled,
  level:{...coupled,guide:'level'},
  angle:{...coupled,guide:'angle'},
  carriers,
  relativeDecay:decay,owned,
  evolving:{...decay,pattern:'owned'},
  staggered,flowing,
  collapse,evidence,combinedMotion:combined,
  phaseReset:{...combined,pattern:'reset'},
  conservative:{...control,difference:'conservative'},
  smooth,
  follow:{...flowing,evolve:'smooth'},
  scatter:{...control,pattern:'scatter'},
  renew:{...control,pattern:'renew'},
  bundle:{...carriers,pattern:'renew'}
};
const clip=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
// Four-point interpolation at a fractional lag. The newest read in the
// difference fit is the last available mixed sample.
function at(x,t){
  const i=Math.floor(t),f=t-i;
  return x[i]+f*((x[i+1]-x[i-1])*.5+f*(x[i-1]-2.5*x[i]+2*x[i+1]-.5*x[i+2]+
    f*(1.5*(x[i]-x[i+1])+.5*(x[i+2]-x[i-1]))));
}

// On a common grid, subtracting one UPPER period nearly removes the
// hypothesized upper. Fit LOWER lag and decay on that difference. Only
// then ask whether lower cancellation exposes a repeating upper.
export function inspect({pitch,rate,memory:x,end,age},k,mode){
  const p=rate/hz(pitch),h=p/k;
  const period=mode==='smooth'?p*Math.max(1,Math.round(.018*rate/p)):p;
  const n=Math.floor(Math.min(p*1.4,age-period-h-.0015*rate));
  if(n<Math.max(15,.20*h) || h<14) return null;
  let lag=period,gain=1;
  for(let step=0;step<3;step++){
    let aa=0,ab=0,bb=0,ay=0,by=0;
    for(let j=end-n;j<end;j++){
      const t=j-lag;
      const y=x[j]-at(x,j-h);
      const a=at(x,t)-at(x,t-h);
      const b=.5*(at(x,t-1)-at(x,t+1)-at(x,t-h-1)+at(x,t-h+1));
      aa+=a*a;ab+=a*b;bb+=b*b;ay+=a*y;by+=b*y;
    }
    const d=aa*bb-ab*ab;
    if(d<1e-15) return null;
    gain=clip((bb*ay-ab*by)/d,.82,1.08);
    lag=clip(lag+clip((aa*by-ab*ay)/(gain*d),-1.5,1.5),period*.985,period*1.015);
  }
  // Baselines use the same search window. Decay alone omits the phase
  // correction, phase alone leaves the old amplitude unchanged.
  if(mode==='amplitude') lag=p;
  if(mode==='phase') gain=1;
  let total=0,error=0,raw=0,base=0;
  for(let j=end-n;j<end;j++){
    const z=at(x,j-h),a=x[j]-gain*at(x,j-lag),b=z-gain*at(x,j-lag-h);
    error+=(a-b)**2;
    total+=a*a+b*b;
    raw+=x[j]**2+z*z;
    base+=(x[j]-z)**2;
  }
  if(total<1e-12 || raw<1e-12) return null;
  return {k,n,lag,gain,change:Math.sqrt(total/raw),unique:Math.sqrt(base/raw),
    loss:error/total};
}

function proposal(frame,mode,observe){
  const choices=[2,3].map(k=>inspect(frame,k,mode)).filter(Boolean);
  const candidates=choices.filter(v=>v.unique>.25 && v.change>.006 && v.loss<.12 &&
      (mode!=='conservative' || v.gain<=1.005))
    .sort((a,b)=>a.loss-b.loss);
  const k=candidates[0]?.k;
  if(observe) observe({u:frame.u,choices,k});
  return k;
}

const median=x=>x.sort((a,b)=>a-b)[x.length>>1];
// Only track overtones that stood clear of the neighbouring bass bins at
// birth. Use a common window centre even when the analysis pitch changes.
// With no clear upper harmonics, retain evidence of relative change seen
// across multiple periods. Losing the difference while the bass persists
// supports a mute. Losing the bass itself is a different case.
function changing(v,x,end,r,u,voices,rms,observe,mode){
  const {k}=v.relation;
  const parent=voices.find(a=>a.born===v.born && a.pitch<v.pitch-5);
  const state=v.evolution??={seen:0,peak:0,last:-Infinity};
  if(parent && u-state.last>=.005*r*4){
    const filtered=mode==='smooth'||mode==='collapse';
    if(filtered){
      // Upper partial interpolation error otherwise masks a small
      // change in the first few harmonics. Filter only this comparison.
      const buf=state.filtered??=new Float64Array(1024);
      for(let i=0;i<buf.length;i++){
        const j=end-buf.length+i;
        buf[i]=(x[j]+8*x[j-1]+28*x[j-2]+56*x[j-3]+70*x[j-4]+56*x[j-5]+28*x[j-6]+8*x[j-7]+x[j-8])/256;
      }
      x=buf;
      end=buf.length;
    }
    const info=inspect({pitch:parent.pitch,rate:r,memory:x,end,age:(u-v.born)/4},k,filtered?'smooth':'coupled');
    state.last=u;
    if(info){
      if(info.loss<(filtered?.06:.18) && info.change>.0025 && info.unique>.35){
        state.seen++;
        state.peak=Math.max(info.change,state.peak*.985);
      }
      state.present=info.loss<.32 && info.change>(filtered?.00055:.0008) && info.unique>.35;
      state.single=info.unique<.18;
      state.gone=info.unique>.45 && info.change<Math.min(mode==='collapse'?.003:filtered?.00055:.004,.15*state.peak);
      if(mode==='collapse') state.gone=state.gone && info.loss>.32;
      if(observe) observe({u,difference:{id:v.id,seen:state.seen,present:state.present,
        gone:state.gone,peak:state.peak,...info}});
    }
  }
  if(state.seen<3) return null;
  if(!parent || state.single){
    v.supported=false;
    if(!parent && voices.length>1) return null;
    // The surviving mixture must still repeat at the upper pitch.
    const lag=r/hz(v.pitch);
    let error=0,total=0;
    for(let j=end-Math.round(.009*r);j<end;j++){
      const a=x[j],b=at(x,j-lag);
      error+=(a-b)**2;total+=a*a+b*b;
    }
    if(error>=.12*total) return null;
    const gain=mode==='collapse'?Math.max(v.gain*.3,.00075/v.level,rms/v.level):rms/v.level;
    return {gain,delta:null};
  }
  if(state.gone) state.muted=true;
  v.supported=state.present && !state.muted;
  // The two-period comparison already covers most of the release budget.
  if(state.muted) return {gain:0,delta:0,release:mode==='collapse'};
  return v.supported?{gain:Math.max(.25,v.gain),delta:null}:null;
}
// Read-only after preparation. Tables cover exactly the supported window
// sizes for this decimated rate, including the 9 ms entry comparison.
const tables=new Map();
function prepareWindows(rate){
  if(!tables.has(rate)){
    const table=[];
    for(let n=Math.round(.009*rate);n<=Math.round(.032*rate);n++)
      table[n]=Float64Array.from({length:n},(_,i)=>1-Math.cos(2*Math.PI*i/(n-1)));
    tables.set(rate,table);
  }
  return tables.get(rate);
}
function guide(mode,observe,evolve,table){
  const scratchPhase=[],scratchGain=[];
  return (v,x,end,step,r,u,voices,rms)=>{
    const {bands,k}=v.relation;
    if(bands.length<3) return evolve?changing(v,x,end,r,u,voices,rms,observe,evolve):null;
    if(!v.bank){
      const n=Math.round(r*clip(2*k/hz(v.pitch),.012,.032));
      const window=table?table[n]:Float64Array.from({length:n},(_,i)=>.5-.5*Math.cos(i*2*Math.PI/(n-1)));
      v.bank={window,tones:bands.slice(0,5).map(h=>({h,ref:0}))};
    }
    const {window:w,tones}=v.bank;
    const changes=table&&!observe?scratchPhase:[],levels=table&&!observe?scratchGain:[];
    changes.length=levels.length=0;
    const fundamental=2*Math.PI*hz(v.pitch);
    for(const bin of tones){
      const omega=fundamental*bin.h/r;
      if(omega>=Math.PI*.9) continue;
      const c=Math.cos(omega),s=Math.sin(omega);
      let re=0,im=0,a=1,b=0;
      for(let i=0;i<w.length;i++){
        const z=(table ? .5*w[i] : w[i])*x[end-1-i];
        re+=z*a;im+=z*b;
        const next=a*c-b*s;
        b=a*s+b*c;
        a=next;
      }
      const phase=Math.atan2(im,re)-omega*(w.length-1)/2;
      const amp=Math.hypot(re,im);
      if(u-v.born<.04*4*r) bin.ref=Math.max(amp,bin.ref);
      const ratio=amp/Math.max(bin.ref,1e-8);
      levels.push(ratio);
      if(bin.prev!=null && ratio>.06){
        const d=phase-bin.prev-omega*step;
        const shift=Math.atan2(Math.sin(d),Math.cos(d))/(omega*step);
        changes.push(12*Math.log2(clip(1+shift,.9,1.1)));
      }
      bin.prev=phase;
    }
    if(levels.length<2) return null;
    const gain=median(levels),delta=changes.length>=2?clip(.38*median(changes),-.09,.09):0;
    v.supported=mode!=='angle' && gain>.12;
    if(v.relation.staggered){
      const ring=v.bank.history??=new Float64Array(16).fill(v.pitch);
      const index=v.bank.pos??0;
      v.glide=v.pitch-ring[(index+8)%16];
      v.before=ring[(index+8)%16]-ring[index];
      ring[index]=v.pitch;
      v.bank.pos=(index+1)%ring.length;
    }
    if(observe) observe({u,carrier:{id:v.id,bands,gain,delta,levels,changes}});
    return {gain:mode==='angle'?null:gain,delta:mode==='level'?null:delta};
  };
}
// A single time shift gives a linear phase ramp across harmonics. The
// phase changes between adjacent bins should then point the same way.
// Compare two Hann windows without requiring the new note to be louder.
function fresh(data,mode,observe,table){
  const {v,voices,memory:x,end,r,q,u,rotation,magnitude}=data;
  if(!voices.some(a=>a.pitch<v.pitch-2)) return false;
  const selected=mode==='evidence'||mode==='reset';
  if(mode==='flowing' && Math.abs(v.glide??0)>.09) return false;
  if(selected && Math.abs(v.before??0)>.075 && Math.abs(v.glide??0)>.045) return false;
  if(mode!=='scatter' && Math.abs(rotation)<.86 && rearm(data,'period')) return true;
  if(selected && !v.relation?.staggered) return false;
  if((mode==='owned'||mode==='flowing') && v.relation && !v.relation.staggered) return false;
  const p=r/hz(q.pitch);
  const n=Math.round(clip(2.2*p,r*.010,r*.019)),lag=Math.round(.030*r);
  let prior=null,a=0,b=0,count=0,power=0,old=0;
  let coherent=0,lines=0;
  for(let h=5;h<=Math.min(14,Math.floor(p*.38));h++){
    if(selected && !v.relation.bands.includes(h)){prior=null;continue;}
    const omega=2*Math.PI*h/p;
    const c=Math.cos(omega),s=Math.sin(omega);
    let re=0,im=0,pre=0,pim=0,cr=1,si=0;
    for(let i=0;i<n;i++){
      const j=end-i-1,w=table?table[n][i]:1-Math.cos(2*Math.PI*i/(n-1));
      re+=x[j]*cr*w;im+=x[j]*si*w;
      pre+=x[j-lag]*cr*w;pim+=x[j-lag]*si*w;
      const next=cr*c-si*s;
      si=cr*s+si*c;
      cr=next;
    }
    const now=2*h*Math.hypot(re,im)/n,before=2*h*Math.hypot(pre,pim)/n;
    if(Math.min(now,before)<Math.max(.003,.15*magnitude)){prior=null;continue;}
    const phase=Math.atan2(im,re)-Math.atan2(pim,pre);
    // A second pluck with the same timbre can shift every partial by
    // the same amount of time. Compare to uninterrupted propagation too.
    if(now>.24*before){
      coherent+=Math.cos(phase-omega*lag);
      lines++;
    }
    if(prior!=null){
      a+=Math.cos(phase-prior);b+=Math.sin(phase-prior);
      power+=now*now;old+=before*before;
      count++;
    }
    prior=phase;
  }
  const alignment=Math.hypot(a,b)/Math.max(1,count);
  if(observe) observe({u,pattern:{id:v.id,alignment,count,power,old,coherent,lines}});
  if(mode==='reset' && lines>=3 && coherent<.25*lines) return true;
  return count>=4 && alignment<.62 && power>.06*old;
}
// At a staggered entry there is a second observation of the lower voice
// before the attack. Keep upper bins that clearly rose above that floor.
function attach({q,voices,replaced,r,memory:x,end,u},table){
  if(voices.length!==1 || q.pitch<voices[0].pitch+5 || u-voices[0].born<.24*r) return;
  if(replaced?.relation?.staggered) return replaced.relation;
  const p=q.period,n=Math.round(clip(2*p,.009*r,.016*r)),delay=Math.round(.032*r);
  const bands=[];
  for(let h=4;h<=Math.min(15,.37*p);h++){
    let a=0,b=0,c=0,d=0;
    for(let j=0;j<n;j++){
      const w=table?table[n][j]:1-Math.cos(2*Math.PI*j/(n-1)),angle=2*Math.PI*h*j/p;
      const re=w*Math.cos(angle),im=w*Math.sin(angle),i=end-1-j;
      a+=re*x[i];b+=im*x[i];c+=re*x[i-delay];d+=im*x[i-delay];
    }
    if(Math.hypot(a,b)>Math.max(.002*n/h,3*Math.hypot(c,d))) bands.push(h);
  }
  if(bands.length>=3) return {k:hz(q.pitch)/hz(voices[0].pitch),bands,staggered:true};
}
export function stream(rate,config,observe){
  const table=config.tables?prepareWindows(rate/4):null;
  if(config.staggered) config={...config,attach:data=>attach(data,table)};
  if(config.pattern) config={...config,retest:null,rearm:data=>fresh(data,config.pattern,observe,table)};
  if(config.guide) config={...config,track:guide(config.guide,observe,config.evolve,table)};
  if(config.difference){
    const {series,difference}=config;
    config={...config,series:null,separate:frame=>separateSeries(frame,series,
      observe?e=>observe({series:e,u:frame.u}):null,proposal(frame,difference,observe))};
  }
  return previous(rate,config,observe);
}
