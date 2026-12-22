import {hz,random,samples} from './audio.mjs';
import {challenge} from './separation-challenge.mjs';
import {pluck} from './overlap-cases.mjs';

// Intent is known before synthesising the mixture. Only the mixture is replayed.
function add(audio,rate,n,{seed,gain=.085,count=10,decay=1.2,tilt=1,move,partial=()=>0,stiff=0,position=0}){
  const rng=random(seed),phases=Array.from({length:count},()=>2*Math.PI*rng());
  const ratio=phases.map((_,j)=>Math.sqrt(1+stiff*(j+1)**2));
  const colour=phases.map((_,j)=>position?Math.sin(Math.PI*position*(j+1)):1);
  if(move) n.curve=[];
  let cycles=0;
  for(let j=n.on;j<n.off;j++){
    const t=(j-n.on)/rate,key=n.key+(move?move(t):0);
    if(move && j===n.on+samples(rate,n.curve.length*5)) n.curve.push([j,key]);
    const f=hz(key);
    let v=0;
    for(let h=1;h<=count && h*f<.45*rate;h++){
      v+=Math.sin(h*cycles*2*Math.PI*ratio[h-1]+phases[h-1])*colour[h-1]*Math.exp(-partial(h)*t)/h**tilt;
    }
    audio[j]+=v*gain*Math.exp(-decay*t)*Math.min(1,t/.003,(n.off-j)/(.008*rate));
    cycles+=f/rate;
  }
}

export function* strings(rate){
  const s=t=>samples(rate,t);
  const make=(slice,id,notes,ms=860)=>({slice,audio:new Float64Array(s(ms)),
    ref:{slice,id,rate,frames:s(ms),notes,split:'synthetic'}});
  const note=(id,key,on=75,off=700)=>({id,key,on:s(on),off:s(off)});
  const sweep=t=>1.5*Math.max(0,Math.min(1,(t-.105)/.145,(.425-t)/.12));
  const vibrato=t=>.28*Math.sin(2*Math.PI*5*Math.max(0,t-.08));
  for(const key of [36,43,50]){
    for(const [i,kind] of ['plain','decay','colour','evenFade','thirdFade','bend','vibrato','boost'].entries()){
      const n=note('bass',key),c=make('one','one_'+key+'_'+kind,[n]);
      add(c.audio,rate,n,{seed:621+key+i,count:20,tilt:kind==='boost'?.7:1,
        decay:kind==='decay'?5:1.2,move:kind==='bend'?sweep:kind==='vibrato'?vibrato:null,
        partial:h=>kind==='colour'?.15*h:kind==='evenFade'&&h%2===0?4:kind==='thirdFade'&&h%3===0?4:0});
      yield c;
    }
    for(const k of [2,3]) for(const db of [-6,-15]) for(const first of ['lo','hi'])
      for(const type of ['equal','fade','detune','upperBend','lowerBend','shimmer']){
        const interval=12*Math.log2(k);
        const bass=note('bass',key,75,first==='lo'?550:730);
        const high=note('high',key+interval+(type==='detune'?.11:0),75,first==='hi'?550:730);
        const id=[type,key,k,db,first].join('_');
        const c=make(type,id,[bass,high]);
        // The three stationary cases share one bandwidth, initial levels,
        // phases and lower waveform. Only one upper parameter changes.
        const motion=['upperBend','lowerBend','shimmer'].includes(type);
        add(c.audio,rate,bass,{seed:1143+key,count:motion?10:18,move:type==='lowerBend'?sweep:null});
        add(c.audio,rate,high,{seed:465+k+key,count:motion?13:18/k,gain:.085*10**(db/20),
          decay:type==='fade'?5.5:1.2,move:type==='upperBend'?sweep:type==='shimmer'?vibrato:null});
        yield c;
      }
  }
  // A held low string and five upper picks at changing strengths. Match
  // against single sustained uppers with modulation but no new attack.
  for(const key of [48,55,64]) for(const gap of [56,79,111]) for(const tail of [0,8,20]){
    const notes=[note('bass',36,70,960)];
    const c=make('tail',['tail',key,gap,tail].join('_'),notes,1100);
    add(c.audio,rate,notes[0],{seed:610,count:12});
    for(let i=0;i<5;i++){
      const at=212+i*gap,n=note('pick'+i,key,at,at+gap+tail);
      notes.push(n);
      add(c.audio,rate,n,{seed:270+i*5+key,gain:[.046,.018,.035,.022,.048][i],count:12,decay:1.7});
    }
    yield c;
  }
  for(const key of [48,55,64]) for(const kind of ['hold','tremolo','flutter','bend','mute']){
    const a=note('bass',36,70,960),b=note('pick0',key,212,kind==='mute'?480:842);
    const c=make('sustain','sustain_'+key+'_'+kind,[a,b],1100);
    add(c.audio,rate,a,{seed:610,count:12});
    const top=c.audio.slice().fill(0);
    add(top,rate,b,{seed:270+key,count:12,gain:.046,
      move:kind==='flutter'?vibrato:kind==='bend'?sweep:null});
    for(let i=b.on;i<b.off;i++) c.audio[i]+=top[i]*(kind==='tremolo'?.72+.28*Math.cos((i-b.on)/rate*2*Math.PI*9):1);
    yield c;
  }
}

// Additional development screen. Set aside these seeds until after the
// alternatives have been chosen. The earlier phase bank uses seed 907651.
export function* transfer(rate){
  for(const seed of [26017,49261,87739]){
    for(const c of challenge(rate,seed)){
      c.ref.id+='_'+seed;
      c.ref.seed=seed;
      yield c;
    }
  }
  const s=ms=>samples(rate,ms);
  // Match every envelope, pitch, velocity and release. Only the phase
  // seed on successive attacks changes between the two conditions.
  for(const bass of [36,43]) for(const distance of [12,19]) for(const gap of [63,92,117])
    for(const slice of ['samePhase','newPhase']){
      const notes=[{id:'bass',key:bass,on:s(54),off:s(980)}];
      const id=[slice,bass,gap,distance].join('_'),audio=new Float64Array(s(1080));
      add(audio,rate,notes[0],{seed:2033+bass,count:15,tilt:1.1});
      for(let i=0;i<5;i++){
        const start=215+i*gap;
        const n={id:'pick'+i,key:bass+distance,on:s(start),off:s(start+gap+9)};
        notes.push(n);
        add(audio,rate,n,{seed:8923+distance+(slice==='samePhase'?0:i),count:11,
          gain:i%2?.017:.044,tilt:.94});
      }
      yield {slice,audio,ref:{id,rate,frames:audio.length,notes,slice,split:'synthetic'}};
    }
}

// Final screen using different notes, phase seeds, pick spacings and
// harmonic slopes. Each sustained control shares its pair's first attack.
export function* audit(rate){
  const s=ms=>samples(rate,ms);
  for(const bass of [38,45,50]) for(const distance of [7,12,19]) for(const gap of [67,101])
    for(const slice of ['fixedPick','changedPick','heldPick','wavering']){
      const notes=[{id:'bass',key:bass,on:s(60),off:s(925)}],key=bass+distance;
      const id=[slice,bass,gap,distance].join('_'),audio=new Float64Array(s(1024));
      add(audio,rate,notes[0],{seed:110+bass,count:18,tilt:1.17,gain:.079});
      const repeated=slice.endsWith('Pick')&&slice!=='heldPick';
      for(let i=0;i<(repeated?5:1);i++){
        const start=218+i*gap,n={id:'pick'+i,key,on:s(start),off:s(repeated?start+gap+6:218+5*gap+6)};
        notes.push(n);
        const move=slice==='wavering'?t=>.21*Math.sin(2*Math.PI*6*Math.max(0,t-.08)):null;
        add(audio,rate,n,{seed:18405+key+(slice==='changedPick'?13*i:0),move,
          count:10,tilt:1.08,gain:i%2?.015:.036,decay:1.55});
      }
      yield {slice,audio,ref:{id,rate,frames:audio.length,notes,slice,split:'synthetic'}};
    }
}

// Each pair differs only from the second pick onward. Keep the pitch
// trajectory on the global clock even as the new oscillators take over.
export function* gestures(rate){
  const s=ms=>samples(rate,ms);
  for(const bass of [36,43,50]) for(const interval of [7,12,19]) for(const gap of [91,147])
    for(const kind of ['flutter','glide','swell']){
      const top=bass+interval,on=s(197),again=s(197+gap),end=s(702);
      const pitch=t=>kind==='flutter'?.37*Math.sin(2*Math.PI*5.7*Math.max(0,t-.045)):
        kind==='glide'?1.35*Math.max(0,Math.min(1,(t-.052)/.186,(.458-t)/.145)):0;
      const base=new Float64Array(s(946)),low={id:'bass',key:bass,on:s(51),off:s(823)};
      add(base,rate,low,{seed:7724+bass,count:14,tilt:1.09,gain:.082});
      for(const picked of [false,true]){
        const slice=kind+(picked?'Pick':'Hold'),id=[slice,bass,gap,interval].join('_');
        const audio=base.slice(),notes=[low],upper=new Float64Array(base.length);
        for(const start of picked?[on,again]:[on]){
          const t0=(start-on)/rate;
          const n={id:start===on?'pick0':'pick1',key:top+pitch(t0),on:start,
            off:picked && start===on?again+s(12):end};
          notes.push(n);
          add(upper,rate,n,{seed:71801+top+(start===on||gap===91?0:29),
            move:kind==='swell'?null:t=>pitch(t+t0)-pitch(t0),gain:start===on?.041:.021,
            count:12,tilt:1.03,decay:1.9});
        }
        for(let j=on;j<end;j++)
          audio[j]+=upper[j]*(kind==='swell'?.68+.32*Math.cos((j-on)/rate*2*Math.PI*7):1);
        yield {slice,audio,ref:{id,rate,frames:audio.length,notes,slice,split:'synthetic'}};
      }
    }
}

// A second, more difficult synthetic check. Change both timbres and the
// gesture schedule. Include inharmonicity and partials lost to pick position.
export function* crossings(rate){
  const s=ms=>samples(rate,ms);
  for(const bass of [37,41,47]) for(const interval of [5,9,12,19,24])
    for(const kind of ['flutter','glide','swell']){
      const seed=53071+bass*100+interval*3+kind.length;
      const gap=82+seed%89,on=s(176+seed%13),again=on+s(gap),end=s(680);
      const base=new Float64Array(s(928)),low={id:'bass',key:bass,on:s(69),off:s(794)};
      pluck(base,rate,low,{seed,level:.071,position:.186,stiff:.00007,limit:2150});
      const pitch=t=>kind==='flutter'?.24*Math.sin(2*Math.PI*6.4*t):
        kind==='glide'?-.95*Math.max(0,Math.min(1,(t-.039)/.163,(.405-t)/.122)):0;
      for(const picked of [false,true]){
        const slice=kind+(picked?'Pick':'Hold'),id=[slice,bass,gap,interval].join('_');
        const audio=base.slice(),notes=[low],upper=new Float64Array(base.length);
        for(const start of picked?[on,again]:[on]){
          const t0=(start-on)/rate;
          const n={id:start===on?'pick0':'pick1',key:bass+interval+pitch(t0),on:start,
            off:picked && start===on?again+s(9):end};
          notes.push(n);
          add(upper,rate,n,{seed:seed+90+(start===on?0:12),stiff:.000035,position:.127,
            gain:start===on?.039:.026,tilt:.92,count:15,decay:1.6,partial:h=>.054*h,
            move:kind==='swell'?null:t=>pitch(t+t0)-pitch(t0)});
        }
        for(let j=on;j<end;j++)
          audio[j]+=upper[j]*(kind==='swell'?.75+.25*Math.cos((j-on)/rate*2*Math.PI*8.4):1);
        yield {slice,audio,ref:{id,rate,frames:audio.length,notes,slice,split:'synthetic'}};
      }
    }
}
