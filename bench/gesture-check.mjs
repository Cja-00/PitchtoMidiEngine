// Paired, descriptive counts only. Exclude listener reference times and
// releases from scoring. Freeze the subset before looking at interventions.
import {cards} from './cards.mjs';
import {challenger} from './challenge.mjs';
import {cacheFrames} from './tracker.mjs';
import {sha,readJSON} from './audio.mjs';
import {replay} from './replay.mjs';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import assert from 'node:assert/strict';
const [source,folder]=process.argv.slice(2);
assert(/^[\w-]+$/.test(source) && /^[\w-]+$/.test(folder));
const src=join('bench-out',source),out=join('bench-out',folder);
const data=readJSON(join(src,'manifest.json'));
assert.equal(data.mode,'dev');
const original=JSON.parse(gunzipSync(readFileSync(join(src,'rows.json.gz'))));
mkdirSync(out);
const lines=['id,group,method,variant,seconds,starts,cues,nearbyKeyOn,hash'];
const cells=[];
for(const {audio,meta:{id,card,sha256,cues,rate}} of cards()){
  const group=card==='Z01'?id.split('-')[2]:card;
  if(!['N01','N02','N03','N04','N07','B01','clicks','scrape','brush'].includes(group)) continue;
  assert.equal(sha256,data.inputs.find(r=>r.id===id).sha256);
  const frames=cacheFrames(audio,rate,false);
  for(const method of ['A','B','C']) for(const variant of ['base','coherence','novelty']){
    const {events}=replay(audio,rate,challenger(rate,method,frames,variant),{work:1});
    const hash=sha(JSON.stringify(events));
    if(variant==='base') assert.equal(hash,original.find(r=>r.method===method && r.id===id).events);
    const attacks=events.filter(e=>e.type==='on');
    const hits=cues.filter(q=>attacks.some(e=>e.key===q.key && e.d>=q.at-.05*rate && e.d<q.at+.12*rate));
    lines.push([id,group,method,variant,audio.length/rate,attacks.length,cues.length,hits.length,hash].join(','));
    let row=cells.find(r=>r.group===group && r.method===method && r.variant===variant);
    if(!row){row={group,method,variant,clips:0,starts:0,cues:0,nearKey:0};cells.push(row);}
    row.clips++;row.starts+=attacks.length;row.cues+=cues.length;row.nearKey+=hits.length;
  }
}
assert.equal(lines.length,1+54*9);
writeFileSync(join(out,'clips.csv'),lines.join('\n')+'\n');
writeFileSync(join(out,'groups.json'),JSON.stringify(cells,null,2));
writeFileSync(join(out,'manifest.json'),JSON.stringify({source,code:Object.fromEntries(
  ['challenge','tracker','evidence','gesture-check','cards','replay'].map(n=>
    [n,sha(readFileSync(new URL('./'+n+'.mjs',import.meta.url)))]))}));
console.table(cells.filter(r=>r.method==='C'));
