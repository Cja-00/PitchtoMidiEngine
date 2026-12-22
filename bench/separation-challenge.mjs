// Additional paired screen. No session audio or annotations. Both rates use
// the same source parameters, so do not count them as independent replicas.
import {random,samples} from './audio.mjs';
import {pluck} from './overlap-cases.mjs';

export function* challenge(rate,seed=907651){
  const rng=random(seed);
  const s=t=>samples(rate,t);
  const frames=s(680);
  for(const root of [36,40,43,47,50,53]) for(const family of ['smooth','comb','dispersive','restricted']){
    const on=s(60+12*rng()),first=rng()<.5?'lo':'hi';
    const a={id:'lo',on,off:s(first==='lo'?315:540),key:root+.2*rng()-.1};
    const level=.05+.055*rng();
    const parent=new Float64Array(frames);
    const config={seed:Math.floor(1e6*rng()),level,count:40,tilt:.8+.45*rng(),
      limit:family==='restricted'?1100+500*rng():1900+1200*rng(),
      position:family==='comb'||family==='dispersive'?.1+.25*rng():0,
      stiff:family==='dispersive'?.00001+.00009*rng():0,
      even:family==='smooth'?1:.7+1.4*rng(),third:family==='smooth'?1:.7+1.4*rng()};
    pluck(parent,rate,a,config);
    function make(id,notes,audio,slice){
      return {ref:{id,rate,frames,notes,split:'synthetic',family,config},slice,audio};
    }
    yield make('parent-'+family+'-'+root,[a],parent,'parent');
    for(const interval of [12,19]){
      const db=[-18,-12,-6,0][Math.floor(4*rng())];
      const b={id:'hi',on,off:s(first==='hi'?315:540),key:root+interval+.24*rng()-.12};
      const audio=parent.slice();
      const upper={seed:Math.floor(1e6*rng()),level:level*10**(db/20),
        tilt:.8+.45*rng(),limit:config.limit*(.85+.45*rng()),
        position:family==='smooth'?0:.08+.22*rng(),stiff:config.stiff*.5};
      pluck(audio,rate,b,upper);
      const c=make([family,root,interval,db,first].join('_'),[a,b],audio,family);
      c.ref.upper=upper;
      yield c;
    }
  }
}
