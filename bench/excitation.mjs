// Phase 4. Confirm re-excitation on an already owned pitch using only
// the recent mono history. No additional samples or retrospective events.
import {stream as prior,variants as old} from './independence.mjs';

const reset=old.phaseReset;
const quick={...reset,batch:true,compactFit:true,tables:true};
const curved={...quick,excitation:'complex'};
const guarded={...quick,excitation:'guarded',formation:'singleRise'};
const relative={...guarded,probeMode:'relative'};
export const variants={
  grouped:{...reset,batch:true},
  shorterFit:{...reset,batch:true,compactFit:true},
  quick,curved,
  growth:{...curved,formation:'growth'},
  support:{...curved,formation:'support'},
  clear:{...curved,formation:'clear'},
  singleRise:{...curved,formation:'singleRise'},
  highRise:{...curved,formation:'highRise'},
  riseOnly:{...quick,formation:'singleRise'},
  guardedStrike:guarded,
  movingStrike:{...guarded,probeMode:'moving'},
  sharpStrike:{...guarded,probeMode:'sharp'},
  longStrike:{...guarded,probeMode:'long'},
  relativeStrike:relative,
  verifiedStrike:{...relative,probeMode:'verified'},
  softStrike:{...relative,smooth:true},
  lowStrike:{...relative,smooth:true,tilt:0},
  lenientStrike:{...relative,tolerance:.26},
  rescueStrike:{...relative,rescue:true},
  steadyStrike:{...guarded,probeMode:'steady'},
  curvature:{...reset,excitation:'complex'},
  envelopeStep:{...reset,excitation:'amplitude'},
  phaseStep:{...reset,excitation:'phase'}
};

const banks=new Map();
function windows(rate){
  if(banks.has(rate)) return banks.get(rate);
  const list=[];
  for(let n=Math.round(.008*rate);n<=Math.round(.032*rate);n++)
    list[n]=Float64Array.from({length:n},(_,j)=>(1-Math.cos(2*Math.PI*j/(n-1)))/n);
  banks.set(rate,list);
  return list;
}

// A scrape can sweep through several pitches with little new excitation.
// Look for energy arriving in the candidate's partials relative to two
// earlier backgrounds. Work only on otherwise confirmed attack candidates.
function formation({q,memory:x,end,oldRms,rms,u,r,gain,old},rule,bank,observe){
  if(!rule || oldRms<.002 || rms>oldRms*1.8) return true;
  if(rule==='support' && (q.error<.025 || (gain && old.error<.015))) return true;
  if(rule==='clear' && q.error<.015) return true;
  const n=Math.round(Math.min(.016*r,Math.max(.008*r,1.8*q.period)));
  const w=bank[n],first=Math.round(.028*r),second=Math.round(.048*r);
  let count=0,strong=0,total=0,excess=0;
  for(let h=1;h<=Math.min(rule==='highRise'?14:9,.38*q.period);h++){
    const omega=2*Math.PI*h/q.period,c=Math.cos(omega),s=Math.sin(omega);
    let a=1,b=0,ar=0,ai=0,br=0,bi=0,cr=0,ci=0;
    for(let j=0;j<n;j++){
      const rw=w[j]*a,iw=w[j]*b,i=end-1-j;
      ar+=x[i]*rw;ai+=x[i]*iw;
      br+=x[i-first]*rw;bi+=x[i-first]*iw;
      cr+=x[i-second]*rw;ci+=x[i-second]*iw;
      const next=a*c-b*s;
      b=a*s+b*c;a=next;
    }
    const now=Math.hypot(ar,ai),prior=(Math.hypot(br,bi)+Math.hypot(cr,ci))*.5;
    if(now<.0005) continue;
    count++;
    if(now>1.6*prior) strong++;
    total+=now;
    excess+=Math.max(0,now-prior);
  }
  const pass=strong>=2 || (strong===1 && (count<3 || excess>.25*total ||
    (rule==='singleRise' && q.error<.015)));
  if(observe) observe({u,formation:{count,strong,total,excess,pass}});
  return pass;
}
// z(t), z(t-h), z(t-2h) follow a geometric progression for an exponential
// amplitude with a constant phase increment. Measure departure from that
// prediction across harmonic bins. The unknown carrier phase cancels out.
function excitation(r,mode,observe,rule,bank,probe=false){
  const step=Math.round((probe ? .006 : .008)*r),re=new Float64Array(4),im=re.slice();
  return data=>{
    const {q,replaced:v,memory:x,end,u}=data;
    if(!v) return formation(data,rule,bank,observe);
    if(!mode) return true;
    // Where the instruments beat against each other the narrow bins
    // are unreliable. Try a longer window or compare to recent motion.
    const wide=mode==='long';
    const n=Math.round(wide?Math.min(.032*r,Math.max(.012*r,2*v.relation.k*q.period)):
      Math.min(.016*r,Math.max(.008*r,1.7*q.period))),w=bank[n];
    let complex=0,amplitude=0,phase=0,lines=0,returning=0,changed=0,stable=0;
    const selected=v.relation?.staggered?v.relation.bands:null;
    for(let h=4;h<=Math.min(14,q.period*.38);h++){
      if(selected && !selected.includes(h)) continue;
      const omega=2*Math.PI*h/q.period,c=Math.cos(omega),s=Math.sin(omega);
      re.fill(0);im.fill(0);
      let a=1,b=0;
      for(let j=0;j<n;j++){
        const ca=a*w[j],cb=b*w[j];
        for(let k=0;k<4;k++){
          const z=x[end-1-j-k*step];
          re[k]+=z*ca;im[k]+=z*cb;
        }
        const next=a*c-b*s;
        b=a*s+b*c;
        a=next;
      }
      const now=Math.hypot(re[0],im[0]),before=Math.hypot(re[3],im[3]);
      if(now*h>.004 && before<.16*now) returning++;
      if(Math.min(now,before)*h<.0015) continue;
      let jump=0,level=0,turn=0;
      for(let j=1;j<=2;j++){
        const ar=re[j-1]*re[j+1]-im[j-1]*im[j+1];
        const ai=re[j-1]*im[j+1]+im[j-1]*re[j+1];
        const br=re[j]**2-im[j]**2,bi=2*re[j]*im[j];
        const left=Math.hypot(ar,ai),right=re[j]**2+im[j]**2;
        const norm=left+right+1e-14;
        jump=Math.max(jump,Math.hypot(ar-br,ai-bi)/norm);
        level=Math.max(level,Math.abs(left-right)/norm);
        turn=Math.max(turn,Math.sqrt(Math.max(0,2*(left*right-ar*br-ai*bi)))/norm);
      }
      complex+=jump;amplitude+=level;phase+=turn;
      if(jump>.4 && turn>.18 && level>.12) changed++;
      if(now>.23*before && now*h>.004) stable++;
      if(++lines===6) break;
    }
    const score=(mode==='amplitude'?amplitude:mode==='phase'?phase:complex)/Math.max(lines,1);
    const threshold=mode==='amplitude' ? .23 : mode==='phase' ? .26 : .35;
    let pass=lines>=3 && score>threshold;
    if(mode==='guarded') pass=returning>=3 || (pass && amplitude>.18*lines);
    if(probe) pass=lines>=3 && stable>=.7*lines && changed>=.6*lines &&
      score>(mode==='sharp' ? .64 : .48) && amplitude>.26*lines;
    if(mode==='relative'||mode==='steady'||mode==='verified'){
      const prior=v.roughness??score;
      v.roughness=prior+.125*(score-prior);
      pass=pass && (mode==='steady'?prior<.28:score>prior+.24);
    }
    // A hard mute can disturb phase and leave energy in the back of
    // the newest window. Require surviving lines at the next inspection.
    // The event is delivered then, with no earlier timestamp.
    if(mode==='verified'){
      const pending=v.pendingStrike!=null && u-v.pendingStrike<=.005*4*r;
      v.pendingStrike=pass && !pending?u:null;
      pass=pending && lines>=3 && stable>=.7*lines;
    }
    if(observe) observe({u,excitation:{id:v.id,key:v.key,complex,amplitude,phase,lines,score,pass,
      returning,changed,stable,probe}});
    return pass;
  };
}
export function stream(rate,config,observe){
  if(![44100,48000].includes(rate)) throw new Error('Unsupported rate');
  if(!config.excitation && !config.formation) return prior(rate,config,observe);
  const r=rate/4,bank=windows(r);
  return prior(rate,{...config,
    checkAttack:excitation(r,config.excitation,observe,config.formation,bank),
    probe:config.probeMode?excitation(r,config.probeMode,observe,null,bank,true):null},observe);
}
