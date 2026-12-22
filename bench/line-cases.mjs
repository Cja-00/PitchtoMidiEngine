import {draw} from './synthetic.mjs';
import {samples} from './audio.mjs';

// Test mismatched frequencies, changing background and quiet low notes.
// Both streams are summed before replay. Only the generator gets the recipe.
export function* interference(rate){
  const s=ms=>samples(rate,ms),frames=s(980);
  for(const key of [36,50]) for(const level of [.09,.018])
    for(const f of [50,60]) for(const slice of ['steady','offset','late','drop','rich','strong']){
      const notes=[{key,on:s(135),off:s(790),id:'guitar'}];
      const audio=new Float64Array(frames);
      draw(audio,rate,notes[0],{level,seed:1521+key});
      const freq=slice==='offset'?f+.35:f;
      const amp=slice==='strong'?.035:.014;
      for(let i=0;i<frames;i++){
        const t=i/rate;
        const phase=2*Math.PI*freq*t;
        const ramp=slice==='late'?(t-.38)/.02:slice==='drop'?(.54-t)/.02:1;
        audio[i]+=amp*Math.max(0,Math.min(1,ramp))*(Math.sin(phase+.7)+.4*Math.sin(2*phase-.3)+
          (slice==='rich'?.2*Math.sin(3*phase):0));
      }
      const id=['line',slice,f,key,level].join('_');
      yield {audio,slice,ref:{id,rate,frames,notes,level,freq,amp,split:'synthetic'}};
    }
}
