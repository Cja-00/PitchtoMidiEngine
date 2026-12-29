// Isolated multi-tone metrology. Vary phases, entry spread, detuning,
// level and release order independently of how the detector is configured.
import {draw} from './synthetic.mjs';
import {samples} from './audio.mjs';

export function* clusters(rate){
  const s=ms=>samples(rate,ms);
  const stacks=[
    [36,43,50,57,64,67],
    [38,45,52,59,66,69],
    [36,47,52,60,67,71],
    [41,48,53,57,65,72],
    [43,50,55,62],
    [48,55,64,71],
    [45,52,59],
    [52,57,64]
  ];
  for(const [g,keys] of stacks.entries())for(const seed of [1803,4726,9631,26752])
    for(const delay of [0,3,11]){
      const slice='cluster'+keys.length;
      const ref={id:[slice,g,seed,delay].join('_'),slice,rate,split:'synthetic',notes:[],frames:s(1120)};
      const audio=new Float64Array(ref.frames);
      for(const [i,key] of keys.entries()){
        const order=seed%2===0?i:keys.length-1-i;
        const detune=seed>=9000?.08*Math.cos(seed*i+.3):0;
        const note={id:'v'+i,key:key+detune,on:s(98+order*delay)+seed%37,
                    off:s(760+32*((i+1)%keys.length)),group:'stack'};
        ref.notes.push(note);
        draw(audio,rate,note,{seed:seed+37*i,level:seed>9000?.024+.019*(1+Math.sin(i+seed)):.043});
      }
      ref.notes.sort((a,b)=>a.on-b.on);
      yield {ref,audio};
    }
}
