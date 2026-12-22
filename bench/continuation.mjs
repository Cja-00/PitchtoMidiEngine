// Phase 4 research stream. One mono input and a fresh instance per epoch.
// No note list, reference clock, inactive channel audio or future context.
import {hz,samples} from './audio.mjs';
const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
const midi=f=>69+12*Math.log2(f/440);
const word=(pitch,key)=>clamp(Math.round(8192+(pitch-key)*8192/48),0,16383);
const L=128;
const interp=(x,t)=>{
  const a=Math.floor(t);
  return x[a]+(t-a)*(x[a+1]-x[a]);
};
const energy=(x,a,b)=>{
  let e=0;
  for(let j=a;j<b;j++) e+=x[j]*x[j];
  return Math.sqrt(e/(b-a));
};
const kernels=new Map();
function kernel(){
  const h=new Float64Array(41);
  let sum=0;
  for(let i=0;i<h.length;i++){
    const x=i-20;
    h[i]=(x?Math.sin(.18*Math.PI*x)/(Math.PI*x):.18)*(.5-.5*Math.cos(Math.PI*i/20));
    sum+=h[i];
  }
  return h.map(x=>x/sum);
}

// Measure cycle-to-cycle error after mild pre-emphasis. Normalize jointly so
// silence on either side of an attack cannot be mistaken for repetition.
function search(rate,width,lagMax,options){
  const min=Math.max(3,Math.floor(rate/hz(99)));
  const d=new Float64Array(lagMax+2),y=new Float64Array(lagMax+width+2+(options.smooth?4:0));
  return (x,end)=>{
    const tilt=options.tilt??.92;
    for(let i=0;i<y.length;i++) y[i]=x[end-1-i]-tilt*x[end-2-i];
    // Optional binomial smoothing only in the lag comparison. The newest
    // comparison includes the newest sample, with a two-sample group delay.
    if(options.smooth) for(let i=0;i<y.length-4;i++)
      y[i]=(y[i]+4*y[i+1]+6*y[i+2]+4*y[i+3]+y[i+4])/16;
    let ref=0;
    for(let i=0;i<width;i++) ref+=y[i]*y[i];
    if(ref<1e-10) return null;
    let best=1,k=min-1;
    if(options.batch){
      // Evaluate four adjacent lag hypotheses with shared loads. Each
      // dot product and energy still accumulates in original sample order.
      for(;k+3<=lagMax+1;k+=4){
        let a=y[k],b=y[k+1],c=y[k+2];
        let aa=ref,bb=ref,cc=ref,dd=ref,ax=0,bx=0,cx=0,dx=0;
        for(let i=0;i<width;i++){
          const value=y[i],z=y[k+i+3];
          ax+=value*a;bx+=value*b;cx+=value*c;dx+=value*z;
          aa+=a*a;bb+=b*b;cc+=c*c;dd+=z*z;
          a=b;b=c;c=z;
        }
        d[k]=1-2*ax/aa;d[k+1]=1-2*bx/bb;d[k+2]=1-2*cx/cc;d[k+3]=1-2*dx/dd;
        for(let j=k;j<=k+3;j++) if(j>=min && j<=lagMax) best=Math.min(best,d[j]);
      }
    }
    for(;k<=lagMax+1;k++){
      let dot=0,e=ref;
      for(let i=0;i<width;i++){
        const z=y[k+i];
        dot+=y[i]*z;
        e+=z*z;
      }
      d[k]=1-2*dot/e;
      if(k>=min && k<=lagMax) best=Math.min(best,d[k]);
    }
    // Prefer the earliest comparable local minimum to an integer multiple.
    for(let k=min;k<=lagMax;k++){
      if(d[k]>=d[k-1] || d[k]>d[k+1]) continue;
      const shift=clamp(.5*(d[k-1]-d[k+1])/(d[k-1]+d[k+1]-2*d[k]||1),-.5,.5);
      // A nearby integer multiple can line up much better than a short
      // fractional period. Fit a time shift on the earlier waveform itself.
      if(options.fractional && k<=rate/180 && d[k]<.32){
        const dir=shift<0?-1:1;
        let grad=0,norm=0,base=0,cross=0;
        for(let i=0;i<width;i++){
          const a=y[i+k],b=y[i+k+dir]-a;
          grad+=(y[i]-a)*b;
          norm+=b*b;
          base+=a*a;
          cross+=a*b;
        }
        const t=clamp(grad/(norm||1),0,.5);
        const loss=(d[k]*(ref+base)-2*t*grad+t*t*norm)/
          (ref+base+2*t*cross+t*t*norm);
        if(loss<=best+.045){
          const period=k+t*dir;
          return {period,error:Math.max(0,loss),pitch:midi(rate/period)};
        }
      }
      if(d[k]>best+.045) continue;
      const period=k+shift;
      return {period,error:Math.max(0,d[k]-.25*shift*(d[k-1]-d[k+1])),pitch:midi(rate/period)};
    }
    return null;
  };
}

// Resample one completed period into a small phase table, mean removed.
// A cycle ends just before 'end', including the last observed sample.
function cycle(x,end,period){
  const shape=new Float64Array(L);
  let mean=0;
  for(let i=0;i<L;i++){
    const at=end-1-period*(1-i/L);
    mean+=(shape[i]=interp(x,at));
  }
  for(let i=0;i<L;i++) shape[i]-=mean/L;
  return shape;
}
function partials(shape){
  if(!kernels.size) for(let h=1;h<=12;h++){
    const c=new Float64Array(L),s=c.slice();
    for(let j=0;j<L;j++){
      c[j]=Math.cos(2*Math.PI*h*j/L);
      s[j]=Math.sin(2*Math.PI*h*j/L);
    }
    kernels.set(h,[c,s]);
  }
  const amps=[];
  for(const [c,s] of kernels.values()){
    let re=0,im=0;
    for(let j=0;j<L;j++){
      re+=shape[j]*c[j];
      im+=shape[j]*s[j];
    }
    amps.push(2*Math.hypot(re,im)/L);
  }
  return amps;
}
function sample(shape,t){
  const i=Math.floor(t);
  return shape[i&(L-1)]+(t-i)*(shape[(i+1)&(L-1)]-shape[i&(L-1)]);
}

// A proposed *lower* voice needs support outside the partials of a higher
// voice already sounding. This test does not suppress a new upper octave.
function redundant(pitch,amps,voices){
  for(const v of voices){
    const ratio=2**((v.pitch-pitch)/12),multiple=Math.round(ratio);
    if(multiple<2 || multiple>12 || Math.abs(ratio/multiple-1)>.025) continue;
    let unique=0,total=0;
    for(let i=0;i<amps.length;i++){
      const power=amps[i]**2;
      total+=power;
      if((i+1)%multiple!==0) unique+=power;
    }
    if(unique<.12*total) return true;
  }
  return false;
}

// Fit a gain and small fractional shift to the actual multi-cycle delay,
// using a span strictly before the most recent 24 ms. No event times enter.
function align(x,end,w,initial){
  let lag=initial,gain=1;
  for(let k=0;k<2;k++){
    let aa=0,ab=0,bb=0,ax=0,bx=0;
    for(let j=end-2*w;j<end;j++){
      const i=j-lag,a=interp(x,i),b=.5*(interp(x,i-1)-interp(x,i+1));
      aa+=a*a;ab+=a*b;bb+=b*b;ax+=a*x[j];bx+=b*x[j];
    }
    const det=aa*bb-ab*ab;
    if(det<1e-15) return {lag:initial,gain:1};
    gain=clamp((ax*bb-bx*ab)/det,.75,1.15);
    lag+=clamp((bx*aa-ax*ab)/(gain*det),-.9,.9);
  }
  return {lag,gain};
}

// Held-note fit. Propagate each stored waveform independently, subtract
// the other voices, then correct amplitude and phase by local projection.
function follow(voice,mix,others,end,width,elapsed,rate){
  const pitchStep=L*hz(voice.pitch)/rate;
  voice.phase=(voice.phase+elapsed*pitchStep)%L;
  const span=Math.min(width,Math.max(Math.round(rate*.008),Math.ceil(L/pitchStep)));
  let norm=0,cross=0,grad=0,curvature=0;
  for(let i=0;i<width;i++){
    const p=voice.phase-i*pitchStep;
    const a=sample(voice.shape,p);
    voice.wave[i]=a*voice.gain;
    if(i>=span) continue;
    const delta=.5*(sample(voice.shape,p+1)-sample(voice.shape,p-1));
    const z=mix[end-1-i]-others[i];
    cross+=z*a; norm+=a*a;
    grad+=z*delta; curvature+=delta*delta;
  }
  const estimated=cross/Math.max(norm,1e-14);
  const shift=clamp(grad/Math.max(1e-12,curvature*voice.gain),-2,2);
  return {estimated,shift,pitchStep};
}

export const configurations={
  raw:{model:'raw'},
  delay:{model:'delay'},
  decay:{model:'decay'},
  template:{model:'template'},
  cycle:{model:'decay',coverage:true},
  history:{model:'decay',history:true},
  echo:{model:'decay',echo:true},
  guarded:{model:'decay',coverage:true,echo:true,history:true},
  guardedRaw:{model:'raw',coverage:true,echo:true,history:true},
  guardedDelay:{model:'delay',coverage:true,echo:true,history:true},
  guardedTable:{model:'template',coverage:true,echo:true,history:true},
  guardedNoEcho:{model:'decay',coverage:true,history:true}
};
export function continuation(rate,options={},observe){
  if(![44100,48000].includes(rate)) throw new Error('Unsupported rate');
  const {model='decay',tolerance=.14,level=.002,confirm=2,grace=16,partialsMin=2}=options;
  if(!['raw','delay','decay','template'].includes(model)) throw new Error('Unknown predictor');
  const r=rate/4,s=ms=>samples(r,ms),w=s(8),maxLag=Math.ceil(r/hz(32.4)),width=w+maxLag+8;
  const searchPitch=search(r,w,maxLag,options);
  const rescue=options.rescue?search(r,w,maxLag,{...options,smooth:true,tilt:0}):null;
  const memory=new Float64Array(4096),taps=kernel(),filter=new Float64Array(64);
  const residual=new Float64Array(width+1),predicted=new Float64Array(width);
  const forecast=options.forecast?.(r,width);
  const voices=[],mixdown=new Float64Array(width),other=new Float64Array(width);
  const released=new Float64Array(128).fill(-Infinity);
  const recent=options.repick?new Array(128):null;
  let cursor=0,at=0,hop=1,prev=0,serial=0,tentative=null;
  let rise=null;
  function birth(u,o,pitch,shape,magnitude,out,why,relation){
    let ch=2;
    while(voices.some(v=>v.ch===ch)) ch++;
    const key=Math.round(pitch),value=word(pitch,key),id=++serial;
    const velocity=clamp(Math.round(127*Math.sqrt(magnitude/.22)),1,127);
    voices.push({ch,key,value,id,pitch,shape,wave:new Float64Array(width),born:u,dual:why==='independent series',
      gain:1,level:magnitude,phase:0,lost:null,relation});
    out.push({u,type:'bend',ch,value},{u,o,type:'on',ch,id,key,velocity,why});
  }
  function off(v,u,out,why){
    released[v.key]=u;
    if(recent) recent[v.key]={...v,retired:u};
    out.push({u,type:'off',ch:v.ch,id:v.id,key:v.key,why},{u,type:'bend',ch:v.ch,value:8192});
    voices.splice(voices.indexOf(v),1);
  }
  function advance(u,out){
    const end=2048+cursor,elapsed=Math.floor((u+1)/4)-prev;
    prev+=elapsed;
    const rms=energy(memory,end-w,end);
    const floor=options.line?.(memory,end,rms);
    if(floor?.only){
      for(const v of [...voices]) off(v,u,out,'stationary line');
      rise=null;
      tentative=null;
      if(observe) observe({u,rms,reason:'stationary line',floor,active:[]});
      return;
    }
    if(rms<level) rise=null;
    else rise??=u;
    // The history that sets this prediction stops at least 24 ms before u.
    const prior=end-s(24);
    const oldRms=energy(memory,prior-w,prior);
    const old=oldRms>level*.5?searchPitch(memory,prior):null;
    let lag=0,gain=0;
    const background=options.history?energy(memory,end-s(44),end-s(36)):oldRms;
    if(old && old.error<.24 && (!options.history || voices.length)){
      lag=old.period*Math.ceil(s(24)/old.period);
      gain=1;
      if(model==='decay'){
        let dot=0,norm=0;
        for(let j=prior-2*w;j<prior;j++){
          const b=interp(memory,j-old.period);
          dot+=memory[j]*b;
          norm+=b*b;
        }
        gain=clamp(dot/Math.max(norm,1e-12),.8,1)**Math.round(lag/old.period);
      }
      if(options.align) ({gain,lag}=align(memory,prior,w,lag));
    }
    // In delayed subtraction only the local voice fit and the 8 ms
    // loss check read these waves. The template predictor needs them all.
    let span=width;
    if(options.compactFit && model!=='template'){
      span=w;
      for(const v of voices) span=Math.max(span,Math.min(width,Math.ceil(r/hz(v.pitch))));
    }
    mixdown.fill(0,0,span);
    for(const v of voices){
      const step=L*hz(v.pitch)/r;
      for(let i=0;i<span;i++){
        v.wave[i]=v.gain*sample(v.shape,v.phase+(elapsed-i)*step);
        mixdown[i]+=v.wave[i];
      }
    }
    const pair=forecast?.pair?.(memory,end,prev,voices,u);
    if(pair?.restart && voices.length===1){
      birth(u,u,pair.pitch,cycle(memory,end,r/hz(pair.pitch)),pair.level,out,'upper return');
      voices.at(-1).predictedEntry=true;
      if(options.pair.confidence){
        voices.at(-1).protectUntil=u+.026*rate;
        voices.at(-1).struck=u;
      }
      tentative=null;
    }
    if(pair?.bassStrike){
      const bass=voices[0],{id,ch,key,value}=bass,why='lower attack';
      const velocity=clamp(Math.round(127*Math.sqrt(pair.bassLevel/.22)),1,127);
      bass.id=++serial;bass.struck=u;bass.born=u;
      bass.lost=null;tentative=null;
      if(options.pair.track){
        bass.shape=cycle(memory,end,r/hz(bass.pitch));
        bass.phase=0;bass.level=pair.bassLevel;bass.gain=1;
        bass.protectUntil=u+.04*rate;
      }
      out.push({u,type:'off',ch,id,key,why},{u,type:'bend',ch,value:8192},
        {u,type:'bend',ch,value},{u,o:u,type:'on',ch,id:bass.id,key,velocity,why});
    }
    for(const v of [...voices]){
      const paired=pair?.id===v.id;
      if(paired && pair.mute){
        off(v,u,out,'upper damped');
        if(pair.refresh && voices.length===1){
          // The upper has left. Replace the lower waveform that was
          // measured during a two-note attack with its latest cycle.
          const bass=voices[0];
          bass.shape=cycle(memory,end,r/hz(bass.pitch));
          bass.phase=0;bass.level=rms;bass.gain=1;bass.lost=null;
        }
        continue;
      }
      if(!(paired && pair.keep) && forecast?.returned && voices.length===2 && v===voices[1] && hop%2===0 &&
          forecast.returned(memory,end,prev,v,voices[0],u)){
        off(v,u,out,'bass alone');
        continue;
      }
      for(let i=0;i<span;i++) other[i]=mixdown[i]-v.wave[i];
      let {estimated,shift,pitchStep}=follow(v,memory,other,end,span,elapsed,r);
      // For very short cycles a one-sample shift is already a large
      // fraction of a period. Reuse the independent phase tracker there.
      const shortCycle=options.shortLock && r/hz(v.key)<options.shortLock;
      const track=v.relation && options.track ? options.track(v,memory,end,elapsed,r,u,voices,rms) : null;
      if(track?.release){off(v,u,out,'independent motion ended');continue;}
      const lock=track??((v.dual || shortCycle) && options.lock ? options.lock(v,memory,end,elapsed,r) : null);
      if(lock?.gain!=null) estimated=lock.gain;
      const protectedVoice=paired && pair.keep || v===voices[0] && pair?.bassPresent || v.protectUntil>u;
      if(!protectedVoice && (estimated<.19*v.gain || estimated*v.level<level*.35 || rms<level*.25)){
        v.lost??=u;
        if(u-v.lost>=samples(rate,grace)) off(v,u,out,'lost');
      }else{
        v.lost=null;
        v.gain=clamp(.75*v.gain+.25*(paired && pair.keep?pair.gain:estimated),.01,3);
        v.phase=(v.phase+.55*shift)%L;
        const pitchDelta=clamp(17.31234*.045*shift/(elapsed*pitchStep),-.065,.065);
        v.pitch=clamp(v.pitch+((paired?pair.delta:null)??lock?.delta??pitchDelta),v.key-5,v.key+5);
        const value=word(v.pitch,v.key);
        if(value!==v.value){
          v.value=value;
          out.push({u,type:'bend',ch:v.ch,id:v.id,value});
        }
      }
    }
    // Compare the new sample pattern against the old continuation. All four
    // alternatives share lifecycle, timing, evidence tests and release logic.
    const advanced=forecast && voices.length===1 && !voices[0].lost &&
      forecast(memory,end,prev,voices[0],u,predicted);
    for(let i=0;i<width;i++){
      const j=end-1-i;
      if(!advanced) predicted[i]=model==='template'?mixdown[i]:model==='raw'||!gain?0:gain*interp(memory,j-lag);
      residual[width-1-i]=memory[j]-predicted[i];
    }
    const magnitude=energy(residual,width-w,width);
    let reason='quiet',q=null,shape=null,amps=null,replaced=null,rotation=null,recovered=false;
    if(rms>=level && magnitude>=Math.max(level,.045*oldRms)){
      q=searchPitch(residual,width);
      // Stiff high partials can survive a period subtraction. Test a
      // smoother residual only when the main search cannot add a note.
      if(rescue && voices.length===1 && gain && magnitude>.15*rms &&
         (!q || q.error>tolerance || Math.abs(q.pitch-voices[0].pitch)<.8)){
        const other=rescue(residual,width);
        if(other && other.error<tolerance && other.pitch>voices[0].pitch+4){
          q=other;
          recovered=true;
        }
      }
      if(recent && q && q.error<=tolerance && gain && voices.length){
        const key=Math.round(q.pitch);
        const held=voices.find(v=>Math.abs(v.pitch-q.pitch)<.6);
        const v=held??(u-released[key]<samples(rate,32)?recent[key]:null);
        if(v && u-(v.struck??v.born)>=samples(rate,42) && voices.some(a=>a.id!==v.id) &&
           magnitude>.38*v.level*v.gain){
          // Test for a phase/shape change rather than treating every
          // subtraction echo at a known pitch as a second pluck.
          const step=L*hz(v.pitch)/r;
          const phase=v.phase+((u-(v.retired??u))/4-lag)*step;
          let dot=0,aa=0,bb=0;
          for(let i=0;i<w;i++){
            const z=sample(v.shape,phase-i*step),d=residual[width-1-i];
            aa+=z*z;bb+=d*d;dot+=z*d;
          }
          rotation=dot/Math.sqrt(Math.max(aa*bb,1e-20));
          // A recent retiree must never be used to bypass a different
          // held voice's lock. Ambiguous unisons cannot be reassigned.
          const occupied=options.exclusive && voices.some(a=>a!==v &&
            (a.key===key || Math.abs(a.pitch-q.pitch)<.8));
          const preserving=v.protectUntil>u || v===voices[0] && pair?.bassPresent ||
            pair?.blockUpper && v===voices[1];
          if(!preserving && !occupied && (options.pattern || Math.abs(rotation)<.86) &&
            (!options.rearm || options.rearm({v,voices,memory,end,r,q,u,rotation,magnitude}))) replaced=v;
        }
      }
      if(!q || q.error>tolerance) reason='aperiodic';
      else if(floor?.known && voices.length && q.pitch<35.5 &&
        magnitude<2.5*floor.known) reason='line residual';
      else if(!replaced && voices.some(v=>Math.abs(v.pitch-q.pitch)<.8 ||
        (options.exclusive && v.key===Math.round(q.pitch)))) reason='held';
      else if(!replaced && options.echo && u-released[Math.round(q.pitch)]<samples(rate,32)) reason='recent off';
      else if(voices.length>=6 && !voices.includes(replaced)) reason='full';
      else if(rms<.25*oldRms) reason='falling';
      else{
        shape=cycle(residual,width,q.period);
        if(replaced && options.repick==='restore'){
          const step=L*hz(replaced.pitch)/r;
          const phase=replaced.phase+((u-(replaced.retired??u))/4-lag)*step;
          for(let i=0;i<L;i++) shape[i]+=replaced.gain*gain*
            sample(replaced.shape,phase-q.period*(1-i/L)*step);
        }
        amps=partials(shape);
        const top=Math.max(...amps),n=amps.filter(a=>a>top*.08).length;
        if(n<partialsMin || top<level) reason='sparse';
        else if(forecast?.composite?.(q,amps,voices)) reason='combined subharmonic';
        else if(options.independent && redundant(q.pitch,amps,voices)) reason='explained by higher voice';
        else if(options.coverage && energy(shape,0,L)<.48*magnitude) reason='partial cycle';
        else if(background>level && !voices.length && rms<background*1.3) reason='no restart';
        else if(options.accept && !options.accept({q,residual,width,r,amps,n,voices})) reason='unstable';
        else reason='eligible';
      }
    }
    // A negative copy of a held waveform can indicate a mute. Scope this
    // to overlaps, require the same pitch and signed evidence twice.
    if(options.loss && voices.length>=2 &&
      u-voices.at(-1).born>=samples(rate,options.settle??0)){
      for(const v of [...voices]){
        let dot=0,den=0;
        const protectedVoice=v.protectUntil>u || pair?.bassPresent && v===voices[0] ||
          options.pair?.track && pair?.keep && pair.id===v.id;
        if(!protectedVoice && !v.supported && gain && q && q.error<tolerance && Math.abs(v.pitch-q.pitch)<.55){
          for(let i=0;i<w;i++){
            dot-=v.wave[i]*residual[width-1-i];
            den+=v.wave[i]*v.wave[i];
          }
        }
        v.drop=den>1e-10 && dot>.48*den?(v.drop??0)+1:0;
        if(v.drop>=2 && voices.length>=2) off(v,u,out,'negative continuation');
      }
    }else if(options.loss) for(const v of voices) v.drop=0;
    if(options.split && !voices.length && rise!==null &&
        u-rise>=samples(rate,24) && u-rise<samples(rate,28)){
      const pair=options.split(memory,end,r,u);
      if(pair){
        for(const v of pair) birth(u,rise,v.pitch,v.shape,v.level,out,'independent series');
        reason='pair';
      }
    }
    if(reason==='eligible'){
      const target=options.exclusive?replaced?.id:null;
      tentative=tentative && tentative.target===target && Math.abs(q.pitch-tentative.pitch)<.4?
        {pitch:q.pitch,n:tentative.n+1,o:tentative.o,target}:{pitch:q.pitch,n:1,o:u,target};
      const ready=tentative.n>=confirm;
      const independent=ready && advanced && !replaced &&
        forecast.support?.(q,amps,magnitude,voices,released,residual,predicted,u);
      if(ready && forecast?.explained?.(q,residual,prev,u,advanced,voices)){
        reason='coherent growth';
        tentative=null;
      }else if(ready && options.pair?.near && !replaced && !advanced && voices.length===1 &&
          Math.abs(q.pitch-voices[0].pitch)<2.25 && u-voices[0].born<.13*rate &&
          energy(memory,end-s(20),end)<1.16*energy(memory,end-s(44),end-s(24))){
        reason='unchanged neighbour';
        tentative=null;
      }else if(ready && advanced && !replaced && forecast.removal?.(q,predicted,residual,u)){
        reason='declining partials';
        tentative=null;
      }else if(ready && !independent && options.checkAttack &&
          !options.checkAttack({q,replaced,r,memory,end,rms,oldRms,u,gain,old})){
        reason='continuous';
        tentative=null;
      }else if(tentative.n>=confirm){
        if(replaced && voices.includes(replaced)) off(replaced,u,out,'repick');
        const extra=options.separate && !voices.length ?
          options.separate({pitch:q.pitch,shape,level:magnitude,rate:r,u,
            memory,end,age:(u-rise)/4}) : null;
        if(extra){
          for(const n of extra) birth(u,tentative.o,n.pitch,n.shape,n.level,out,'shared series',n.relation);
          reason='shared';
        }else{
          const relation=options.attach?.({q,voices,replaced,r,memory,end,u});
          birth(u,tentative.o,q.pitch,shape,magnitude,out,replaced?'repick':'periodic',relation);
          if(advanced && !replaced && forecast.returned) voices.at(-1).predictedEntry=true;
          reason='on';
        }
        tentative=null;
      }
    }else tentative=null;
    // The residual pitch can disappear during a glide even while the
    // upper string still has several independently tracked harmonics.
    if(options.probe && (!tentative || pair?.strike) && voices.length===2 && hop%2===0){
      const v=voices[1];
      const independent=pair?.id===v.id && pair.strike;
      if(independent || (!pair?.blockUpper && v.relation?.staggered && !v.lost && v.pitch>voices[0].pitch+4 &&
         u-(v.struck??v.born)>=samples(rate,44) &&
         options.probe({memory,end,u,replaced:v,q:{period:r/hz(v.pitch)}}))){
        // Preserve the fitted carrier state. The delivered articulation
        // has a fresh ID, with reset and re-tuning before the new On.
        const {id,ch,key,value}=v;
        v.struck=u;
        tentative=null;
        v.id=++serial;
        const velocity=clamp(Math.round(127*Math.sqrt((independent?pair.level:v.level*v.gain)/.22)),1,127);
        const why=independent?'independent attack':'carrier attack';
        out.push({u,type:'off',ch,id,key,why},{u,type:'bend',ch,value:8192},
          {u,type:'bend',ch,value},{u,o:u,type:'on',ch,id:v.id,key,velocity,why});
        reason=why;
      }
    }
    if(observe) observe({u,rms,oldRms,lag,gain,magnitude,q,amps,reason,rotation,floor,recovered,advanced,
      active:voices.map(({id,key,ch,pitch,gain,lost})=>({id,key,ch,pitch,gain,lost}))});
  }
  const process=(block,start)=>{
    if(start!==at) throw new Error('Restart on discontinuity');
    const out=[];
    for(let j=0;j<block.length;j++){
      filter[at&63]=block[j];
      if((++at&3)===0){
        let y=0;
        for(let i=0;i<taps.length;i++) y+=taps[i]*filter[(at-1-i)&63];
        memory[cursor]=memory[2048+cursor]=y;
        cursor=(cursor+1)&2047;
      }
      if(at===samples(rate,hop*2)){
        advance(at-1,out);
        hop++;
      }
    }
    return out;
  };
  process.stop=u=>{
    const out=[];
    for(const v of [...voices]) off(v,u,out,'stop');
    tentative=null;
    return out;
  };
  return process;
}
