import {hz,samples,random} from './audio.mjs';
import {mix} from './stems.mjs';
import {digest} from './inspection.mjs';
import {draw} from './synthetic.mjs';

export function* stress(rate){
  const s=t=>samples(rate,t);
  const make=(id,slice,notes,ms=1450)=>({slice,audio:new Float64Array(s(ms)),
    ref:{id,rate,notes,frames:s(ms),split:'synthetic'}});
  const note=(id,key,on,off)=>({id,key,on:s(on),off:s(off)});
  // Compute the mix gains once on the full bass. Subtract only its first partial.
  const parent=[36,48,55].map((key,i)=>{
    const audio=new Float64Array(s(1550)),n=note('p',key,100,1500);
    draw(audio,rate,n,{seed:[419,429,439][i]});
    return {key,on:n.on,rate,audio,split:'dev',session:'stress',performance:'new-'+i,sha256:digest(audio)};
  });
  const fundamental=new Float64Array(s(1550));
  draw(fundamental,rate,note('p',36,100,1500),{seed:419,harmonics:1});
  for(const c of mix(parent)) for(const [tag,scale] of [['full',1],['weak',10**(-24/20)],['absent',0]]){
    const audio=c.audio.slice(),b=c.ref.notes[0];
    for(let j=b.on;j<b.off;j++)
      audio[j]-=(1-scale)*b.gain*fundamental[j-b.on+s(100)]*Math.min(1,(b.off-j)/s(5));
    yield {audio,slice:tag,ref:{...c.ref,split:'synthetic',id:c.ref.id.replace('M01_dev',tag),scale}};
  }
  // A single ringing string changes harmonic balance, plus a paired delay,
  // gain or pitch perturbation. No second source in any negative.
  for(const key of [36,43,50,57]) for(const kind of ['tone','toneDown','swell','vibrato','click','beat']){
    const n=note('root',key,100,1200);
    const c=make(kind+'-'+key,'changes',[n]);
    const move=kind==='vibrato'?t=>.18*Math.sin(2*Math.PI*t*5):null;
    draw(c.audio,rate,n,{seed:key+309,ramp:kind==='tone',move});
    if(kind==='click'){
      const rng=random(714+key);
      for(let j=0;j<s(6);j++) c.audio[s(505)+j]+=.08*(rng()-.5)*Math.exp(-j/s(1));
    }
    const f=hz(key);
    for(let i=n.on;i<n.off;i++){
      const t=(i-n.on)/rate;
      const x=Math.max(0,Math.min(1,(t-.4)/.012,(.72-t)/.012));
      if(kind==='swell') c.audio[i]*=1+1.5*x;
      if(kind==='beat') c.audio[i]+=.035*Math.sin(2*Math.PI*(2*f+1.3)*t)*
        Math.min(1,t/.005,(n.off-i)/s(10))*Math.exp(-t/.7);
      if(kind==='toneDown') c.audio[i]*=1-.75*x;
    }
    yield c;
  }
  for(const bass of [36,43,50]) for(const gap of [7,12,19]) for(const cents of [-10,10]){
    const a=note('root',bass,100,1220),b=note('entry',bass+gap+cents/100,540,950);
    const c=make('offset-'+[bass,gap,cents].join('_'),'detuned',[a,b]);
    draw(c.audio,rate,a,{seed:501+bass});
    draw(c.audio,rate,b,{seed:731+gap,level:.032});
    yield c;
  }
  for(const gap of [60,80,100,125]) for(const level of [.025,.08]){
    const a=note('root',36,100,1250),notes=[a,...Array.from({length:5},(_,i)=>
      note('pick'+i,55,300+i*gap,300+(i+1)*gap-8))];
    const c=make('repick-'+gap+'-'+level,'repicks',notes);
    for(const [i,n] of notes.entries()) draw(c.audio,rate,n,{seed:633+i,level:i?level:.1});
    yield c;
  }
  for(const gain of [-18,-9,0,6]) for(const key of [36,67,86,91,96]){
    const n=note('held',key,100,550);
    const c=make('gain-'+key+'-'+gain,'gain',[n],750);
    draw(c.audio,rate,n,{level:.08*10**(gain/20),seed:95+key});
    yield c;
  }
}
