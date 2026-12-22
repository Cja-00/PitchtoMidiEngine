import {draw,fixtures} from './synthetic.mjs';
import {samples,hz} from './audio.mjs';
import {mix} from './stems.mjs';
import {digest} from './inspection.mjs';

// Synthetic, analytically timed parents only. No developer recording or score
// enters the tracker. Both rates share each underlying scenario.
export function* trials(rate) {
  for(const c of fixtures(rate)) if(!c.ref.exclude) yield {...c,slice:'controls'};
  const s=t=>samples(rate,t);
  const stems=[36,48,55].map((key,i)=>{
    const audio=new Float64Array(s(1550));
    const note={key,on:s(100),off:s(1500)};
    draw(audio,rate,note,{seed:[83,91,101][i]});
    return {key,on:note.on,rate,audio,split:'dev',session:'synth',performance:'synth-'+key,sha256:digest(audio)};
  });
  for(const c of mix(stems)) {
    c.ref.split='synthetic';
    c.ref.id=c.ref.id.replace('M01_dev','grid');
    yield {...c,slice:'grid'};
  }
  function clip(id,notes,length){
    const audio=new Float64Array(s(length));
    for(const [i,n] of notes.entries()) draw(audio,rate,n,{seed:21+i,level:n.level});
    return {audio,ref:{id,notes,rate,frames:audio.length,split:'synthetic'},slice:'stress'};
  }
  const note=(id,key,on,off,level=.08)=>({id,key,on:s(on),off:s(off),level});
  yield clip('repeats',[note('bass',36,100,1200),...Array.from({length:4},(_,i)=>
    note('pick'+i,55,300+i*125,385+i*125))],1450);
  yield clip('dense',[36,43,50,57,64,67].map((key,i)=>({
    ...note('chord'+i,key,100+i*3,1000+i*40,.045),group:'six'})),1500);
  for(const key of [48,55]) for(let i=0;i<8;i++){
    const upper=note('upper',key,600,1000,.02);
    upper.on+=Math.round(i*rate/(8*hz(key)));
    yield clip('phase-'+key+'-'+i,[note('bass',36,100,1250),upper],1500);
  }
}
