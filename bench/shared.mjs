// Phase 4. Compare subsets of the same cycle when two roots may share a grid.
import {hz} from './audio.mjs';
const size=128;
const cos=Float64Array.from({length:size},(_,i)=>Math.cos(i*2*Math.PI/size));
const sin=cos.map((_,i)=>Math.sin(i*2*Math.PI/size));
function spectrum(x,n){
  const bins=[null];
  for(let h=1;h<=n;h++){
    let re=0,im=0;
    for(let i=0;i<size;i++){
      re+=x[i]*cos[(i*h)&127];
      im+=x[i]*sin[(i*h)&127];
    }
    re*=2/size;im*=2/size;
    bins.push({re,im,a:Math.hypot(re,im)*h**.85});
  }
  return bins;
}
function evaluate(b,k,peak){
  let low=0,distinct=0,run=0,chain=0,excess=0,overlap=0;
  let dev=0,flanks=0,logs=0,squares=0;
  for(let h=1;h<b.length-1;h++){
    const amp=b[h].a;
    if(h%k!==0){
      if(amp>peak*.08) low++;
      continue;
    }
    const l=b[h-1].a,r=b[h+1].a,ref=(l+r)*.5;
    // Reject isolated outliers. Several consecutive members on the
    // proposed upper grid must stand above both adjacent lower partials.
    if(amp>Math.max(.048*peak,2.4*Math.max(l,r))){
      distinct++;
      run++;
      chain=Math.max(chain,run);
      excess+=(amp-ref)/peak;
    }else run=0;
    if(Math.min(l,r)>.09*peak && Math.max(l,r)<2*Math.min(l,r)){
      overlap++;
      dev+=Math.abs(amp-ref)/peak;
      flanks+=Math.abs(l-r)/peak;
      const z=Math.log((amp+.01*peak)/(ref+.01*peak));
      logs+=z;squares+=z*z;
    }
  }
  const spread=overlap?Math.sqrt(Math.max(0,squares/overlap-(logs/overlap)**2)):0;
  // Fit only the bins the proposed second source cannot explain. A
  // nearly power-law slope here makes interpolation between them credible.
  let n=0,x=0,y=0,xx=0,xy=0,yy=0;
  for(let h=1;h<b.length;h++) if(h%k && b[h].a>.05*peak){
    const t=Math.log(h),z=Math.log(b[h].a);
    n++;x+=t;y+=z;xx+=t*t;xy+=t*z;yy+=z*z;
  }
  const slope=(n*xy-x*y)/Math.max(1e-9,n*xx-x*x);
  const scatter=n<4?null:Math.sqrt(Math.max(0,(yy-y*y/n-slope*(xy-x*y/n))/n));
  const extension=b.slice(1).some((v,j)=>j>2 && (j+1)%k===0 && v.a>.07*peak &&
    b[j].a<.04*peak && (b[j+2]?.a??0)<.04*peak);
  return {k,low,distinct,chain,excess,overlap,spread,scatter,extension,
    irregularity:(dev-flanks)/Math.max(1,overlap)};
}
function allocate(x,b,k){
  const upper=new Float64Array(size),lower=x.slice();
  for(let j=1;j*k<b.length-1;j++){
    const h=k*j,p=b[h],floor=.5*(b[h-1].a+b[h+1].a);
    const excess=Math.max(0,1-floor/Math.max(1e-10,p.a));
    for(let i=0;i<size;i++){
      upper[i]+=excess*(p.re*cos[(j*i)&127]+p.im*sin[(j*i)&127]);
    }
  }
  let p=0,q=0;
  for(let i=0;i<size;i++){
    lower[i]-=upper[(k*i)&127];
    p+=lower[i]**2;
    q+=upper[i]**2;
  }
  return {lower,upper,rootLevel:Math.sqrt(p/size),upperLevel:Math.sqrt(q/size)};
}
export function separateSeries({pitch,rate,shape,u},mode,observe,proposal){
  const n=Math.min(48,Math.floor(.38*rate/hz(pitch)));
  if(n<10) return null;
  const bins=spectrum(shape,n);
  const peak=Math.max(...bins.slice(1).map(v=>v.a));
  if(peak<1e-6) return null;
  const candidates=[2,3].map(k=>evaluate(bins,k,peak));
  const accepted=candidates.filter(q=>{
    if(q.low<3) return false;
    if(mode==='envelope') return q.overlap>=3 && q.irregularity>.15;
    if(mode==='chain') return q.chain>=3;
    if(mode==='contrast') return q.chain>=3 && q.overlap>=2 && q.irregularity>.035;
    if(mode==='variation') return q.overlap>=3 && q.spread>.115 && q.irregularity>.04;
    if(mode==='fitted'){
      if(q.chain>=3 && (q.extension || q.overlap<3 || q.spread>.115)) return true;
      return q.scatter!==null && q.scatter<.12 && q.overlap>=3 && q.spread>.115 && q.irregularity>.035;
    }
    if(mode==='joint') {
      // A uniform gain on all even or third partials can be a single string.
      // Accept a separate sequence of peaks, or variable deviations from a
      // smooth local envelope. Quarantine uniform interleaved levels.
      if(q.overlap>=3 && q.spread<=.115 && q.chain>=3) return false;
      return q.chain>=3 || (q.overlap>=3 && q.spread>.115 && q.irregularity>.04);
    }
    throw new Error('Unknown series comparison');
  });
  accepted.sort((a,b)=>b.excess+b.irregularity-a.excess-a.irregularity);
  const k=accepted[0]?.k??proposal;
  if(observe) observe({u,pitch,candidates,k,scaled:bins.slice(1).map(b=>b.a/peak)});
  if(!k) return null;
  const {lower,upper,rootLevel,upperLevel}=allocate(shape,bins,k);
  if(upperLevel<.001 || rootLevel<.001) return null;
  const bands=[];
  for(let h=k;h<bins.length-1;h+=k){
    if(bins[h].a>Math.max(.045*peak,3*Math.max(bins[h-1].a,bins[h+1].a))) bands.push(h/k);
  }
  return [{pitch,level:rootLevel,shape:lower},
    {pitch:pitch+12*Math.log2(k),level:upperLevel,shape:upper,relation:{k,bands}}];
}
