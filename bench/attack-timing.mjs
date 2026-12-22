// Repeat a single cold-start suspect in one process, recreating the
// detector each time. Timing includes the first callback on every run.
import assert from 'node:assert/strict';
import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import os from 'node:os';
import {sha} from './audio.mjs';
import {trials} from './trials.mjs';
import {replay} from './replay.mjs';
import {variants as old} from './independence.mjs';
import {stream,variants} from './excitation.mjs';

const [name,method,width]=process.argv.slice(2),blocks=[Number(width)];
assert(name && /^[\w-]+$/.test(name) && ['phaseReset','quick','verifiedStrike'].includes(method));
assert([32,64].includes(blocks[0]));
const dir=join('bench-out',name);
mkdirSync(dir);
const {audio,ref}=trials(48000).find(c=>c.ref.id==='S01-48-upper');
const config=variants[method]??old[method];
const rows=[];
for(let run=1;run<=13;run++){
  const {cost,records,events,tap}=replay(audio,ref.rate,stream(ref.rate,config),{blocks,measured:true,trace:true});
  const peak=records.reduce((a,b)=>b.t1-b.t0>a.t1-a.t0?b:a);
  const decisions=sha(JSON.stringify(events.map(({a,d,...event})=>event)));
  if(rows.length) assert.equal(decisions,rows[0].decisions);
  rows.push({run,decisions,tap,peakBlockStart:peak.i,...cost});
}
const modules=['attack-timing','trials','synthetic','audio','stems','inspection','score','replay',
  'continuation','prediction-plus','articulation','evidence','shared','independence','excitation'];
const code=Object.fromEntries(modules.map(n=>[n,sha(readFileSync(new URL('./'+n+'.mjs',import.meta.url)))]));
writeFileSync(join(dir,'timing.json'),JSON.stringify({ref,node:process.version,platform:os.release(),
  cpu:os.cpus()[0].model,config,method,code,rows},null,2),{flag:'wx'});
const repeat=rows.slice(1);
const p=repeat.map(r=>r.p99Us).sort((a,b)=>a-b);
console.log({method,width,firstP99:rows[0].p99Us,firstMax:rows[0].maxUs,firstMisses:rows[0].misses,
  repeatMedianP99:(p[5]+p[6])/2,repeatMax:Math.max(...repeat.map(r=>r.maxUs)),
  repeatMisses:repeat.reduce((n,r)=>n+r.misses,0),callbacksPerRun:rows[0].callbacks});
