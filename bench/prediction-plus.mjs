// Separate test of resolving two non-coincident harmonic series at a common attack.
// No constrained guitar tuning, expected note or playing mode enters this stream.
import {samples,hz} from './audio.mjs';
import {view} from './evidence.mjs';
import {continuation,configurations} from './continuation.mjs';

const control=configurations.guardedDelay;
const settled={...control,loss:true,settle:80};
const refined={...settled,independent:true,fractional:true};
const combined={...refined,dual:true,fundamentalLock:true};
export const variants={
  settled,
  refined,
  combined,
  softCombined:{...combined,tilt:.5},
  aligned:{...control,align:true},
  softAligned:{...control,tilt:.5,align:true},
  loss:{...control,loss:true},
  softLoss:{...control,tilt:.5,loss:true},
  split:{...control,dual:true},
  fractional:{...control,fractional:true},
  independent:{...control,independent:true},
  precise:{...control,independent:true,fractional:true},
  locked:{...control,dual:true,fundamentalLock:true},
  softer:{...control,tilt:.5},
  softStrict:{...control,tilt:.5,tolerance:.07},
  softConfirm:{...control,tilt:.5,confirm:3},
  softIndependent:{...control,tilt:.5,independent:true},
  smooth:{...control,smooth:true},
  richer:{...control,partialsMin:3},
  strict:{...control,tolerance:.07},
  lighter:{...control,tolerance:.21}
};

function pairDetector(r){
  const spectrum=view(r,24,1),width=samples(r,24);
  const window=Float64Array.from({length:width},(_,i)=>(1-Math.cos(2*Math.PI*i/(width-1)))/(width-1));
  let last=null;
  function candidates(peaks){
    const found=[];
    for(const root of peaks.slice(0,8)){
      if(root.f<63 || root.v<.15*peaks[0].v) continue;
      // Require independent fundamental support. Do not use missing-fundamental
      // guesses to disambiguate two voices that share an onset.
      const series=[];
      let sum=0,moment=0;
      for(let h=1;h<=10;h++){
        const p=peaks.find(p=>Math.abs(p.f-root.f*h)<Math.max(13,.023*root.f*h));
        if(!p || p.v<.04*peaks[0].v) continue;
        series.push({h,p});
        const weight=p.v*h;
        sum+=weight;
        moment+=weight*p.f/h;
      }
      // Two neighbours can hide the second and third partials in one lobe.
      if(series.length>=3 && series[1].h<=4) found.push({f:moment/sum,series});
    }
    return found;
  }
  function project(x,end,q,other){
    const shape=new Float64Array(128);
    let energy=0;
    for(const {h,p} of q.series){
      if(other.series.some(v=>v.p===p)) continue;
      const omega=2*Math.PI*q.f*h/r;
      let re=0,im=0;
      for(let i=0;i<width;i++){
        const v=window[i]*x[end-1-i];
        re+=v*Math.cos(i*omega);
        im+=v*Math.sin(i*omega);
      }
      for(let j=0;j<shape.length;j++){
        const phase=j*2*Math.PI*h/shape.length;
        shape[j]+=2*(re*Math.cos(phase)-im*Math.sin(phase));
      }
      energy+=2*(re*re+im*im);
    }
    return {shape,level:Math.sqrt(energy),pitch:69+12*Math.log2(q.f/440)};
  }
  return (x,end,rate,u)=>{
    const peaks=spectrum(x,end),list=candidates(peaks);
    let pair=null,best=0;
    const total=peaks.reduce((v,p)=>v+p.v*p.v,0);
    for(let i=0;i<list.length;i++) for(let j=i+1;j<list.length;j++){
      const a=list[i],b=list[j];
      const ratio=Math.max(a.f,b.f)/Math.min(a.f,b.f);
      if(Math.abs(ratio-Math.round(ratio))<.04*ratio) continue;
      const unique=(v,w)=>v.series.filter(o=>!w.series.some(t=>t.p===o.p));
      if(unique(a,b).length<3 || unique(b,a).length<3) continue;
      const covered=new Set([...a.series,...b.series].map(o=>o.p));
      const fraction=[...covered].reduce((v,p)=>v+p.v*p.v,0)/total;
      if(fraction>.8 && fraction>best){
        best=fraction;
        pair=[a,b].sort((a,b)=>a.f-b.f);
      }
    }
    const prior=last;
    last=pair?{pair,u}:null;
    if(!pair || !prior || u-prior.u>samples(rate*4,3) ||
       pair.some((a,i)=>Math.abs(Math.log2(a.f/prior.pair[i].f))*1200>35)) return null;
    return [project(x,end,pair[0],pair[1]),project(x,end,pair[1],pair[0])];
  };
}
// A phase increment belongs to the same carrier at both endpoints. Compensate
// changes in projection frequency at the window centre before differencing.
function lockDetector(rate){
  const n=samples(rate,24);
  const window=Float64Array.from({length:n},(_,i)=>(1-Math.cos(2*Math.PI*i/(n-1)))/(n-1));
  return (v,x,end,step)=>{
    const omega=2*Math.PI*hz(v.pitch)/rate;
    let a=0,b=0;
    for(let i=0;i<n;i++){
      const z=window[i]*x[end-1-i];
      a+=z*Math.cos(omega*i);
      b+=z*Math.sin(omega*i);
    }
    const phase=Math.atan2(b,a)-omega*(n-1)/2;
    const amp=Math.hypot(a,b);
    v.initial??=Math.max(1e-8,amp);
    const diff=phase-(v.previous??(phase-omega*step))-omega*step;
    const deviation=Math.atan2(Math.sin(diff),Math.cos(diff));
    const delta=12*Math.log2(Math.max(.8,1+deviation/(omega*step)));
    v.previous=phase;
    return {gain:amp/v.initial,delta:Math.min(.06,Math.max(-.06,.28*delta))};
  };
}
export function stream(rate,config,observe){
  return continuation(rate,config.dual?{...config,split:pairDetector(rate/4),
    lock:config.fundamentalLock?lockDetector(rate/4):null}:config,observe);
}
