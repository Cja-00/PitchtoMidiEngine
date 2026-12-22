import {hz, random, samples} from './audio.mjs';

export const anchors = [33,35,36,43,50,64,79,86,89,91,93,95,96];

export function draw(audio, rate, n, {seed = 0, fundamental = 1, ramp = false, level = 0.13,
                             move, harmonics = 12} = {}) {
  const rng = random(seed);
  const phase = Array.from({length: harmonics}, () => seed ? rng() * 2 * Math.PI : 0);
  let cycles = 0;
  if (move) n.curve = [];
  for (let i = n.on; i < n.off; ++i) {
    const t = (i - n.on) / rate;
    const pitch = n.key + (move ? move(t) : 0);
    if (move && i === n.on + samples(rate, 5 * n.curve.length)) n.curve.push([i,pitch]);
    const f = hz(pitch);
    const env = Math.min(1, t / .003, (n.off - i) / (.010 * rate)) * Math.exp(-t / .8);
    const boost = ramp ? 10 ** (12 * Math.max(0,Math.min(1,(t-.5)/.02,(.82-t)/.02)) / 20) : 1;
    let y = 0;
    for (let k = 1; k <= harmonics && k * f < rate / 2; k++) {
      const scale = k === 1 ? fundamental : k <= 3 ? boost : 1;
      y += scale * Math.sin(2 * Math.PI * k * cycles + phase[k-1]) / k;
    }
    audio[i] += level * env * y;
    cycles += f / rate;
  }
}

// All musical intent lives in the reference. Nothing here estimates pitches from audio.
export function* fixtures(rate) {
  const s = ms => samples(rate, ms);
  const note = (id,key,on=100,off=1600) => ({id,key,on:s(on),off:s(off)});
  function clip(id, notes, seconds=2) {
    const frames = s(seconds * 1000);
    return {audio:new Float64Array(frames), ref:{id,rate,frames,notes,split:'synthetic',revision:1}};
  }
  yield clip('silence', []);
  for (const [id,options] of [
    ['alone',{}],['timbre',{ramp:true}],['weak',{fundamental:10**(-24/20)}],
    ['absent',{fundamental:0}],['random',{seed:73}]
  ]) {
    const n = note('bass',36), c = clip('S01-'+id,[n]);
    draw(c.audio,rate,n,options);
    yield c;
  }
  for (const key of [48,55]) {
    for (const first of ['upper','bass']) {
      const bass = note('bass',36,100,first === 'bass' ? 1000 : 1400);
      const upper = note('upper',key,600,first === 'upper' ? 1000 : 1400);
      const c = clip('S01-'+key+'-'+first,[bass,upper]);
      draw(c.audio,rate,bass);
      draw(c.audio,rate,upper,{seed:71,level:.13 * 10 ** (-12/20)});
      yield c;
    }
  }
  // Identical sample stream, incompatible source intentions.
  const pure = clip('S01-pure-C3',[note('c3',48)]);
  draw(pure.audio,rate,pure.ref.notes[0],{harmonics:1});
  pure.ref.exclude = 'ambiguous';
  yield pure;
  yield {audio:pure.audio.slice(), ref:{...pure.ref,id:'S01-even-C2',notes:[note('c2',36)]}};

  const still = note('still',50), bend = note('bend',59);
  const c = clip('S02-bend',[still,bend]);
  draw(c.audio,rate,still);
  draw(c.audio,rate,bend,{move:t=>2*Math.max(0,Math.min(1,(t-.2)/.2,(.8-t)/.2))});
  yield c;
  const v = note('vibrato',59), vib = clip('S02-vibrato',[still,v]);
  draw(vib.audio,rate,still);
  draw(vib.audio,rate,v,{move:t=>.25*Math.sin(10*Math.PI*t)});
  yield vib;
  const notes = anchors.map((key,i)=>note('k'+key,key,100+350*i,350+350*i));
  const range = clip('S02-range',notes,5);
  for (const n of notes) draw(range.audio,rate,n,n.key === 95 ?
    {move:t=>2*Math.sin(Math.PI*t/.25)} : {});
  yield range;
  const noise = clip('S02-noise',[]);
  for (let i=0;i<noise.audio.length;i++) {
    const phi=2*Math.PI*(i<rate?50:60)*i/rate;
    noise.audio[i]=.01*Math.sin(phi)+.005*Math.sin(2*phi);
  }
  for (const ms of [120,650,1700]) noise.audio[s(ms)]+=.3;
  yield noise;
}
