// Test-only samples. The VST3 contains no reference traces or fixture audio.
import {writeFileSync} from 'node:fs';
import {decays,rebuilds} from '../bench/duet-cases.mjs';
import {stream,variants} from '../bench/bass-prediction.mjs';
const chunks=[];
const ints=(...v)=>Buffer.from(new Int32Array(v).buffer);
for(const rate of [48000,44100])for(const fn of [decays,rebuilds]){
  for(const {ref,audio} of fn(rate)){
    if(!['repick_36_19_-15','bassPick_36_19_-15','upperMute_36_19_-15','pickHigh_47_19_-10'].includes(ref.id))continue;
    const signal=Float32Array.from(audio);
    for(const selective of [0,1]){
      const method=selective?'pairSelective':'pairJoint';
      const notes=stream(rate,variants[method])(Float64Array.from(signal),0).filter(e=>e.type!=='bend');
      chunks.push(ints(rate,selective,signal.length,notes.length),Buffer.from(signal.buffer));
      for(const e of notes)chunks.push(ints(e.u+1,+(e.type==='on'),e.ch-1,e.key,e.id,e.velocity??0));
    }
    if(fn===rebuilds)break;
  }
}
writeFileSync(process.argv[2],Buffer.concat(chunks));
