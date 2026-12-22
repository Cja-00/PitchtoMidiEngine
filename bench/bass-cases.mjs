// Paired one-factor interventions with the same source phase, level,
// timing and mute order within each family. Only mono PCM reaches the engine.
import {samples,hz,random} from './audio.mjs';
import {pluck} from './overlap-cases.mjs';
import {draw} from './synthetic.mjs';

const conditions={
  harmonic:[0,0,0,0],
  bassStiff:[.00007,0,0,0],
  upperStiff:[0,.000035,0,0],
  bassComb:[0,0,.186,0],
  upperComb:[0,0,0,.127],
  bothStiff:[.00007,.000035,0,0],
  complete:[.00007,.000035,.186,.127]
};
export function* factors(rate){
  const s=ms=>samples(rate,ms);
  for(const key of [36,43,50]) for(const first of ['low','high']){
    const cache=new Map();
    for(const [slice,[b,h,p,q]] of Object.entries(conditions)){
      const token=b+'-'+p;
      if(!cache.has(token)){
        const bass={id:'bass',key,on:s(55),off:s(first==='low'?464:612)};
        const audio=new Float64Array(s(760));
        pluck(audio,rate,bass,{level:.075,seed:7812+key,stiff:b,position:p,limit:2150});
        cache.set(token,{audio,bass});
        const id=['alone',key,first,b,p].join('_');
        yield {slice:'alone',audio,ref:{id,slice:'alone',rate,frames:audio.length,notes:[bass],
          split:'synthetic',first,b,p}};
      }
      const {audio:parent,bass}=cache.get(token);
      for(const interval of [7,12,19]) for(const db of [-12,-18]){
        const id=[slice,key,interval,db,first].join('_'),audio=parent.slice();
        const upper={id:'upper',key:key+interval,on:s(212+key%11),off:s(first==='high'?464:612)};
        pluck(audio,rate,upper,{level:.075*10**(db/20),seed:25070+key+interval,
          stiff:h,position:q,limit:3720,count:15,tilt:.92});
        yield {slice,audio,ref:{id,slice,rate,frames:audio.length,notes:[bass,upper],
          split:'synthetic',first,interval,db,b,h,p,q}};
      }
    }
  }
}

// Separate development screen. Generate the upper and lower with different
// phase laws. Hold the same bass PCM across all levels and intervals. Each
// parent has a mild beating component and unequal losses across partials.
export function* arrivals(rate){
  const s=ms=>samples(rate,ms);
  for(const root of [36,40,45,49]) for(const seed of [45131,93841,126479]){
    const group=root+'_'+seed,rng=random(root+seed);
    const n=s(862),start=s(48)+Math.floor(rng()*173);
    const at=s(203)+Math.floor(rng()*s(121));
    const first=((seed===93841)!==(root%2===0))?'low':'high';
    const low={id:'bass',key:root,on:start,off:s(first==='low'?536:721)};
    const b=.000018+.00010*rng(),pick=.103+.133*rng();
    const base=new Float64Array(n),even=new Float64Array(n),third=new Float64Array(n);
    for(let h=1;h<=32;h++){
      const f=hz(root)*h*Math.sqrt(1+b*h*h);
      if(f>2400) break;
      const phase=rng()*Math.PI*2,drift=(.2+1.7*rng())*(rng()>.5?1:-1);
      const amp=.073*Math.sin(pick*h*Math.PI)/h**1.08;
      const decay=1.32+.044*h+.6*rng();
      for(let i=start;i<low.off;i++){
        const t=(i-start)/rate,a=2*Math.PI*f*t+phase;
        const env=Math.min(1,t/.004,(low.off-i)/(.007*rate))*Math.exp(-t*decay);
        const z=env*amp*(Math.sin(a)+.066*Math.sin(a+2*Math.PI*drift*t));
        base[i]+=z;
        if(h%2===0) even[i]+=z;
        if(h%3===0) third[i]+=z;
      }
    }
    const make=(slice,audio,notes,suffix='',db=null,interval=null)=>{
      const id=[slice,group,suffix].filter(Boolean).join('_');
      return {slice,audio,ref:{id,slice,rate,frames:n,notes,split:'synthetic',
        group,seed,b,pick,first,db,interval}};
    };
    yield make('parent',base,[low]);
    for(const [slice,part] of [['evenChange',even],['thirdChange',third],['noise',null]]){
      const audio=base.slice();
      for(let j=at;j<low.off;j++){
        const t=(j-at)/rate;
        audio[j]+=part?1.8*part[j]*Math.min(1,t/.021,Math.max(0,(.158-t)/.016)):
          .042*(2*rng()-1)*Math.exp(-t/.008);
      }
      yield make(slice,audio,[low]);
    }
    for(const interval of [7,12,19]) for(const db of [-12,-18,-24]){
      const upper={id:'upper',key:root+interval+(seed===93841?-.08:.06),
        on:at,off:s(first==='high'?536:721)};
      const audio=base.slice();
      pluck(audio,rate,upper,{seed:seed+interval,level:.073*10**(db/20),
        limit:3210,stiff:.000025,position:.197,tilt:1.05,count:16});
      yield make('entry',audio,[low,upper],interval+'_'+db,db,interval);
    }
  }
}

// Additional paired screen after choosing the cancellation settings.
// A guitar-like spectrum with independently damped higher modes, pitch
// movement at the bass and a second entry while the overtones change.
export function* proofs(rate){
  const s=t=>samples(rate,t),frames=s(940);
  for(const key of [36,42,47]) for(const seed of [2783,8719,10667]) for(const interval of [12,19]){
    const k=interval===12?2:3,group=[key,seed,interval].join('_');
    const rng=random(seed+key),on=s(45)+Math.floor(rng()*129),start=s(312)+Math.floor(rng()*s(32));
    const db=seed===2783?-12:seed===8719?-18:-24;
    const first=seed===8719?'low':'high',off=s(first==='low'?605:791);
    const parent=new Float64Array(frames),motion=parent.slice(),colour=parent.slice();
    const stiffness=.000036+rng()*.000103,phases=Array.from({length:26},()=>rng()*Math.PI*2);
    let cycles=0,moving=0;
    const pitch=t=>.13*Math.sin(2*Math.PI*4.8*Math.max(0,t-.11));
    const bass={id:'bass',key,on,off},curve=[];
    for(let i=on;i<off;i++){
      const t=(i-on)/rate;
      if(i===on+s(curve.length*5)) curve.push([i,key+pitch(t)]);
      const env=.069*Math.min(1,t/.005,(off-i)/(.012*rate));
      for(let h=1;h<=phases.length;h++){
        const scale=env*Math.exp(-(1.6+.055*h)*t)*Math.sin(Math.PI*.143*h)/h;
        const w=2*Math.PI*h*Math.sqrt(1+stiffness*h*h);
        const v=scale*Math.sin(w*cycles+phases[h-1]);
        parent[i]+=v;
        motion[i]+=scale*Math.sin(w*moving+phases[h-1]);
        if(h%k===0) colour[i]+=v*1.46*Math.max(0,Math.min(1,(i-start+s(36))/s(22),(start+s(135)-i)/s(38)));
      }
      cycles+=hz(key)/rate;
      moving+=hz(key+pitch(t))/rate;
    }
    for(const kind of ['plain','moving','change']) for(const active of [false,true]){
      const audio=(kind==='moving'?motion:parent).slice();
      if(kind==='change') for(let i=on;i<off;i++) audio[i]+=colour[i];
      const slice=kind+(active?'Entry':'Only'),id=slice+'_'+group;
      const notes=[kind==='moving'?{...bass,curve}:bass];
      if(active){
        const top={id:'upper',key:key+interval,on:start,off:s(first==='high'?605:791)};
        notes.push(top);
        draw(audio,rate,top,{seed:seed+501,level:.069*10**(db/20),harmonics:14});
      }
      yield {slice,audio,ref:{id,slice,group,rate,frames,db,interval,first,notes,split:'synthetic'}};
    }
  }
  // A genuine subharmonic arriving after its second and third partials
  // must not be rejected solely on integer ratios.
  for(const key of [36,38,43]) for(const seed of [1601,2557,9124]) for(const extra of [false,true]){
    const group=key+'_'+seed,slice=extra?'lowerThird':'fifthOnly',id=slice+'_'+group;
    const notes=[{id:'bass',key:key+12,on:s(43),off:s(768)},
      {id:'upper',key:key+19,on:s(248),off:s(645)}];
    const audio=new Float64Array(frames);
    pluck(audio,rate,notes[0],{level:.062,seed,stiff:.000057});
    pluck(audio,rate,notes[1],{level:.022,seed:seed+1,stiff:.000038});
    if(extra){
      const low={id:'low',key,on:s(423),off:s(690)};
      notes.push(low);
      draw(audio,rate,low,{level:.075,seed:seed+2});
    }
    yield {slice,audio,ref:{id,slice,group,rate,frames,notes,split:'synthetic'}};
  }
}
