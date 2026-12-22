import {random,hz,samples} from './audio.mjs';
import {draw} from './synthetic.mjs';

export function pluck(x,rate,n,{seed,limit=2400,count=32,level=.09,tilt=1,even=1,third=1,stiff=0,position=0}){
  const rng=random(seed);
  for(let h=1;h<=count;h++){
    const f=hz(n.key)*h*Math.sqrt(1+stiff*h*h);
    if(f>limit || f>=.48*rate) break;
    const phase=rng()*2*Math.PI;
    const gain=level*h**(-tilt)*(h%2?1:even)*(h%3?1:third)*(position?Math.sin(Math.PI*position*h):1);
    const omega=2*Math.PI*f/rate;
    for(let i=n.on;i<n.off;i++){
      const t=(i-n.on)/rate;
      const env=Math.min(1,t/.003,(n.off-i)/(.006*rate))*Math.exp(-t*(1+.023*h));
      x[i]+=gain*env*Math.sin(omega*(i-n.on)+phase);
    }
  }
}
export function* overlaps(rate){
  const s=ms=>samples(rate,ms);
  const note=(key,on,off,id)=>({id,key,on:s(on),off:s(off)});
  function make(slice,id,notes,ms=750){
    const audio=new Float64Array(s(ms));
    return {audio,slice,ref:{id,slice,notes,rate,frames:audio.length,split:'synthetic'}};
  }
  for(const root of [36,43,50]){
    for(const kind of ['flat','even','third','missing','pick','short','stiff','narrow']){
      const n=note(root,75,560,'single'),c=make('single','single-'+root+'-'+kind,[n]);
      if(kind==='missing') draw(c.audio,rate,n,{fundamental:0,harmonics:24,seed:381});
      else pluck(c.audio,rate,n,{seed:809+root,even:kind==='even'?3:1,third:kind==='third'?3:1,
        stiff:kind==='stiff'?.00014:0,position:kind==='pick'?.22:0,tilt:kind==='narrow'?1.65:1,
        count:kind==='short'?8:32});
      yield c;
    }
    for(const family of ['brighter','sameBand','plucked']) for(const ratio of [12,19])
      for(const db of [0,-6,-12,-18]) for(const first of ['lo','hi']){
        const a=note(root,75,first==='lo'?320:590,'lo');
        const b=note(root+ratio+(family==='plucked'?.065:0),75,first==='hi'?320:590,'hi');
        const id=[family,root,ratio,db,first].join('_');
        const c=make(family,id,[a,b]);
        const seed=1207+root+ratio;
        const shaped=family==='plucked';
        pluck(c.audio,rate,a,{seed,count:family==='brighter'?10:42,limit:2100,
          position:shaped?.24:0,stiff:shaped?.00009:0});
        pluck(c.audio,rate,b,{seed:seed+209,level:.09*10**(db/20),limit:family==='sameBand'?2100:3800,
          count:family==='brighter'?15:32,position:shaped?.18:0,stiff:shaped?.00003:0});
        Object.assign(c.ref,{root,ratio,db,first});
        yield c;
      }
  }
  // Repeated plucks include attacks that overlap a previous string tail and
  // pick motion without a new note in the paired negatives.
  for(const key of [48,55,64]) for(const gap of [60,85,125]) for(const tail of [false,true]){
    const notes=[note(36,60,960,'bass')];
    const c=make(tail?'ring':'damped',['picks',key,gap,+tail].join('_'),notes,1120);
    draw(c.audio,rate,notes[0],{seed:531});
    for(let i=0;i<5;i++){
      const t=210+i*gap,n=note(key,t,t+gap+(tail?4:-12),'pick'+i);
      notes.push(n);
      draw(c.audio,rate,n,{seed:897+i,level:i%2?.025:.045});
    }
    yield c;
  }
  for(const root of [null,36,50]) for(const kind of ['impulse','brush','hiss','hum50','hum60']){
    const notes=root?[note(root,50,1010,'held')]:[];
    const c=make(root?'noisyHeld':'unpitched','noise-'+root+'-'+kind,notes,1170);
    if(root) draw(c.audio,rate,notes[0],{seed:897});
    const rng=random(511);
    for(let i=0;i<c.audio.length;i++){
      const t=i/rate,noise=2*rng()-1;
      const age=t-.22-Math.floor((t-.22)/.125)*.125;
      if(kind.startsWith('hum')){
        const a=2*Math.PI*Number(kind.slice(3))*t;
        c.audio[i]+=.014*Math.sin(a)+.007*Math.sin(2*a);
      }else if(kind==='hiss') c.audio[i]+=.003*noise;
      else if(t>=.22 && t<.92) c.audio[i]+=.14*noise*Math.exp(-age/(kind==='brush'?.009:.0015));
    }
    yield c;
  }
}
