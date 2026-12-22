// Offline reference checks for manually marked development recordings.
// Never used during streaming replay or to decide which notes exist.
import assert from 'node:assert/strict';
import {sha} from './audio.mjs';

export const db = amplitude => amplitude === 0 ? null : 20 * Math.log10(amplitude);
export const digest = samples => sha(Buffer.from(samples.buffer, samples.byteOffset, samples.byteLength));

// Exact-frequency Hann projection. The inspection sheet supplies the frequencies.
export function magnitude(audio, start, end, rate, frequency) {
  assert(start >= 0 && end <= audio.length && end-start > 2);
  let real=0, imaginary=0;
  const scale=2*Math.PI/(end-start-1), step=2*Math.PI*frequency/rate;
  for(let i=0;i<end-start;i++) {
    const x=audio[start+i]*(1-Math.cos(scale*i));
    real+=x*Math.cos(step*i);
    imaginary+=x*Math.sin(step*i);
  }
  return 2*Math.hypot(real,imaginary)/(end-start-1);
}

export function rms(audio, start, end) {
  assert(start>=0 && end>start && end<=audio.length);
  let power=0;
  for(let i=start;i<end;i++) power+=audio[i]**2;
  return Math.sqrt(power/(end-start));
}
