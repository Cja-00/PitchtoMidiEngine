// Causal, bounded research estimators. Each instance consumes one mono stream.
import {hz,samples} from './audio.mjs';
const midi=f=>69+12*Math.log2(f/440);
const low=32,high=100;
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const parabola=(a,b,c)=>clamp(.5*(a-c)/(a-2*b+c||1),-.5,.5);

// Reuse a radix-2 FFT plan, padded on the right. All real input ends at u.
export function view(rate,ms,weight) {
  const length=samples(rate,ms),n=2**Math.ceil(Math.log2(length));
  const hann=Float64Array.from({length},(_,i)=>(1-Math.cos(2*Math.PI*i/(length-1)))/(length-1));
  const cos=Float64Array.from({length:n/2},(_,i)=>Math.cos(-2*Math.PI*i/n));
  const sin=cos.map((_,i)=>Math.sin(-2*Math.PI*i/n));
  const re=new Float64Array(n),im=re.slice(),power=cos.slice();
  const reverse=new Uint16Array(n);
  for(let i=1;i<n;i++) reverse[i]=(reverse[i>>1]>>1)|((i&1)*n/2);
  return (history,end)=>{
    re.fill(0); im.fill(0);
    for(let i=0;i<length;i++) re[reverse[i]]=hann[i]*history[end-length+i];
    for(let size=2;size<=n;size*=2){
      const half=size>>1,stride=n/size;
      for(let a=0;a<n;a+=size) for(let j=a,k=0;j<a+half;j++,k+=stride){
        const b=j+half,x=re[b]*cos[k]-im[b]*sin[k],y=im[b]*cos[k]+re[b]*sin[k];
        re[b]=re[j]-x; im[b]=im[j]-y;
        re[j]+=x; im[j]+=y;
      }
    }
    const last=Math.min(n/2-2,Math.floor(9000*n/rate));
    for(let k=0;k<=last+1;k++) power[k]=re[k]*re[k]+im[k]*im[k];
    const peaks=[];
    for(let i=1;i<=last;i++){
      const a=power[i-1],b=power[i],c=power[i+1];
      if (b<1e-8 || b<=a || b<c) continue;
      const offset=parabola(Math.log(a+1e-20),Math.log(b),Math.log(c+1e-20));
      const f=(i+offset)*rate/n;
      if(f<Math.max(48,950/ms)) continue;
      peaks.push({f,v:2*Math.sqrt(b)*weight,ms});
    }
    peaks.sort((a,b)=>b.v-a.v);
    return peaks.slice(0,32);
  };
}

function proposals(rate){
  const views=[view(rate,32,1),view(rate,16,.6),view(rate,8,.3)];
  const vote=new Float64Array(high+1),mom=vote.slice(),den=vote.slice();
  return (history,end)=>{
    const peaks=views.flatMap(v=>v(history,end));
    vote.fill(0);mom.fill(0);den.fill(0);
    let energy=0;
    for(const {f,v,ms} of peaks){
      energy+=v*v;
      for(let h=1;h<=12;h++){
        const freq=f/h;
        if(freq<hz(low-.5)) break;
        const key=midi(freq),k=Math.round(key);
        if(k>high) continue;
        const w=v/h,precision=w*Math.min(1,(f*ms/18000)**2);
        vote[k]+=w; mom[k]+=precision*key; den[k]+=precision;
      }
    }
    const raw=[];
    for(let k=low;k<=high;k++) if(vote[k]>0) raw.push({pitch:mom[k]/den[k],vote:vote[k]});
    raw.sort((a,b)=>b.vote-a.vote);
    // Suppress duplicate adjacent quantization bins without merging a semitone.
    const list=[];
    for(const q of raw){
      if(list.some(p=>Math.abs(q.pitch-p.pitch)<.65)) continue;
      list.push(q);
      if(list.length===32) break;
    }
    const norm=Math.max(.010,Math.sqrt(energy));
    for(const q of list){
      const f=hz(q.pitch),used=new Map();
      let dot=0,present=0,total=0,mask=0;
      for(let h=1;h<=12 && h*f<9000;h++) total+=1.45/(h*h);
      for(let i=0;i<peaks.length;i++){
        const p=peaks[i],h=Math.round(p.f/f);
        if(h<1||h>12) continue;
        const d=(p.f-h*f)/Math.min(.45*f,Math.max(370/p.ms,.018*h*f));
        if(Math.abs(d)>=1) continue;
        const w=(p.ms===32?1:p.ms===16?.6:.3)*(1-d*d)/h;
        const index=p.ms*16+h,prior=used.get(index);
        if(!prior || prior.w*peaks[prior.i].v<w*p.v) used.set(index,{i,w,h});
      }
      const column=[...used.values()];
      let moment=0,precision=0;
      for(const {i,w,h} of column){
        dot+=w*peaks[i].v; present+=w*w; mask|=1<<(h-1);
        const p=peaks[i],importance=w*p.v*(p.ms*h)**2;
        moment+=importance*p.f/h;
        precision+=importance;
      }
      if(precision>0) q.pitch=clamp(midi(moment/precision),q.pitch-.6,q.pitch+.6);
      // Missing harmonics supply a diagonal penalty, unique to each column.
      const divisor=Math.sqrt(.7*present+.3*total);
      for(const p of column) p.w/=divisor;
      const quality=(mask&(mask>>1))?1:mask&1?.85:.4;
      Object.assign(q,{column,quality,dot:dot/divisor,norm2:present/(divisor*divisor),
        direct:quality*dot/(divisor*norm),mask});
    }
    list.sort((a,b)=>b.direct-a.direct);
    const refined=[];
    for(const q of list) if(q.direct>0 && !refined.some(r=>Math.abs(r.pitch-q.pitch)<.75))
      refined.push(q);
    return {peaks,list:refined,norm};
  };
}

// YIN-style cumulative mean normalized difference. A symmetric causal FIR
// precedes 4:1 decimation. Include its full history and group delay in timing.
function period(rate){
  const r=rate/4, last=Math.ceil(r/hz(35.5)), first=Math.floor(r/hz(high));
  const taps=Float64Array.from({length:33},(_,i)=>{
    const x=i-16;
    return (x?Math.sin(.18*Math.PI*x)/(Math.PI*x):.18)*(.5-.5*Math.cos(Math.PI*i/16));
  });
  const frame=new Float64Array(2*last+2),d=new Float64Array(last+2);
  return (history,end)=>{
    let energy=0;
    for(let i=0;i<frame.length;i++){
      let y=0;
      const a=end-1-4*i;
      for(let j=0;j<33;j++) y+=history[a-j]*taps[j];
      frame[i]=y;energy+=y*y;
    }
    const level=Math.sqrt(energy/frame.length);
    if(level<.0005) return {list:[],norm:level};
    let sum=0,best=first;
    d[0]=1;
    for(let k=1;k<=last+1;k++){
      let delta=0;
      for(let i=0;i<last;i++) delta+=(frame[i]-frame[i+k])**2;
      sum+=delta;
      d[k]=sum?k*delta/sum:1;
      if(k>first && d[k-1]<=d[k] && d[k-1]<d[k-2]){
        if(d[k-1]<d[best]) best=k-1;
        if(d[k-1]<.15){best=k-1;break;}
      }
    }
    const lag=best+parabola(d[best-1],d[best],d[best+1]);
    const pitch=midi(r/lag),direct=Math.max(0,1-d[best])*Math.min(1,level/.006);
    return {norm:level,list:pitch>high+.5?[]:[{pitch,direct,dot:level}]};
  };
}

export function analyzer(rate,mono=false){
  const measure=mono?period(rate):proposals(rate);
  // Mirrored ring supports contiguous access without seeing a later block sample.
  const size=2048,history=new Float64Array(2*size);
  let pos=0,index=1,next=samples(rate,2),at=0;
  return (block,start,accept)=>{
    if(start!==at) throw new Error('Discontinuity requires a fresh analyzer');
    for(let j=0;j<block.length;j++){
      history[pos]=history[pos+size]=block[j];
      pos=(pos+1)%size;
      if(++at===next){
        const frame=measure(history,pos+size);
        frame.u=at-1;
        accept(frame);
        next=samples(rate,2*++index);
      }
    }
  };
}

export function shortlist(frame,held){
  if(!held.length || frame.list.length<=16) return frame.list.slice(0,16);
  const selected=[];
  for(const v of held){
    const c=frame.list.find(q=>Math.abs(q.pitch-v.pitch)<.6);
    if(c && !selected.includes(c)) selected.push(c);
  }
  for(const q of frame.list){
    if(selected.length===16) break;
    if(!selected.includes(q)) selected.push(q);
  }
  return selected;
}

export function fit(frame,method,held=[]){
  const list=shortlist(frame,held);
  if(!list.length) return [];
  if(method==='M'||method==='A') return list.map(q=>({pitch:q.pitch,support:q.direct,level:q.dot}));
  if(method!=='B' && method!=='C') throw new Error('Unknown fit');
  const residual=frame.peaks.map(p=>p.v),amp=new Float64Array(list.length);
  const dot=q=>{
    let x=0;
    for(const p of q.column) x+=residual[p.i]*p.w;
    return x;
  };
  if(method==='B'){
    for(let j=0;j<6;j++){
      let best=-1,score=0,value=0;
      for(let i=0;i<list.length;i++) if(!amp[i]){
        const q=list[i],x=dot(q);
        if(x*q.quality>score){best=i;score=x*q.quality;value=x;}
      }
      if(best<0) break;
      amp[best]=value;
      for(const {i,w} of list[best].column) residual[i]=Math.max(0,residual[i]-.9*w*value);
    }
  }else{
    // Four nonnegative coordinate sweeps, L1 penalty and optional held prior.
    const prior=list.map(q=>held.find(v=>Math.abs(v.pitch-q.pitch)<.55)?.level);
    for(let step=0;step<4;step++) for(let j=0;j<list.length;j++){
      const q=list[j],lambda=prior[j]==null?0:.04;
      const updated=Math.max(0,(dot(q)+q.norm2*amp[j]-.02*frame.norm+lambda*(prior[j]??0))/(1+lambda));
      const change=updated-amp[j];
      for(const p of q.column) residual[p.i]-=change*p.w;
      amp[j]=updated;
    }
  }
  return list.map((q,i)=>({pitch:q.pitch,level:amp[i],support:amp[i]*q.quality/frame.norm}));
}
