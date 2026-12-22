// Two-string experiments for a staggered upper attack. Extrapolate the
// pre-entry bass. Measure the remaining harmonics against predictions from
// earlier upper-string frames. No reference information enters the model.
import {hz} from './audio.mjs';
import {partialLife} from './partial-life.mjs';

const jump={mute:true,hold:true,pick:true,pitch:true,relative:true};
const low={...jump,loss:true,root:true};
const tracking={...low,bassPick:true,track:true};
const sharp={...tracking,sharp:true};
const resume={...sharp,resume:true};
const careful={...resume,confidence:true};
const wider={...careful,wide:true};
const bands={...careful,bands:true};
const cue={...bands,cue:true};
const follow={...bands,follow:true};
const fall={...follow,fall:true};
const isolate={...fall,isolate:true};
const survive={...isolate,survive:true};
const both={...survive,lower:true};
const neighbor={...both,near:true};
// Conservative attack confirmation, with separate checks for the bass.
// The close-pitch veto and long extrapolation are deliberately excluded.
const joint={...isolate,lower:true,joint:true};
const renewed={...joint,fifth:true,renew:true};
const bridge={...renewed,refit:true};
const resolved={...bridge,resolve:true};
const split={...resolved,relay:true,pivot:true,fixedSpan:true};
export const settings={
  pairJoint:joint,
  pairCautious:{...joint,cautious:true},
  pairFifth:{...joint,fifth:true},
  pairRenew:renewed,
  pairAnchor:{...joint,renew:true},
  pairRefit:{...joint,renew:true,refit:true},
  pairBridge:bridge,
  pairWindow:resolved,
  pairRelay:{...resolved,relay:true},
  pairPivot:{...resolved,relay:true,pivot:true},
  pairSplit:split,
  pairSelective:{...split,selective:true},
  pairHandoff:{...renewed,pivot:true},
  pairSurvive:survive,
  pairLower:both,
  pairNear:neighbor,
  pairLong:{...neighbor,long:true},
  pairFollow:follow,
  pairFall:fall,
  pairIsolate:isolate,
  pairBands:bands,
  pairCue:cue,
  pairEdge:{...cue,edge:true},
  pairCare:careful,
  pairWide:wider,
  pairDip:{...wider,dip:true},
  pairTrack:tracking,
  pairSharp:sharp,
  pairResume:resume,
  pairBase:low,
  pairBoth:{...low,bassPick:true},
  pairSign:{...low,bassPick:true,direction:true},
  pairUnique:{...low,bassPick:true,direction:'bands'},
  pairJump:jump,
  pairLoss:{...jump,loss:true},
  pairGuard:{...jump,loss:true,guard:true},
  pairOff:{mute:true},
  pairKeep:{mute:true,hold:true},
  pairPick:{mute:true,hold:true,pick:true},
  pairPitch:{mute:true,hold:true,pick:true,pitch:true}
};
const clip=(x,a,b)=>Math.max(a,Math.min(b,x));
const tau=2*Math.PI;
const make=n=>new Float64Array(n);
const bins=12;
const column=()=>({re:make(bins),im:make(bins),amp:make(bins),at:0,power:0});

function coefficients(frame,residual,n,omega,count){
  for(let h=0;h<count;h++){
    const w=omega*(h+1),c=Math.cos(w),s=Math.sin(w);
    let a=1,b=0,re=0,im=0;
    for(let j=0;j<n;j++){
      re+=a*residual[j];im+=b*residual[j];
      const t=a*c-b*s;b=b*c+a*s;a=t;
    }
    frame.re[h]=re;frame.im[h]=im;frame.amp[h]=Math.hypot(re,im);
  }
}

// After a lower attack, save an estimate of the upper from just before
// the disturbance. In each upper bin, subtract its extrapolation to obtain
// the new bass contribution. Only extrapolate that lower term over 12 ms.
function refitBass(r){
  const phase=make(bins),speed=make(bins),level=make(bins);
  const history=Array.from({length:7},column);
  const errors=make(10);
  let start=0,step=0,peak=0,votes=0,picks=0;
  function freeze(a,b,omega,count){
    start=b.at;step=peak=votes=picks=0;
    for(let h=0;h<count;h++){
      phase[h]=Math.atan2(b.im[h],b.re[h]);
      const w=omega*(h+1),dt=b.at-a.at,d=phase[h]-Math.atan2(a.im[h],a.re[h])-w*dt;
      speed[h]=w+clip(Math.atan2(Math.sin(d),Math.cos(d))/dt,-tau*10/r,tau*10/r);
      level[h]=Math.min(b.amp[h],1.1*a.amp[h]);
      peak=Math.max(peak,level[h]);
    }
  }
  function measure(now,count){
    const next=history[step%7],prev=history[(step+4)%7],past=history[(step+1)%7];
    next.at=now.at;
    const age=(now.at-start)/r;
    let lines=0,loss=0,energy=0,negative=0,aligned=0,scatter=0,change=0,powerSum=0;
    for(let h=0;h<count;h++){
      if(level[h]<Math.max(.00032,.1*peak)) continue;
      const amp=level[h]*Math.exp(-1.8*age),angle=phase[h]+speed[h]*(now.at-start);
      const re=amp*Math.cos(angle),im=amp*Math.sin(angle);
      next.re[h]=now.re[h]-re;
      next.im[h]=now.im[h]-im;
      if(step<6) continue;
      const dt=now.at-prev.at,lag=prev.at-past.at;
      const turn=Math.atan2(prev.im[h]*past.re[h]-prev.re[h]*past.im[h],
        prev.re[h]*past.re[h]+prev.im[h]*past.im[h])+speed[h]*(dt-lag);
      const gain=clip(Math.hypot(prev.re[h],prev.im[h])/(Math.hypot(past.re[h],past.im[h])+1e-12),.91,1.02);
      const c=gain*Math.cos(turn),s=gain*Math.sin(turn);
      const dr=next.re[h]-prev.re[h]*c+prev.im[h]*s;
      const di=next.im[h]-prev.re[h]*s-prev.im[h]*c;
      const dot=-(dr*re+di*im),power=dr*dr+di*di;
      lines++;
      loss+=dot;energy+=amp*amp;
      powerSum+=power;
      scatter+=Math.min(2,Math.sqrt(power)/amp);
      if(power>.31*amp*amp) change++;
      if(dot>.28*amp*amp) negative++;
      if(power>.10*amp*amp && power<3*amp*amp && dot>.62*amp*Math.sqrt(power)) aligned++;
    }
    const ratio=loss/(energy+1e-14);
    const fall=step>=9 && lines>=3 && ratio>.38 && ratio<1.7 &&
      negative>=.52*lines && aligned>=.46*lines;
    votes=fall?votes+1:0;
    let floor=0;
    if(step>=15) for(let i=4;i<=9;i++) floor+=errors[(step-i)%10]/6;
    const error=scatter/Math.max(lines,1);
    errors[step%10]=error;
    const fresh=step>=15 && lines>=3 && change>=.52*lines && floor<.36 &&
      error>floor+.45 && error>.75 && (ratio<.48 || error>1.18);
    picks=fresh?picks+1:0;
    step++;
    return {lines,aligned,ratio,negative,votes,mute:votes>=2,error,floor,change,
      attack:picks===2,volume:Math.sqrt(.5*powerSum)};
  }
  return {freeze,measure};
}

// A disappearing note can leave an inverted copy of itself. Test whether
// the changing harmonics now carry more or less of their earlier energy.
export function removal(q,predicted,residual,mode,u,observe){
  const n=Math.min(predicted.length,Math.round(2.2*q.period));
  let up=0,down=0,votes=0,weight=0,lines=0;
  for(let h=1;h<=Math.min(14,.37*q.period);h++){
    const angle=tau*h/q.period,c=Math.cos(angle),s=Math.sin(angle);
    let a=1,b=0,pr=0,pi=0,dr=0,di=0;
    for(let j=0;j<n;j++){
      const w=(1-Math.cos(tau*j/(n-1)))/n,d=residual[predicted.length-1-j]*w,y=predicted[j]*w;
      pr+=a*y;pi+=b*y;dr+=a*d;di+=b*d;
      const t=a*c-b*s;b=b*c+a*s;a=t;
    }
    const amp=Math.hypot(dr,di);
    if(amp<.00018) continue;
    const prev=Math.hypot(pr,pi),now=Math.hypot(pr+dr,pi+di);
    const d=(now-prev)/amp,z=amp/(prev+now+1e-10);
    if(d>.4 && now>1.4*prev) up++;
    if(d<-.4 && prev>1.4*now) down++;
    votes+=d*z;weight+=z;lines++;
  }
  const change=votes/(weight+1e-10);
  const veto=mode==='bands'?down>up && up<=1:change<-.15;
  if(observe) observe({u,direction:{up,down,change,lines,veto}});
  return veto;
}

// Measure the complex change in bass harmonics that avoid the higher
// string. A diverging lower string invalidates the upper residual.
function lower(x,end,model,period,upper,fifth){
  const ratio=upper*period/tau;
  const close=fifth && ratio>1.4 && ratio<1.6;
  const n=Math.min(model.length,Math.round((close?2.65:2.1)*period));
  let lines=0,turned=0,error=0,energy=0,power=0,cross=0;
  for(let h=1;h<=8;h++){
    if(Math.abs(h-ratio*Math.round(h/ratio))<(close?.39:.85)) continue;
    const w=tau*h/period,c=Math.cos(w),s=Math.sin(w);
    let a=1,b=0,pr=0,pi=0,re=0,im=0;
    for(let j=0;j<n;j++){
      const weight=(1-Math.cos(tau*j/(n-1)))/n,p=model[j]*weight,y=x[end-j-1]*weight;
      pr+=a*p;pi+=b*p;re+=a*y;im+=b*y;
      const t=a*c-b*s;b=b*c+a*s;a=t;
    }
    const amp=Math.hypot(pr,pi),value=Math.hypot(re,im);
    if(amp<.0008) continue;
    const dot=pr*re+pi*im;
    if(value>.36*amp && dot<.55*amp*value) turned++;
    lines++;
    error+=(re-pr)**2+(im-pi)**2;
    energy+=amp*amp;power+=value*value;cross+=dot;
  }
  return {lines,turned,error:Math.sqrt(error/(energy+1e-10)),gain:Math.sqrt(power/(energy+1e-10)),
    volume:Math.sqrt(.5*power),similarity:cross/Math.sqrt(energy*power+1e-16)};
}

export function duet(r,config,observe){
  const max=Math.ceil((config.resolve?.055:config.wide?.034:.026)*r);
  const wave=make(max),window=make(max),residual=make(max);
  // Keep the original lower-attack observation span for the matched
  // comparison even when a later refit needs more scratch space.
  const bassWindow=config.fixedSpan?wave.subarray(0,Math.ceil(.026*r)):wave;
  const frames=Array.from({length:8},column);
  const state={id:null,keep:false,mute:false,strike:false,delta:null,level:0,gain:0};
  let owner=null,base=0,n=0,omega=0,count=0,step=0,peak=0,pending=0,drops=0;
  const transient=make(12);
  const spectrum=config.bands?partialLife(r):null;
  const refit=config.refit?refitBass(r):null;
  const pre=config.resolve?[column(),column()]:null;
  let fitted=false;
  let last=-Infinity,priorError=1,changeAt=-Infinity,turns=0,quiet=Infinity;
  let waiting=false,restart=0,present=0;
  return (x,end,at,v,u,project,age,period,replacedBass=false)=>{
    // Run at 4 ms intervals. A missing frame interrupts the history.
    state.strike=state.bassStrike=state.restart=false;
    if(config.pivot) state.refresh=false;
    state.delta=null;
    if(Math.round((u+1)/(.008*r))%2) return state.id===v.id?state:null;
    if(owner!==v.id || at-last>.005*r){
      owner=state.id=v.id;
      base=v.pitch;
      omega=tau*hz(base)/r;
      count=Math.min(bins,Math.floor(.38*tau/omega));
      n=config.wide?Math.round(clip(2*period,.012*r,.033*r)):Math.round(clip(2.25*tau/omega,.011*r,.024*r));
      for(let j=0;j<n;j++) window[j]=(1-Math.cos(tau*j/(n-1)))/(n-1);
      step=pending=drops=peak=turns=0;
      priorError=1;changeAt=-Infinity;
      waiting=false;restart=present=0;quiet=Infinity;
      fitted=false;
      state.mute=state.keep=false;
    }
    last=at;
    const now=frames[step%8],prior=frames[(step+6)%8],old=frames[(step+4)%8];
    now.at=at;
    // Test that the lower fundamental is still present. If it vanishes,
    // subtracting a predicted bass would fabricate a large negative copy.
    project(wave,age,1,true);
    let ax=0,ay=0,bx=0,by=0,mix=0;
    const span=Math.min(bassWindow.length,Math.round(1.65*period));
    const c=Math.cos(tau/period),s=Math.sin(tau/period);
    let a=1,b=0;
    for(let j=0;j<span;j++){
      const z=x[end-j-1],p=wave[j];
      ax+=a*z;ay+=b*z;bx+=a*p;by+=b*p;
      mix+=z*z;
      const t=a*c-b*s;
      b=b*c+a*s;a=t;
    }
    const low=Math.hypot(ax,ay)/(Math.hypot(bx,by)+1e-10);
    for(let j=0;j<n;j++) residual[j]=(x[end-j-1]-(replacedBass && fitted?0:wave[j]))*window[j];
    let power=0,active=0,broken=0,falls=0,scatter=0,coherent=0,shift=0,mass=0;
    coefficients(now,residual,n,omega,count);
    for(let h=0;h<count;h++){
      const w=omega*(h+1),re=now.re[h],im=now.im[h],amp=now.amp[h];
      power+=amp*amp;
      if(step<4) continue;
      const before=old.amp[h],prev=prior.amp[h];
      if(before<Math.max(.00022,.08*Math.sqrt(old.power))) continue;
      active++;
      if(amp<.42*before) falls++;
      // A steady decay has constant logarithmic slope and phase advance.
      // Compare z(t) with z(t-d)^2/z(t-2d), retaining sample rounding.
      const dt=at-prior.at,lag=prior.at-old.at;
      const ph=Math.atan2(prior.im[h]*old.re[h]-prior.re[h]*old.im[h],
        prior.re[h]*old.re[h]+prior.im[h]*old.im[h])+w*(dt-lag);
      const ar=Math.cos(ph),ai=Math.sin(ph);
      const gain=clip(prev/before,.8,1.1);
      const pr=(prior.re[h]*ar-prior.im[h]*ai)*gain;
      const pi=(prior.re[h]*ai+prior.im[h]*ar)*gain;
      const error=Math.hypot(re-pr,im-pi)/(amp+prev*gain+1e-12);
      scatter+=error;
      if(error>.38 && amp>.26*before) broken++;
      if(h<4 && amp>.25*before && error<.25){
        const turn=Math.atan2(im*prior.re[h]-re*prior.im[h],re*prior.re[h]+im*prior.im[h])-w*dt;
        const delta=Math.atan2(Math.sin(turn),Math.cos(turn))/(w*dt);
        shift+=delta*amp*amp;mass+=amp*amp;
        coherent++;
      }
    }
    now.power=power;
    const level=state.level=Math.sqrt(.5*power);
    peak=Math.max(peak,level);
    const ratio=step>=4?Math.sqrt(power/(old.power+1e-14)):1;
    const ageMs=(u-(v.struck??v.born))*250/r;
    let root=config.root?lower(x,end,bassWindow,period,omega,config.fifth):null;
    const partials=spectrum?.(x,end,v,omega,period,config.follow?tau*hz(v.pitch)/r:null);
    const stable=low>.5 && low<1.65 && mix>1e-8;
    // Once the bass is replaced its old extrapolation cannot support
    // another decision. The independently measured upper bands still can.
    if(replacedBass){
      // Re-test energy in the low string's own bands even though their
      // phases have changed. They remain useful for detecting its mute.
      state.bassPresent=!!config.renew && root.lines>=2 && root.gain>.29;
      state.blockUpper=true;
      state.keep=partials.lines>=3 && partials.alive>=.6*partials.lines && partials.relative>.24;
      state.gain=v.gain;
      state.mute=partials.absent>=2 && partials.recentFall;
      const fresh=fitted?refit.measure(now,count):null;
      if(state.bassPresent && fresh?.mute) state.mute=true;
      if(config.relay && state.bassPresent && !state.mute && fresh?.attack && fresh.volume>.0018){
        state.strike=true;
        state.level=fresh.volume;
      }
      if(config.pivot) state.refresh=state.bassPresent && state.mute;
      if(observe) observe({u,duet:{...state,replacedBass,partials,root,fresh}});
      return state;
    }
    if(root){
      if(root.error>.32 && priorError<(config.track?.32:.23) && step>=6) changeAt=at;
      const altered=root.error>.31 && at-changeAt<.032*r;
      if(altered || root.error>.44){
        state.keep=false;
        const launch=config.lower ?
          root.turned>=.32*root.lines && root.gain>.4 && (root.similarity<.62 || root.error>.86):
          root.turned>=.5*root.lines && root.gain>.45 && root.similarity<.65 && root.error>.7;
        if(altered && root.lines>=2 && launch) turns++;
        else turns=0;
        state.bassStrike=!!config.bassPick && turns===2;
        if(state.bassStrike && refit && step>=7){
          if(pre){
            // Once the decision is made, measure the earlier upper with
            // the same longer window used to resolve the new bass.
            n=Math.round(clip(3.25*period,.025*r,.055*r));
            for(let j=0;j<n;j++) window[j]=(1-Math.cos(tau*j/(n-1)))/(n-1);
            for(let i=0;i<2;i++){
              const lag=Math.round((.042-.012*i)*r),f=pre[i];
              f.at=at-lag;
              project(wave,age-lag,1,true);
              for(let j=0;j<n;j++) residual[j]=(x[end-j-1-lag]-wave[j])*window[j];
              coefficients(f,residual,n,omega,count);
            }
            refit.freeze(pre[0],pre[1],omega,count);
          }else refit.freeze(frames[(step+1)%8],frames[(step+3)%8],omega,count);
          fitted=true;
        }
        state.bassLevel=root.volume;
        pending=0;
      }
      // At a fifth, the lower bins are close enough to the upper series
      // that a loud upper pick can disrupt them. Keep their lower attack
      // test, but use only distant bins to veto an upper while bass phase
      // and strength are consistent with the previous note.
      priorError=root.error;
      if(config.selective && omega*period/tau>1.4 && omega*period/tau<1.6 &&
         root.similarity>.72 && root.gain>.57 && root.gain<1.48 && !state.bassStrike){
        if(observe) observe({u,closeBass:root});
        root=lower(x,end,bassWindow,period,omega,false);
      }
      if(config.track){
        state.bassPresent=root.lines>=2 && root.gain>.19 && root.similarity>.84;
        if(root.error>.57 && root.gain>.3) present=at;
        state.blockUpper=at-present<.06*r || root.error>.24;
      }
    }
    const decay=active>=3 && falls>=.6*active && ratio<.48;
    const change=active>=4 && broken>=.6*active && scatter>.39*active;
    const strength=scatter/Math.max(1,active);
    let baseline=0;
    if(step>=9) for(let j=4;j<=8;j++) baseline+=.2*transient[(step-j)%12];
    transient[step%12]=strength;
    const independent=config.survive && partials.lines>=3 && partials.alive>=.6*partials.lines;
    const sudden=step>=12 && (baseline<.26 || independent && baseline<.48) &&
      strength>baseline+.22 && broken>=.32*active && active>=3;
    const lost=config.loss && active>=3 && ratio<.58 && level<.42*peak && falls>=.35*active;
    if(stable && ageMs>=34 && (decay||lost)) drops++;
    else drops=0;
    state.mute=config.mute && drops>=2;
    const carry=config.relative && step<4 && v.struck!=null;
    state.keep=config.hold && stable && level>.20*peak && (active>=3||carry) && !decay;
    if(config.guard && baseline>.20) state.keep=false;
    state.gain=level/Math.max(.0001,v.level);
    if(config.pitch && state.keep && coherent>=2){
      const pitch=base+12*Math.log2(clip(1+shift/mass,.85,1.16));
      state.delta=clip(.45*(pitch-v.pitch),-.08,.08);
    }
    if(config.pick && ageMs>=44 && stable){
      state.strike=pending>0 && ratio>.26 && level>.17*peak && !decay;
      if(config.relative) state.strike=state.strike && !lost && low>.76 && low<1.25 && level>.0018;
      pending=(config.relative?sudden:change) && ratio>.36?1:0;
    }else pending=0;
    if(root && root.error>.31){
      state.strike=state.mute=false;
      state.delta=null;
      state.keep=at-changeAt<.087*r && root.gain>.1;
      state.gain=v.gain;
    }
    if(config.track){
      if(state.blockUpper){
        state.strike=false;
        state.keep=root.gain>.1;
      }
      if(config.sharp && stable && !state.blockUpper && step>=4){
        const recent=Math.sqrt(power/(prior.power+1e-15));
        const sharp=recent<.50 || ratio<.27;
        if(sharp) quiet=at;
        state.mute=state.mute && at-quiet<.012*r;
        if(!state.mute && level>.10*peak && strength<.24 && coherent>=2)
          state.keep=true;
      }
      if(config.confidence){
        // Phase scatter in an unchanging note means that prediction error
        // already dominates the upper estimate. Hand back to the tracker.
        if(baseline>.23 || root.error>.23){
          state.keep=at-changeAt<.065*r && root.gain>.13 && root.similarity>.72;
          state.delta=null;
        }
        if(root.gain>.25 && root.similarity>.91 && root.error>.3){
          state.strike=false;
          state.mute=false;
        }
        if(step<4 && v.struck!=null) state.keep=true;
        if(config.dip && !state.blockUpper && ageMs>=32){
          const clear=level<.16*peak || (ratio<.33 && falls>.5*active);
          if(!clear && strength<.23 && active>=3){
            state.mute=false;
            if(level>.09*peak && root.error<.13) state.keep=true;
          }
          if(ratio<.35 && level<.23*peak && active>=3 && drops>=2) state.mute=true;
        }
      }
      if(partials && ageMs>=31){
        const {lines,alive,down,absent,relative,falls}=partials;
        if(lines>=3 && root.gain>.32){
          if(absent>=2 && (config.follow || Math.abs(v.pitch-base)<.42) &&
             (!config.fall || partials.recentFall)){
            state.mute=true;state.keep=state.strike=false;
          }else if(config.cue && alive>=.65*lines && relative>.28 && root.error<.22){
            state.mute=false;
            state.keep=true;
          }
          if(config.cue && (falls>=.55*lines || down>=.6*lines)) state.strike=false;
        }
        if(config.fall && (down>=.55*lines && lines>=3 ||
          !config.survive && baseline>.16 && ratio<.88)) state.strike=false;
        if(config.survive){
          if(independent && !state.blockUpper && relative>.32 && strength>baseline+.15)
            state.keep=true;
          if(baseline>=.16 && (ratio<.85 || relative<.39 || !independent))
            state.strike=false;
          if(root.error>.18 && baseline>.13) state.strike=false;
        }
        if(config.isolate && !state.blockUpper){
          if(alive>=3 && alive>.6*lines && relative>.26) state.mute=false;
          if(strength<.2 && level>.14*peak && coherent>=2 && root.error<.15){
            state.keep=true;
            if(ratio>.32) state.mute=false;
          }
        }
        if(config.edge && (baseline>.16 && ratio<.88 || strength>.46 && ratio<.65))
          state.strike=false;
      }
      if(config.joint && partials && !state.blockUpper && partials.lines>=3){
        // Preserve steady partials through a brief dip. After a true mute
        // the bands disappear, even if the predicted bass slowly drifts.
        if(partials.alive>=.55*partials.lines && partials.relative>.24 && ratio>.30 &&
           ageMs>=32 && root.error<.16){
          state.keep=true;
          state.mute=false;
        }
        if(partials.absent>=2 && partials.recentFall && ageMs>=32){
          state.mute=true;
          state.strike=state.keep=false;
        }
      }
      // If the upper never occupied two bins of its own, avoid
      // reinforcing that tentative attribution against a later attack.
      if(config.cautious && partials.lines<2 && ageMs>=32){
        state.keep=state.strike=state.mute=state.blockUpper=false;
        state.delta=null;
      }
      if(config.resume){
        if(waiting){
          // Listen to the same bins briefly after a confirmed upper mute.
          // A new start needs a rise relative to the post-mute background.
          let up=0;
          for(let i=0;i<count;i++)
            if(now.amp[i]>Math.max(.00031,old.amp[i]*2.25)) up++;
          const returnOn=stable && root.error<.24 && level>.32*peak && ratio>1.65 && up>=3;
          restart=returnOn?restart+1:0;
          state.restart=restart>=2;
        }
        if(state.mute) waiting=true;
      }
    }
    step++;
    if(observe) observe({u,duet:{...state,low,peak,ratio,active,falls,broken,scatter,stable,ageMs,baseline,sudden,root,partials}});
    return state;
  };
}
