import {stream as previous,variants as old} from './prediction-plus.mjs';
import {separateSeries} from './shared.mjs';
import {hz} from './audio.mjs';

const control=old.softCombined;
const chain={...control,series:'chain'};
const upper={...control,repick:'rotate',retest:'upper'};
const flux={...upper,retest:'flux'};
const joined={...flux,series:'fitted'};
const period={...flux,retest:'period'};
const candidate={...period,series:'fitted',shortLock:12,gate:'light'};
const unique={...candidate,exclusive:true};
const shield={...unique,mains:true};
export const variants={
  reference:control,
  envelope:{...control,series:'envelope'},
  chain,
  variation:{...control,series:'variation'},
  joint:{...control,series:'joint'},
  fitted:{...control,series:'fitted'},
  upper,flux,
  treble:{...flux,retest:'treble'},
  stable:{...control,gate:'stable'},
  texture:{...control,gate:'texture'},
  sparse:{...control,gate:'sparse'},
  short:{...control,gate:'short'},
  selective:{...control,gate:'selective'},
  joined,
  clean:{...joined,gate:'selective'},
  compact:{...joined,gate:'short'},
  high:{...control,shortLock:12},
  period,
  light:{...control,gate:'light'},
  candidate,
  cautious:{...candidate,repick:null,retest:null},
  ungated:{...candidate,gate:'sparse'},
  unique,
  protectedEntry:{...unique,gate:'isolated'},
  shield,
  lineRelease:{...unique,mains:'release'},
  threeLine:{...unique,mains:'three'},
  noBlock:{...control,echo:false},
  rotate:{...control,repick:'rotate'},
  restore:{...control,repick:'restore'},
  contrast:{...control,series:'contrast'}
};
function highEnergy(x,end,n){
  let e=0;
  for(let i=end-n;i<end;i++) e+=(x[i]-2*x[i-1]+x[i-2])**2;
  return e;
}
export function rearm({v,voices,memory,end,r},mode){
  if(!voices.some(a=>a.pitch<v.pitch-2)) return false;
  if(mode==='upper') return true;
  const lowest=Math.min(...voices.map(a=>a.pitch));
  const n=mode==='period'?Math.round(r*Math.ceil(.008*hz(lowest))/hz(lowest)):Math.round(r*.012);
  const recent=highEnergy(memory,end,n);
  const prior=Math.min(highEnergy(memory,end-n,n),highEnergy(memory,end-2*n,n));
  return recent>prior*(mode==='flux'?1.25:1.75);
}
function accept({q,residual:x,width,r,n,amps,voices},gate){
  const firstTest=gate==='stable'||gate==='texture';
  if(q.pitch<(firstTest?36:35.5) && n<3) return false;
  if(!firstTest && voices.length && q.pitch<52){
    // A high partial of a stiff string can leave a periodic residual
    // with almost no energy in the lower members of the proposed series.
    const power=a=>a.reduce((s,v)=>s+v*v,0);
    if(power(amps.slice(0,4))<.16*power(amps)) return false;
  }
  if(gate==='sparse' || (!firstTest && gate!=='short' && gate!=='selective' && q.pitch<50)) return true;
  if(gate==='isolated' && voices.length && voices.every(a=>Math.abs(a.pitch-q.pitch)>3)) return true;
  // Validate the fitted fractional period over a longer trailing window.
  // A stronger first difference exposes noise masked by bass energy.
  const tilt=firstTest?(gate==='texture'?.93:.5):.88;
  let dot=0,norm=0;
  const t=Math.floor(q.period),f=q.period-t;
  const extend=firstTest || (gate!=='short' && q.pitch>=50);
  const len=Math.min(width-2-t,Math.round((extend?.012:.008)*r));
  for(let j=width-1;j>=width-len;j--){
    const i=j-t;
    const a=x[j]-tilt*x[j-1];
    const b=(1-f)*(x[i]-tilt*x[i-1])+f*(x[i-1]-tilt*x[i-2]);
    dot+=a*b;
    norm+=a*a+b*b;
  }
  return 2*dot>(firstTest?.91:.84)*norm;
}
// Detect a return to steady mains interference. The
// projection is on the mixed input and is never subtracted from its audio.
function lineDetector(rate,mode){
  const templates=[50,60].map(f=>{
    const n=Math.round(2*rate/f);
    const harmonics=mode==='three'?[1,2,3]:[1,2];
    const basis=harmonics.flatMap(h=>[Math.cos,Math.sin].map(fn=>
      Float64Array.from({length:n},(_,i)=>fn(2*Math.PI*h*f*i/rate))));
    return {n,basis,f};
  });
  let prior=0,known=0;
  return (x,end,rms)=>{
    if(rms<.001){known=prior=0;return null;}
    let line=0,level=0;
    for(const {n,basis,f} of templates){
      let energy=0;
      for(let i=0;i<n;i++) energy+=x[end-n+i]**2;
      const a=basis.map(b=>{
        let dot=0;
        for(let i=0;i<n;i++) dot+=x[end-n+i]*b[i];
        return 2*dot/n;
      });
      // The first two components are required. Verify the reconstruction
      // since a rounded two-cycle window is not exactly orthogonal.
      if(Math.min(a[0]**2+a[1]**2,a[2]**2+a[3]**2)<.04*energy/n) continue;
      let error=0;
      for(let i=0;i<n;i++){
        let d=x[end-n+i];
        for(let j=0;j<basis.length;j++) d-=a[j]*basis[j][i];
        error+=d*d;
      }
      if(error<.003*energy){line=f;level=Math.sqrt(energy/n);break;}
    }
    const only=line!==0 && line===prior;
    if(only && mode!=='release') known=level;
    prior=line;
    return {only,known,line};
  };
}
export function stream(rate,config,observe){
  if(config.mains) config={...config,line:lineDetector(rate/4,config.mains)};
  if(config.retest) config={...config,rearm:data=>rearm(data,config.retest)};
  if(config.gate) config={...config,accept:data=>accept(data,config.gate)};
  if(!config.series) return previous(rate,config,observe);
  return previous(rate,{...config,separate:data=>separateSeries(data,config.series,
    observe?e=>observe({series:e,u:data.u}):null)},observe);
}
