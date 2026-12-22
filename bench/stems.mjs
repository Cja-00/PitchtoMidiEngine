import {readFileSync} from 'node:fs';
import {dirname,resolve} from 'node:path';
import assert from 'node:assert/strict';
import {decodeWav,samples,readJSON} from './audio.mjs';

export function audit(rows) {
  const used=new Map();
  for (const r of rows) {
    assert(['dev','holdout'].includes(r.split) && r.performance && r.session,'Missing partition or origin');
    assert(/^[a-f0-9]{64}$/.test(r.sha256),'Missing checksum');
    const ids=['session/'+r.session,'performance/'+r.performance,'file/'+r.sha256];
    for (const id of ids) {
      assert(!used.has(id) || used.get(id)===r.split,'Cross-partition source '+id);
      used.set(id,r.split);
    }
  }
}

export function loadStems(path) {
  const rows=readJSON(path);
  audit(rows);
  return rows.map(row=>{
    const {audio,rate,sha256,peak}=decodeWav(readFileSync(resolve(dirname(path),row.file)));
    assert(sha256===row.sha256 && peak<1,'Changed or clipped source');
    return {...row,audio,rate};
  });
}

// One isolated parent per pitch, with a reviewed attack and at least 1.3 s of clean sustain.
// Gains use only isolated 100 ms RMS, and one common conservative peak bound.
export function* mix(stems) {
  audit(stems);
  assert.deepEqual(stems.map(s=>s.key).sort(),[36,48,55]);
  const {rate,split}=stems[0];
  const s=ms=>samples(rate,ms);
  const prepared=new Map();
  for (const row of stems) {
    const {on,audio}=row;
    assert(row.split===split && row.rate===rate,'Mixed sessions or rates');
    assert(Number.isSafeInteger(on) && on>=0 && on+s(1300)<=audio.length,'Insufficient sustain');
    const excerpt=audio.subarray(on,on+s(1300));
    const rms=Math.sqrt(excerpt.subarray(0,s(100)).reduce((a,x)=>a+x*x,0)/s(100));
    assert(rms>0,'Silent stem');
    prepared.set(row.key,{excerpt,rms,peak:excerpt.reduce((a,x)=>Math.max(a,Math.abs(x)),0)});
  }
  const bass=prepared.get(36);
  const bound=k=>prepared.get(k).peak*bass.rms/prepared.get(k).rms;
  const commonGain=Math.min(1,.9/(bass.peak+Math.max(bound(48),bound(55))));
  for (const key of [48,55]) for (const dt of [-30,0,30,150,500])
    for (const db of [0,-6,-12,-18]) for (const first of ['bass','upper']) {
      const later=200+Math.max(0,dt);
      const frames=s(later+1100);
      const audio=new Float64Array(frames), notes=[];
      for (const [id,k,on] of [['bass',36,s(200)],['upper',key,s(200+dt)]]) {
        const off=s(later+(first===id?400:800));
        const src=prepared.get(k);
        const gain=commonGain*(id==='bass'?1:bass.rms/src.rms*10**(db/20));
        for(let i=on;i<off;i++) audio[i]+=gain*src.excerpt[i-on]*Math.min(1,(off-i)/s(5));
        notes.push({id,key:k,on,off,gain,group:'pair'});
      }
      const parents=stems.filter(x=>x.key===36||x.key===key).map(x=>x.sha256);
      const ref={id:['M01',split,key,dt,db,first].join('_'),rate,frames,split,parents,
        notes,commonGain,dt,db,first,revision:1};
      yield {audio,ref};
    }
}
