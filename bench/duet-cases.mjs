// Counterfactual groups. Every action starts from the same samples of two
// decaying notes. Ground truth and the separated components are offline only.
import {random,hz,samples} from './audio.mjs';

export function ring(rate,length,n,rng,gain,position,stiff){
  const audio=new Float64Array(length);
  for(let h=1;h<=26;h++){
    const f=hz(n.key)*h*Math.sqrt(1+stiff*h*h);
    if(f>2880) break;
    const omega=2*Math.PI*f/rate,phase=rng()*2*Math.PI;
    const a=gain*Math.sin(Math.PI*position*h)/h**1.05;
    const loss=(1.05+rng()*.64+h*.059)/rate,beat=(rng()-.5)*.00044;
    for(let i=n.on;i<n.off;i++){
      const age=i-n.on,z=omega*age+phase;
      const env=Math.min(1,age/(.003*rate),(n.off-i)/(.007*rate));
      audio[i]+=a*env*Math.exp(-loss*age)*(Math.sin(z)+.04*Math.sin(z+beat*age));
    }
  }
  return audio;
}
// A separate screen with new phases. Longer rings probe the finite
// lifetime of the model. Neighbours test the optional close-pitch guard.
export function* sustains(rate){
  const s=t=>samples(rate,t);
  for(const root of [48,55,60]) for(const delay of [66,104,150]) for(const db of [-3,-12]){
    const seed=780922+61*root+delay-db;
    const frames=s(600),on=s(42)+seed%94;
    const bass={id:'bass',key:root,on,off:s(483)};
    const parent=ring(rate,frames,bass,random(seed),.06,.213,.00004);
    for(const gap of [0,1,2]){
      const notes=[bass],audio=parent.slice();
      const group='close_'+[root,delay,db].join('_');
      const slice=['single','semitone','tone'][gap];
      if(gap){
        const next={id:'upper',key:root+gap,on:on+s(delay),off:s(342)};
        const extra=ring(rate,frames,next,random(seed+13),.06*10**(db/20),.16,.000024);
        notes.push(next);
        for(let j=next.on;j<next.off;j++) audio[j]+=extra[j];
      }
      yield {slice,audio,ref:{slice,group,rate,frames,notes,split:'synthetic',id:slice+'_'+group}};
    }
  }
  for(const root of [36,43,49]) for(const gap of [12,19]) for(const db of [-9,-18]){
    const seed=608104+root+gap*7+db,group=[root,gap,db].join('_');
    const frames=s(2450),change=s(1630)+seed%127;
    const bass={id:'bass',key:root,on:s(51),off:s(2220)};
    const upper={id:'upper',key:root+gap+.05,on:s(224),off:s(1980)};
    const stretch=2.25;
    // Slow down the envelope only, leaving the oscillators at pitch.
    const long=(n,seed,amp,p,b)=>{
      const z=ring(rate,frames,n,random(seed),amp,p,b);
      for(let j=n.on;j<n.off;j++) z[j]*=Math.exp((j-n.on)/rate*(1-1/stretch)*1.45);
      return z;
    };
    const parent=long(bass,seed,.068,.179,.000059);
    const gain=.068*10**(db/20);
    const extra=long(upper,seed+642,gain,.123,.000026);
    for(const slice of ['longRing','lateMute','latePick','lateBass']){
      const notes=[{...bass},{...upper}],audio=new Float64Array(frames);
      const lower=slice==='lateBass';
      if(slice!=='longRing') notes[lower?0:1].off=change+s(8);
      let added=null;
      if(slice==='latePick'){
        const n={id:'next',key:upper.key,on:change,off:upper.off};
        added=long(n,seed+88,gain*.64,.123,.000026);
        notes.push(n);
      }
      for(let j=0;j<frames;j++){
        const k=slice==='longRing'?1:Math.min(1,Math.max(0,1-(j-change)/s(8)));
        audio[j]=parent[j]*(lower?k:1)+extra[j]*(lower?1:k)+(added?added[j]:0);
      }
      yield {slice,audio,ref:{slice,group,change,rate,frames,notes,split:'synthetic',id:slice+'_'+group}};
    }
  }
}

// All siblings share the lower re-pick. Vary the next action to catch
// models which unconditionally release the upper shortly after that pick.
export function* rebuilds(rate){
  const s=t=>samples(rate,t),frames=s(1070);
  for(const root of [36,41,47]) for(const interval of [7,12,19]) for(const db of [-10,-17]){
    const seed=462917+root*123+interval*9-db,rng=random(seed);
    const group=[root,interval,db].join('_');
    const on=s(354+92*rng()),change=on+s(95+156*rng());
    const bass={id:'bass',key:root,on:s(42)+seed%199,off:on+s(9)};
    const upper={id:'upper',key:root+interval+.13*(rng()-.5),on:s(185+42*rng()),off:s(882)};
    const next={id:'next',key:root,on,off:s(954)};
    const b=.000045+.00004*rng(),p=.14+.07*rng(),amp=.072*10**(db/20);
    const original=ring(rate,frames,bass,rng,.072,p,b);
    const second=ring(rate,frames,next,rng,.051,p,b);
    const top=ring(rate,frames,upper,rng,amp,.161,.000032);
    for(const slice of ['carry','stopHigh','stopLow','liftHigh','pickHigh']){
      const notes=[bass,{...upper},{...next}],audio=new Float64Array(frames);
      if(slice==='stopHigh'||slice==='pickHigh') notes[1].off=change+s(8);
      if(slice==='stopLow') notes[2].off=change+s(8);
      let pick;
      if(slice==='pickHigh'){
        const fresh={...upper,id:'secondUpper',on:change};
        notes.push(fresh);
        pick=ring(rate,frames,fresh,rng,.65*amp,.161,.000032);
      }
      for(let j=0;j<frames;j++){
        const t=Math.max(0,j-change),fade=Math.max(0,1-t/s(8));
        const dip=1-.7*Math.min(1,t/s(16),Math.max(0,(s(94)-t)/s(52)));
        const gain=slice==='stopHigh'||pick?fade:slice==='liftHigh'?dip:1;
        audio[j]=original[j]+second[j]*(slice==='stopLow'?fade:1)+gain*top[j]+(pick?pick[j]:0);
      }
      yield {audio,slice,ref:{slice,group,seed,notes,change,frames,rate,id:slice+'_'+group,split:'synthetic'}};
    }
  }
}

export function* decays(rate){
  const s=t=>samples(rate,t),frames=s(895);
  for(const root of [36,43,50]) for(const interval of [7,12,19]) for(const db of [-9,-15,-21]){
    const seed=271771+173*root+31*interval-db,rng=random(seed);
    const group=[root,interval,db].join('_');
    const bass={id:'bass',key:root,on:s(41+rng()*12),off:s(782)};
    const upper={id:'upper',key:root+interval+(rng()-.5)*.16,on:s(180+rng()*48),off:s(644)};
    const at=upper.on+s(97+154*rng()),level=.074*10**(db/20);
    const pos=.128+rng()*.085,b=.000021+rng()*.000037;
    const low=ring(rate,frames,bass,rng,.074,.132+rng()*.062,.000047+rng()*.000046);
    const high=ring(rate,frames,upper,rng,level,pos,b);
    // Reference Off is the end of the damping ramp, including short overlap.
    for(const slice of ['ring','fade','dip','bassDip','upperMute','bassMute','repick','softPick','restart','bassPick']){
      const notes=[{...bass},{...upper}],audio=new Float64Array(frames);
      const lower=slice.startsWith('bass');
      const index=lower?0:1;
      const stop=slice.endsWith('Mute') || ['repick','softPick','restart','bassPick'].includes(slice);
      const pick=stop && !slice.endsWith('Mute');
      const damp=s(slice==='fade'?162:slice==='restart'?6:9);
      let fresh=null;
      if(stop) notes[index].off=at+damp;
      if(pick){
        const again={...(lower?bass:upper),id:'next',on:at+(slice==='restart'?s(40):0)};
        notes.push(again);
        fresh=ring(rate,frames,again,random(seed+193),
          lower?.049:level*(slice==='softPick'?.41:.87),lower?.154:pos,lower?.00007:b);
      }
      for(let i=0;i<frames;i++){
        const t=Math.max(0,i-at),dip=Math.min(1,t/s(18),Math.max(0,(s(112)-t)/s(54)));
        const gain=stop?Math.max(0,1-t/damp):slice==='fade'?Math.exp(-2.1*t/damp):
          slice==='ring'?1:1-.72*dip;
        audio[i]=low[i]*(lower?gain:1)+high[i]*(lower?1:gain)+(fresh?fresh[i]:0);
      }
      yield {audio,slice,ref:{id:slice+'_'+group,rate,frames,notes,slice,group,seed,
        change:at,interval,db,split:'synthetic'}};
    }
  }
}
