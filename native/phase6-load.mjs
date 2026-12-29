// Deterministic 30 s maintenance load built from existing measurement fixtures.
// No recordings, device, host or detector. Outputs stay under bench-out.
import assert from 'node:assert/strict';
import {writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {trials} from '../bench/trials.mjs';
import {rebuilds} from '../bench/duet-cases.mjs';
import {strings} from '../bench/string-cases.mjs';
import {clusters} from '../bench/phase6-cases.mjs';
import {sha} from '../bench/audio.mjs';

const name=process.argv[2];
assert(name&&/^p6-[\w-]+$/.test(name));
const out=join('bench-out',name);
mkdirSync(out);
for(const rate of [44100,48000]){
  const load=new Float32Array(30*rate);
  const fixtures=[];
  let end=0;
  function add(c){
    const start=end;
    end+=c.audio.length;
    assert(end<=load.length);
    load.set(c.audio,start);
    fixtures.push({start,end,id:c.ref.id});
  }
  for(const c of trials(rate))if(['silence','S02-bend','S02-noise','dense'].includes(c.ref.id))add(c);
  for(const c of strings(rate))if(['upperBend_36_2_-15_lo','lowerBend_36_3_-15_hi','tail_48_56_0'].includes(c.ref.id))add(c);
  for(const c of rebuilds(rate))if(c.ref.group==='36_19_-10')add(c);
  let index=0;
  for(const c of clusters(rate))if([0,4,11,13,27,32,43,56,58,76].includes(index++))add(c);
  assert.equal(fixtures.length,22);
  assert(end<=29*rate && load.every(v=>Math.abs(v)<1));
  const data=Buffer.from(load.buffer);
  writeFileSync(join(out,rate+'.f32'),data);
  const row={rate,frames:load.length,end,sha:sha(data),fixtures};
  writeFileSync(join(out,rate+'.json'),JSON.stringify(row,null,2));
  console.log(rate,end/rate,row.sha);
}
