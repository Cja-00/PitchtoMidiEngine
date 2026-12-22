// Read only the current date-A development card ranges. No tuning or holdout audio.
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {decodeWav,sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {schedules,replay,scripted} from './replay.mjs';

const root='recordings/dev';
const rate=48000;
const zCues={'01-stop':26.21,'01-decay':29.98,'02-stop':62.80,'02-decay':6.91,
  '03-stop':103.77,'03-decay':107.34};
const keys=['N01','N02','N03','N04','N05','N06','N07','B01','Z01'];
function targets(id,c) {
  const t=Number(c[3]),card=id.slice(0,3);
  switch(card){
    case 'N01': return [[36,+c[4]]];
    case 'N02': return [[c[5].startsWith('G3')?55:48,+c[4]]];
    case 'N03': case 'N04': return [[36,t],[card==='N03'?48:55,+c[4]]];
    case 'N05': {
      const k=c[4]==='C3'?48:55;
      const gap=c[6]==='unresolved'?0:Number(c[6].replace('~',''))/1000;
      return (c[5]==='upper first'?[k,36]:[36,k]).map((key,i)=>[key,t+gap*i]);
    }
    case 'N06': return [[c[4].includes('harmonic')?48:36,t]];
    case 'N07': return [[36,t],...c[5].split(',').map(s=>[55,+s]),
      ...c[7].split(',').map((s,i)=>[[57,55,53,52][i],+s])];
    case 'B01': return [[50,t],[59,+c[4]]];
    case 'Z01': return zCues[id.slice(4)] ? [[50,zCues[id.slice(4)]]] : [];
  }
}

export function* cards(){
  const lines=readFileSync(join(root,'session.txt'),'utf8').split(/\r?\n/);
  assert(lines.some(l=>l.includes('date-A, 2026-12-21')) && lines.includes('Partition (dev or holdout) = dev'));
  const rows=new Map(),hashes=new Map();
  let source='';
  for(let i=0;i<lines.length;i++){
    const line=lines[i];
    if (/^[NBZ]\d\d[\w-]*\.wav \| date-A \/ dev \//.test(line)) {
      source=line.split(' | ')[0];
      const hash=lines.slice(i+1,i+6).find(l=>l.startsWith('SHA-256 = '));
      if(hash) hashes.set(source,hash.slice(10).trim());
    }
    if (!/^[NBZ]\d\d-[\w-]+\.wav \| \d+ \| /.test(line)) continue;
    const c=line.split(' | ').map(x=>x.trim()),id=c[0].slice(0,-4), card=id.slice(0,3);
    if (card==='N05' && !/^N05-\d\d$/.test(id)) continue; // superseded takes
    if (id==='Z01-02-decay-partial') continue;
    const parent=['N01','N02'].includes(card)?c[3]:card==='Z01'?source:card+'.wav';
    assert(/^[NBZ]\d\d[\w-]*\.wav$/.test(parent));
    assert(!rows.has(id),'Duplicate '+id);
    const start=+c[1],end=+c[2];
    const cues=targets(id,c).map(([key,time])=>({key,at:Math.round(time*rate)-start}));
    assert(cues.every(q=>q.key && q.at>=0 && q.at<end-start),id);
    rows.set(id,{id,card,parent,start,end,cues,sha256:c.at(-1),sourceHash:null,
      split:'dev',session:'date-A',labelState:'unreviewed'});
  }
  assert.deepEqual(keys.map(k=>[...rows.values()].filter(r=>r.card===k).length),[15,12,6,6,18,6,3,3,16]);
  assert(!rows.has('B01-03') && rows.has('B01-04') && rows.has('N02-12R'));
  assert.equal(rows.get('Z01-02-decay').parent,'Z01-replacement.wav');
  assert.equal(rows.get('Z01-02-scrape').parent,'Z01-replacement.wav');
  for (const parent of [...new Set([...rows.values()].map(r=>r.parent))].sort()){
    const src=decodeWav(readFileSync(join(root,parent)));
    assert.equal(src.sha256,hashes.get(parent),'Changed source '+parent);
    assert(src.rate===rate && src.bits===24 && src.format===1);
    let last=0;
    for (const r of [...rows.values()].filter(x=>x.parent===parent).sort((a,b)=>a.start-b.start)){
      const child=decodeWav(readFileSync(join(root,'excerpts',r.id+'.wav')));
      assert(r.start>=last && r.end<=src.frames && r.end-r.start===child.frames);
      last=r.end;
      assert.equal(child.sha256,r.sha256,r.id);
      assert(child.rate===rate && child.bits===24 && child.format===1 && child.rails===0);
      assert.equal(digest(child.audio),digest(src.audio.subarray(r.start,r.end)),r.id);
      if (r.id==='Z01-idle-30s') assert(child.frames===rate*30 && !r.cues.length);
      yield {audio:child.audio,meta:{...r,sourceHash:src.sha256,rate,frames:child.frames}};
    }
  }
}

function inspect(name){
  assert(/^[a-zA-Z0-9_-]+$/.test(name));
  const out=join('bench-out',name);
  mkdirSync(out);
  const files=[],checks=[],review=['clip,parent,start,end,key,cueInClip,cueInSource,onLo,on,onHi,stableStart,initialMidi,offLo,off,offHi,class,reviewer,remarks'];
  for (const {audio,meta} of cards()){
    files.push(meta);
    const {id,parent,start,end,cues}=meta;
    for (const q of cues.length?cues:[null]){
      review.push([id,parent,start,end,q?.key,q?.at,q?start+q.at:null,...Array(11).fill('')].join(','));
    }
    const marks=cues.map(q=>({type:'cue',u:q.at}));
    const tap=digest(audio);
    for(const blocks of schedules()){
      const r=replay(audio,rate,scripted(marks),{blocks,work:1});
      assert(r.tap===tap && digest(r.dry)===tap);
      assert.deepEqual(r.events.map(e=>e.u),marks.map(e=>e.u));
      checks.push({id,blocks,tap,callbacks:r.cost.callbacks,events:sha(JSON.stringify(r.events))});
    }
  }
  const summary={files:files.length,cues:files.reduce((n,r)=>n+r.cues.length,0),
    parents:new Set(files.map(f=>f.parent)).size,seconds:files.reduce((n,r)=>n+r.frames,0)/rate,
    replays:checks.length,callbacks:checks.reduce((n,r)=>n+r.callbacks,0)};
  assert.equal(summary.cues,132);
  writeFileSync(join(out,'audit.json'),JSON.stringify({summary,files,checks},null,2));
  writeFileSync(join(out,'review.csv'),review.join('\n')+'\n');
  console.log(summary);
}
if(process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) inspect(process.argv[2]??'cards-A');
