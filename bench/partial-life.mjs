// Track partials on the actual mixture in parallel with the subtracted
// signal. Select only where a new upper partial rose above its earlier
// neighbourhood. These bins can outlast the accuracy of bass extrapolation.
const tau=2*Math.PI;
const bins=16;
export function partialLife(r){
  const width=Math.ceil(.035*r);
  const weights=new Float64Array(width);
  const pre=new Float64Array(bins),start=pre.slice();
  const history=Array.from({length:8},()=>pre.slice());
  let born=-1,n=0,age=0,absent=0,sinceFall=Infinity;
  const measure=(x,end,omega,out)=>{
    const limit=Math.min(bins,Math.floor(.38*tau/omega));
    for(let h=0;h<limit;h++){
      const c=Math.cos((h+1)*omega),s=Math.sin((h+1)*omega);
      let a=1,b=0,re=0,im=0;
      for(let i=0;i<n;i++){
        const v=weights[i]*x[end-1-i];
        re+=a*v;im+=b*v;
        const t=a*c-b*s;b=a*s+b*c;a=t;
      }
      out[h]=Math.hypot(re,im);
    }
    return limit;
  };
  return (x,end,voice,omega,period,follow)=>{
    if(voice.born!==born){
      n=Math.min(width,Math.round(Math.max(.016*r,2.12*period)));
      for(let j=0;j<n;j++) weights[j]=(1-Math.cos(tau*j/(n-1)))/(n-1);
      pre.fill(0);start.fill(0);
      measure(x,end-Math.round(.044*r),omega,pre);
      born=voice.born;age=absent=0;sinceFall=Infinity;
    }
    const now=history[age%8],old=history[(age+3)%8];
    const limit=measure(x,end,follow??omega,now);
    let lines=0,down=0,alive=0,falls=0,relative=0;
    for(let j=0;j<limit;j++){
      if(age<7) start[j]=Math.max(start[j],now[j]);
      if(start[j]<Math.max(.00013,2.35*pre[j])) continue;
      lines++;
      if(now[j]<Math.max(1.28*pre[j],.17*start[j])) down++;
      if(now[j]>Math.max(1.65*pre[j],.21*start[j])) alive++;
      if(age>=5 && now[j]<.45*old[j]) falls++;
      relative+=Math.min(1,now[j]/start[j]);
    }
    relative/=Math.max(1,lines);
    if(age>=8 && lines>=3 && down>=.65*lines && relative<.35) absent++;
    else absent=0;
    if(age>=7 && lines>=3 && falls>=.60*lines) sinceFall=0;
    else sinceFall++;
    age++;
    return {lines,down,alive,falls,relative,absent,recentFall:sinceFall<=3};
  };
}
