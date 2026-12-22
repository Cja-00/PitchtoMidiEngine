// Causal single-voice predictors for the Phase 4 residual comparison.
// Only the mixed, filtered history and a live voice estimate are supplied.
import {hz} from './audio.mjs';
import {duet,settings,removal} from './duet.mjs';
import {stream as previous,variants as old} from './excitation.mjs';

const base=old.verifiedStrike,clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const variant=(predictor,extra)=>({...base,predictor,...extra});
const checked={followStretch:true,validate:true};
const exposed={...checked,expose:true};
const veto={...exposed,continuous:true,coherence:.88};
const aligned={...veto,watch:true,memory:true,union:true};
const guarded={...aligned,newOnly:true};
const history={...guarded,sliced:true,carry:true,innovation:true};
const filtered={...aligned,lowpass:true};
export const variants={
  equalizer:variant('fir'),
  phaseBank:variant('bank',{flatGain:true}),
  decayBank:variant('bank'),
  stretched:variant('bank',{followStretch:true}),
  shaped:variant('fir',{radius:15}),
  checkedBank:variant('bank',checked),
  exposedBank:variant('bank',exposed),
  checkedFir:variant('fir',{validate:true,expose:true}),
  steadyBank:variant('bank',{...exposed,flatGain:true}),
  unchanged:variant('bank',{validate:true,expose:true}),
  singleBank:variant('bank',{...exposed,continuous:true}),
  coherentBank:variant('bank',veto),
  returnBank:variant('bank',{...veto,watch:true}),
  strictBank:variant('bank',{...veto,watch:true,coherence:.78}),
  memoryBank:variant('bank',{...veto,watch:true,memory:true}),
  alignedBank:variant('bank',aligned),
  filteredBank:variant('bank',filtered),
  compactBank:variant('bank',{...filtered,compact:true}),
  selectiveBank:variant('bank',{...filtered,selective:true}),
  guardedBank:variant('bank',guarded),
  slicedBank:variant('bank',{...guarded,sliced:true}),
  carriedBank:variant('bank',{...guarded,sliced:true,carry:true}),
  historyBank:variant('bank',history),
  riseBank:variant('bank',{...history,rise:2}),
  shiftBank:variant('bank',{...history,rise:2,drift:'offset'}),
  driftBank:variant('bank',{...history,rise:2,drift:'linear'}),
  levelBank:variant('bank',{...history,rise:1}),
  ...Object.fromEntries(Object.entries(settings).map(([name,pair])=>
    [name,variant('bank',{...history,rise:2,pair})]))
};

// Ridge fit a small filter mapping an older segment to a later segment.
// The centre delay is an integer number of estimated cycles, rounded to
// samples. Off-centre taps allow frequency-dependent phase and damping.
function fir(r,config){
  const radius=config.radius??8,n=2*radius+1;
  const a=new Float64Array(n*n),b=new Float64Array(n);
  return (x,stop,p)=>{
    const delay=Math.round(p*Math.ceil((.024*r+radius+1)/p));
    const len=Math.round(Math.max(.028*r,2*p));
    a.fill(0);b.fill(0);
    for(let t=stop-len;t<stop;t++){
      const start=t-delay-radius;
      for(let j=0;j<n;j++){
        const v=x[start+j];
        b[j]+=x[t]*v;
        for(let k=0;k<=j;k++) a[j*n+k]+=v*x[start+k];
      }
    }
    const ridge=.000002*a[0]+1e-10;
    for(let j=0;j<n;j++){
      for(let k=0;k<=j;k++){
        let v=a[j*n+k];
        for(let l=0;l<k;l++) v-=a[j*n+l]*a[k*n+l];
        a[j*n+k]=k===j?Math.sqrt(Math.max(1e-14,v+ridge)):v/a[k*n+k];
      }
      for(let k=0;k<j;k++) b[j]-=a[j*n+k]*b[k];
      b[j]/=a[j*n+j];
    }
    for(let j=n-1;j>=0;j--){
      for(let k=j+1;k<n;k++) b[j]-=a[k*n+j]*b[k];
      b[j]/=a[j*n+j];
    }
    return (input,end,width,out)=>{
      for(let i=0;i<width;i++){
        const start=end-1-i-delay-radius;
        let v=0;
        for(let j=0;j<n;j++) v+=input[start+j]*b[j];
        out[i]=v;
      }
    };
  };
}

// Alternative for changing bass pitch. Limit alignment to a common delay
// and optional rate error. The padding contains only model extrapolations.
// Start with a coarse shift and refine against the already heard mixture.
function register(input,end,out,buf,head,pad,linear){
  const n=out.length,mid=(n-1)/2;
  let offset=0,rate=0,best=Infinity;
  for(let d=-12;d<=12;d+=2){
    let loss=0;
    for(let i=0;i<n;i+=4) loss+=(input[end-1-i]-buf[head-i+d])**2;
    if(loss<best){best=loss;offset=d;}
  }
  for(let step=0;step<3;step++){
    let a=0,b=0,c=0,d=0,e=0;
    for(let i=0;i<n;i+=2){
      const t=mid-i,pos=head-i+offset+rate*t,j=Math.floor(pos),f=pos-j;
      const grad=buf[j+1]-buf[j],error=input[end-1-i]-buf[j]-grad*f;
      a+=grad*grad;b+=grad*grad*t;c+=grad*grad*t*t;
      d+=grad*error;e+=grad*error*t;
    }
    const change=linear?(a*e-b*d)/Math.max(1e-16,1.1*a*c-b*b):0;
    const next=clamp(rate+change,-.018,.018);
    offset=clamp(offset+(d-b*(next-rate))/Math.max(1e-12,a),-12,12);
    rate=next;
  }
  for(let i=0;i<n;i++){
    const pos=head-i+clamp(offset+rate*(mid-i),2-pad,pad-2),j=Math.floor(pos),f=pos-j;
    const a=buf[j-1],b=buf[j],c=buf[j+1],d=buf[j+2];
    out[i]=b+.5*f*(c-a+f*(2*a-5*b+4*c-d+f*(3*(b-c)+d-a)));
  }
}

// Fit each partial on two trailing Hann windows. Demodulating backwards
// gives a positive phase at the newest sample. Refer to the window centre
// for extrapolation, correcting both frequency offset and amplitude decay.
function bank(r,config,width,stride,guard){
  const span=Math.max(width,guard);
  const pad=config.drift?20:0;
  const tau=2*Math.PI,buf=new Float64Array(span+stride+2*pad);
  const w=new Float64Array(Math.ceil(.076*r));
  const phase=new Float64Array(37),frequency=phase.slice(),level=phase.slice(),loss=phase.slice();
  // Freeze the pre-entry estimate. Evaluate it over a short recent
  // interval without ever fitting to the suspected new upper string.
  function project(target,age,k,decaying=false){
    target.fill(0);
    for(let h=k;h<=36;h+=k){
      if(!level[h]) continue;
      const a0=phase[h]+frequency[h]*age,amp=level[h]*Math.exp(age*loss[h]);
      const step=decaying?Math.exp(-loss[h]):1;
      const c=Math.cos(frequency[h])*step,s=Math.sin(frequency[h])*step;
      let a=amp*Math.cos(a0),b=amp*Math.sin(a0);
      for(let i=0;i<target.length;i++){
        target[i]+=a;
        const next=a*c+b*s;
        b=b*c-a*s;a=next;
      }
    }
  }
  let stretch=0;
  const render=(input,end,length,out,elapsed,adjust=false)=>{
    const head=elapsed+span-1+pad;
    if(adjust) return register(input,end,out,buf,head,pad,config.drift==='linear');
    for(let i=0;i<length;i++) out[i]=buf[head-i];
  };
  render.project=project;
  // Optional continuation after a coherent increase. Keep the fitted
  // phases, scaling only the implicated series. All samples here are
  // extrapolations from earlier measurements, never reads ahead.
  if(config.carry) render.extend=(wave,part,age,k,gain)=>{
    wave.fill(0);part.fill(0);
    for(let h=1;h<=36;h++){
      if(!level[h]) continue;
      const a0=phase[h]+frequency[h]*age,amp=level[h]*Math.exp(age*loss[h]);
      const c=Math.cos(frequency[h])*Math.exp(-loss[h]);
      const s=Math.sin(frequency[h])*Math.exp(-loss[h]);
      const changed=h%k===0;
      let a=amp*Math.cos(a0),b=amp*Math.sin(a0);
      for(let i=0;i<wave.length;i++){
        wave[i]+=a;
        if(changed){wave[i]+=a*gain;part[i]+=a;}
        const next=a*c+b*s;
        b=b*c-a*s;a=next;
      }
    }
  };
  return (x,stop,p,first=1,through=36)=>{
    const n=Math.round(Math.min(.072*r,Math.max(.024*r,(config.compact?3:4)*p)));
    const mid=(n-1)*.5,step=Math.round(.61*p),fundamental=tau/p;
    if(first===1){
      for(let j=0;j<n;j++) w[j]=2*(1-Math.cos(tau*j/(n-1)))/(n-1);
      buf.fill(0);
      level.fill(0);
      stretch=0;
    }
    for(let h=first;h<=Math.min(through,config.compact?32:36,.39*p);h++){
      const carrier=fundamental*h*Math.sqrt(1+stretch*h*h);
      const c=Math.cos(carrier),s=Math.sin(carrier);
      let a=1,b=0,re=0,im=0,oldRe=0,oldIm=0;
      for(let j=0;j<n;j++){
        const i=stop-1-j,z=x[i]*w[j],old=x[i-step]*w[j];
        re+=a*z;im+=b*z;oldRe+=a*old;oldIm+=b*old;
        const next=a*c-b*s;
        b=b*c+a*s;a=next;
      }
      const amp=Math.hypot(re,im),past=Math.hypot(oldRe,oldIm);
      if(Math.min(amp,past)<.00009) continue;
      const d=Math.atan2(im*oldRe-re*oldIm,re*oldRe+im*oldIm)-carrier*step;
      const delta=Math.atan2(Math.sin(d),Math.cos(d))/step;
      if(Math.abs(delta)>.49*fundamental) continue;
      const omega=carrier+delta;
      if(config.followStretch && h>=6){
        const estimate=((omega/(fundamental*h))**2-1)/(h*h);
        stretch=clamp(stretch+.5*(estimate-stretch),0,.00025);
      }
      const slope=config.flatGain?0:clamp(Math.log(amp/past)*r/step,-10,1)/r;
      const offset=guard-span+1+mid-pad;
      const ph=Math.atan2(im,re)-carrier*mid+omega*offset;
      const scale=amp*Math.exp(slope*offset),growth=Math.exp(slope);
      if(config.coherence || config.watch){
        phase[h]=ph+omega*(span-1+pad);
        level[h]=scale*Math.exp(slope*(span-1+pad));
        frequency[h]=omega;
        loss[h]=slope;
      }
      const cr=Math.cos(omega)*growth,si=Math.sin(omega)*growth;
      a=scale*Math.cos(ph);b=scale*Math.sin(ph);
      for(let i=0;i<buf.length;i++){
        buf[i]+=a;
        const next=a*cr-b*si;
        b=b*cr+a*si;a=next;
      }
    }
    return render;
  };
}

function prepare(r,width,config,observe){
  const stride=Math.round(.012*r),guard=Math.round((config.validate ? .036 : .026)*r);
  const makeBank=()=>bank(r,config,width,stride+3,guard);
  const fit=config.predictor==='fir'?fir(r,config):makeBank();
  const slots=config.sliced?[fit,makeBank()]:null;
  let slot=0,part=0,anchor=0,reference=0;
  const n=Math.round(.010*r),check=new Float64Array(n);
  let last=-Infinity,owner=null,render,floor=0,relative=1,period=0;
  let prev=null,solo=0,previousAt=-Infinity,needed=true,adjust=false;
  const horizon=Math.round(.052*r);
  const extra=config.carry?new Float64Array(horizon+width):null;
  const basis=extra?.slice();
  let handoff=-Infinity,carried=false,carryFloor=0,offset=0;
  const history=new Float64Array(20);
  let frame=0;
  if(config.pair?.direction) forecast.removal=(q,predicted,residual,u)=>
    removal(q,predicted,residual,config.pair.direction,u,observe);
  if(config.pairModel){
    const compare=config.pairModel(r);
    let shadow=null,until=0;
    forecast.pair=(x,end,at,voices,u)=>{
      const waiting=voices.length===1 && at<until && shadow;
      const upper=waiting||voices[1];
      const replacedBass=config.pair.joint && voices.length===2 && voices[0].struck>upper.born;
      if((!waiting && voices.length!==2) || !upper?.predictedEntry ||
         (!replacedBass && voices[0].id!==owner) ||
         upper.pitch<voices[0].pitch+3 || at-last>(config.pair.long?3:1.2)*r){
        shadow=null;
        return null;
      }
      const answer=compare(x,end,at,upper,u,render.project,at-last,period,replacedBass);
      if(waiting){
        if(!answer?.restart) return null;
        answer.pitch=upper.pitch;shadow=null;
      }else if(config.pair.resume){
        shadow=answer?.mute?upper:null;
        until=at+.084*r;
      }
      return answer;
    };
  }
  function forecast(x,end,at,v,u,out){
    carried=false;
    if(config.continuous){
      if(prev!==v.id || at-previousAt>.003*r){
        solo=at;
        handoff=-Infinity;
        frame=0;
        if(slots){
          if(!config.pair?.resume || owner!==v.id) owner=null;
          part=0;
        }
      }
      prev=v.id;previousAt=at;
      if(at-solo<(slots ? .087 : .097)*r) return false;
    }
    if(v.pitch<33 || v.pitch>60 || u-v.born<(slots ? .090 : .100)*r*4){
      if(slots){owner=null;part=0;}
      return false;
    }
    const p=r/hz(v.pitch);
    let updated=false;
    if(slots){
      // A retired upper may have kept the old phase model for a quick
      // restart. Its finite rendered block cannot serve the next solo fit.
      if(config.pair?.resume && at-last>stride+2) owner=null;
      // Keep one immutable bank in use while building the next across
      // six 2 ms hops. At the first hop the fit already ends 26 ms in
      // the past. Subtract the actual elapsed count at fractional hops.
      if(!part){anchor=at+n;reference=p;}
      const next=slots[slot](x,end+anchor-at-guard,reference,part*6+1,part*6+6);
      if(++part===6){
        render=next;part=0;slot=1-slot;
        last=anchor;owner=v.id;period=reference;updated=true;
      }
      if(owner!==v.id) return false;
    }else if(owner!==v.id || at-last>=stride){
      last=at;
      owner=v.id;
      period=p;
      if(config.selective){
        // If a single period already matches, leave the original detector
        // in charge. Use an older interval so the attack cannot select it.
        const k=Math.floor(p),f=p-k;
        let power=0,error=0;
        for(let i=end-guard;i<end-guard+n;i++){
          const a=x[i],b=(1-f)*x[i-k]+f*x[i-k-1];
          power+=a*a;
          error+=(a-b)**2;
        }
        needed=error>.0016*power;
        if(!needed) return false;
      }
      render=fit(x,end-guard,p);
      updated=true;
    }
    if(updated){
      // Validate strictly after the fit and before the prospective entry.
      // No prediction is accepted just because it erases today's signal.
      if(config.validate){
        const checkEnd=end-guard+n-(at-last);
        render(x,checkEnd,n,check,n-guard);
        let loss=0,energy=0;
        for(let i=0;i<n;i++){
          const a=x[checkEnd-1-i];
          loss+=(a-check[i])**2;
          energy+=a*a;
        }
        floor=Math.sqrt(loss/n);
        relative=Math.sqrt(loss/(energy+1e-15));
        adjust=!!config.drift && relative>.035;
        if(adjust){
          render(x,checkEnd,n,check,n-guard,true);
          loss=0;
          for(let i=0;i<n;i++) loss+=(x[checkEnd-1-i]-check[i])**2;
          floor=Math.sqrt(loss/n);
          relative=Math.sqrt(loss/(energy+1e-15));
        }
      }
    }
    if(!needed) return false;
    if(extra && at-handoff<=horizon && relative>.035){
      offset=horizon-(at-handoff);
      for(let i=0;i<width;i++) out[i]=extra[offset+i];
      carried=true;
    }
    if(observe) observe({u,forecast:{owner,age:at-last,guard,relative,floor,carried}});
    if(carried) return true;
    if(config.validate && relative>.075){
      if(config.innovation) history[frame++%20]=Infinity;
      return false;
    }
    render(x,end,width,out,at-last,adjust);
    // A validation interval near the fit may hide slow beating. Compare
    // errors measured at the actual prediction distance 24–38 ms ago.
    // Leave the single-delay test available if prediction was already poor.
    if(config.innovation){
      let signal=0,loss=0;
      for(let i=0;i<n;i++){
        const value=x[end-i-1];
        signal+=value*value;
        loss+=(value-out[i])**2;
      }
      let prior=0;
      const count=Math.min(8,Math.max(0,frame-11));
      for(let j=0;j<count;j++) prior+=history[(frame-j-12)%20];
      const error=Math.sqrt(loss/(signal+1e-14));
      history[frame++%20]=error;
      const accept=count?prior/count<.04 || error>1.9*prior/count:relative<.026;
      if(observe) observe({u,innovation:{error,prior:count?prior/count:null,accept}});
      return accept;
    }
    return true;
  }
  // When the old bass is predictable, a quiet upper may be much clearer
  // in the innovation than in the mixture. Retain the original period,
  // coverage and partial tests. Only the mixed-level rise can be waived.
  if(config.expose) forecast.support=(q,amps,level,voices,released,residual,predicted,u)=>{
    if(voices.length!==1 || q.pitch<voices[0].pitch+4 || (!carried && relative>.035) ||
       q.error>.065 || level<4*(carried?carryFloor:floor)) return false;
    // Loss of an upper that once sounded with this bass can leave a
    // negative copy. In that case retain the normal mixed-level gate.
    if(config.newOnly && released[Math.round(q.pitch)]>=voices[0].born) return false;
    const peak=Math.max(...amps);
    let strong=0;
    for(const a of amps) if(a>.11*peak) strong++;
    if(strong<3) return false;
    if(!config.rise) return true;
    // A vanishing note also leaves a periodic residual. Ask whether any
    // of its upper harmonics actually increased over the estimated bass.
    const span=Math.min(width,Math.round(1.85*q.period));
    let rises=0;
    for(let h=2;h<=Math.min(14,.37*q.period);h++){
      const omega=2*Math.PI*h/q.period,c=Math.cos(omega),s=Math.sin(omega);
      let a=1,b=0,x=0,y=0,dx=0,dy=0;
      for(let i=0;i<span;i++){
        const weight=1-Math.cos(2*Math.PI*i/(span-1));
        const z=weight*predicted[i],d=weight*residual[width-1-i];
        x+=a*z;y+=b*z;dx+=a*d;dy+=b*d;
        const next=a*c-b*s;
        b=b*c+a*s;a=next;
      }
      const delta=Math.hypot(dx,dy);
      if(delta>span*.00016 && Math.hypot(x+dx,y+dy)>Math.hypot(x,y)+.42*delta) rises++;
    }
    if(observe) observe({u,rises});
    return rises>=config.rise;
  };
  const component=new Float64Array(Math.round(.010*r));
  let blocked=null,until=-Infinity,blockedPitch=0;
  if(config.coherence) forecast.explained=(q,residual,at,u,advanced,voices)=>{
    // Once a change contaminates the validation interval, reverting to
    // the ordinary delay can otherwise reissue the same rejected pitch.
    if(!advanced) return config.memory && voices.length===1 && voices[0].id===blocked &&
      u<until && Math.abs(q.pitch-blockedPitch)<.5;
    const ratio=period/q.period,k=Math.round(ratio);
    if(k<2 || k>6 || Math.abs(ratio/k-1)>.035) return false;
    if(carried){
      for(let i=0;i<component.length;i++) component[i]=basis[offset+i];
    }else render.project(component,at-last,k);
    let a=0,b=0,c=0;
    for(let i=0;i<component.length;i++){
      const x=component[i],z=residual[width-1-i];
      a+=x*x;b+=x*z;c+=z*z;
    }
    const correlation=b/Math.sqrt(a*c+1e-20);
    if(observe) observe({u,subset:{k,correlation}});
    const pass=a>1e-6 && Math.abs(correlation)>config.coherence;
    if(extra && !carried && pass && correlation>.97 && relative<.035 &&
       blocked===owner && u<until && Math.abs(q.pitch-blockedPitch)<.5){
      handoff=at;
      carryFloor=floor;
      render.extend(extra,basis,at-last+horizon,k,clamp(b/a,0,4));
    }
    if(pass && config.memory){
      blocked=owner;until=u+.042*4*r;blockedPitch=q.pitch;
    }
    return pass;
  };
  // Two voices a fifth apart can suggest a nonexistent note below them.
  // Demand energy outside the union of their partials for such proposals.
  if(config.union) forecast.composite=(q,amps,voices)=>{
    if(voices.length!==2 || !voices[1].predictedEntry) return false;
    const a=2**((voices[0].pitch-q.pitch)/12),b=2**((voices[1].pitch-q.pitch)/12);
    const i=Math.round(a),j=Math.round(b);
    if(i<2 || j<2 || i===j || Math.abs(a/i-1)>.025 || Math.abs(b/j-1)>.025) return false;
    let total=0,novel=0;
    for(let h=1;h<=amps.length;h++){
      const e=amps[h-1]**2;
      total+=e;
      if(h%i && h%j) novel+=e;
    }
    return novel<.18*total;
  };
  if(config.watch) forecast.returned=(x,end,at,v,bass,u)=>{
    if(!v.predictedEntry || bass.id!==owner || u-v.born<.044*4*r ||
       at-last>.8*r || relative>.035) return false;
    render.project(component,at-last,1);
    let a=0,b=0,smoothed=0,running=0;
    const len=Math.round(.00075*r);
    for(let i=0;i<component.length;i++){
      const z=x[end-1-i];
      a+=z*z;b+=(z-component[i])**2;
      if(config.lowpass){
        running+=z-component[i];
        if(i>=len) running-=x[end-1-i+len]-component[i-len];
        if(i>=len-1) smoothed+=running*running;
      }
    }
    let diff=Math.sqrt(b/component.length);
    const ratio=Math.sqrt(b/(a+1e-16));
    if(config.lowpass && hz(v.pitch)<420)
      diff=Math.min(diff,Math.sqrt(smoothed/(component.length-len+1))/len*1.35);
    v.returnCount=ratio<.15 && diff<.28*v.level?(v.returnCount??0)+1:0;
    if(observe) observe({u,returnTest:{diff,ratio,level:v.level,count:v.returnCount}});
    return v.returnCount>=2;
  };
  return forecast;
}
export function stream(rate,config,observe){
  if(config.pair) config={...config,pairModel:r=>duet(r,config.pair,observe)};
  return previous(rate,config.predictor?
    {...config,forecast:(r,width)=>prepare(r,width,config,observe)}:config,observe);
}
