import test from 'node:test';
import assert from 'node:assert/strict';
import {inspectFresh} from './fresh.mjs';
import {encodeWav,sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {blank} from './review.mjs';

const sheet='Session ID and date = date-B, 2026-12-24\nPartition (dev or holdout) = holdout\nPermission for local benchmark use = yes';
const signal=new Float64Array(240000);
signal[400]=.25;
const wav=encodeWav(signal,48000);
const one=file=>file==='R01.wav'?wav:null;
test('fresh session creates a blind packet without scoring, including a partial delivery',()=>{
  const audit=inspectFresh(sheet,one,[]);
  assert(audit.absent.includes('N01')&&!audit.absent.includes('R01'));
  assert.equal(audit.detectorRun,false);
  assert.deepEqual(blank(audit).clips,[{id:'take-01',sha256:sha(wav),rate:48000,frames:signal.length,checked:false,events:[]}]);
});
test('fresh intake rejects wrong partition, date, permission, duplicate audio, rails and silence',()=>{
  for(const bad of [sheet.replace('= holdout','= dev'),sheet.replace('12-24','12-21'),sheet.replace('yes','no')])
    assert.throws(()=>inspectFresh(bad,one,[]));
  assert.throws(()=>inspectFresh(sheet,one,[sha(wav)]),/Repeated/);
  assert.throws(()=>inspectFresh(sheet,one,[digest(signal)]),/Repeated/);
  assert.throws(()=>inspectFresh(sheet,()=>wav,[]),/Repeated/);
  const broken=Buffer.from(wav);
  broken.writeIntLE(-8388608,44+400*3,3);
  assert.throws(()=>inspectFresh(sheet,()=>broken,[]),/clipped/);
  broken.writeIntLE(0,44+400*3,3);
  assert.throws(()=>inspectFresh(sheet,()=>broken,[]),/silent/);
});
