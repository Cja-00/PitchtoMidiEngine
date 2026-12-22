// Offline parity with the Phase 4 engine. Execute from the repository root.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {spawnSync} from 'node:child_process';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import os from 'node:os';
import {sha} from '../bench/audio.mjs';
import {stream,variants} from '../bench/bass-prediction.mjs';
import {replay} from '../bench/replay.mjs';
import {score,decode} from '../bench/score.mjs';
import {trials} from '../bench/trials.mjs';
import {audit,crossings,gestures,strings,transfer} from '../bench/string-cases.mjs';
import {decays,rebuilds,sustains} from '../bench/duet-cases.mjs';
import {proofs,arrivals,factors} from '../bench/bass-cases.mjs';
import {overlaps} from '../bench/overlap-cases.mjs';
import {interference} from '../bench/line-cases.mjs';
import {challenge} from '../bench/separation-challenge.mjs';
import {stress} from '../bench/prediction-stress.mjs';
import {cards} from '../bench/cards.mjs';

const [name,...args]=process.argv.slice(2);
assert(name&&/^[\w-]+$/.test(name));
const sets={trials,audit,crossings,gestures,strings,transfer,decays,rebuilds,sustains,proofs,arrivals,factors,overlaps,interference,challenge,stress};
const list=args.includes('--all')?Object.keys(sets):args.filter(x=>!x.startsWith('--'));
if(args.includes('--dev'))list.push('dev');
const test=list.length===0;
if(test)list.push('trials','decays','rebuilds','audit','crossings');
const exe='bench-out/native/replay-native'+(process.platform==='win32'?'.exe':''),dir=join('bench-out',name);
const build=sha(readFileSync(exe));
mkdirSync(dir);
const rows=[],variantsToCheck=['pairJoint','pairSelective'];
const summary=(set,method,rate)=>{
  const g=rows.filter(x=>x.set===set&&x.method===method&&x.rate===rate);
  const sum=k=>g.reduce((s,x)=>s+x[k],0);
  console.log(set,method,rate,g.length,'starts differ',sum('changedStarts'),'notes differ',sum('changedNotes'),'traces differ',sum('changed'),
    'voices',sum('starts'),'timely',sum('by30'),'of',sum('attacks'),'extra',sum('extra'),'open',sum('open'));
};
const event=e=>[e.u,['on','off','bend'].indexOf(e.type),e.ch,e.key??e.value,e.velocity??0];
function processGroup(group,method,rate,set){
  const input=[];
  for(const {audio} of group){
    input.push(Buffer.from(new Int32Array([rate,audio.length,+(method==='pairSelective'),64]).buffer),
      Buffer.from(audio.buffer,audio.byteOffset,audio.byteLength));
  }
  const res=spawnSync(exe,[],{input:Buffer.concat(input),maxBuffer:128*1024*1024});
  if(res.error)throw res.error;
  assert.equal(res.status,0,res.stderr?.toString());
  const results=res.stdout.toString().trim().split(/\r?\n/).map(x=>JSON.parse(x));
  assert.equal(results.length,group.length);
  group.forEach(({audio,ref},j)=>{
    const {events:raw,...cost}=results[j];
    const actual=raw.map(x=>x.slice(0,5));
    const expected=stream(rate,variants[method])(audio,0).map(event);
    const starts=events=>events.filter(e=>e[1]===0);
    const diff=(a,b)=>+(JSON.stringify(a)!==JSON.stringify(b));
    const changedStarts=diff(starts(actual),starts(expected)),changed=diff(actual,expected);
    const notes=events=>events.filter(e=>e[1]!==2);
    const changedNotes=changed&&diff(notes(actual),notes(expected));
    // Charge the same one-sample cost and the same block scheduler as the JS screens.
    let k=0;
    const sink=(block,start)=>{
      const out=[];
      while(k<raw.length&&raw[k][0]<start+block.length){
        const [u,kind,ch,value,velocity,id]=raw[k++];
        out.push({u,type:['on','off','bend'][kind],ch,id,...(kind===2?{value}:{key:value,velocity})});
      }
      return out;
    };
    const capture=replay(audio,rate,sink,{blocks:[64],work:1});
    const {voices,issues,open}=decode(capture.events);
    assert.deepEqual(issues,[]);
    const s=set==='dev'?null:score(ref,capture.events);
    const row={set,method,rate,id:ref.id,tap:capture.tap,cost,changed,changedStarts,changedNotes,starts:voices.length,open,
      noteHash:sha(JSON.stringify(notes(raw))),eventHash:sha(JSON.stringify(raw)),
      medianMs:s?.medianMs,p95Ms:s?.p95Ms,expression:s?.expression,
      attacks:s?.attacks??0,by30:s?.curve[4].count??0,extra:s?.fp??0,missed:s?.fn??0,
      early:s?.tags.earlyOff??0,late:s?.tags.lateOff??0,hash:sha(JSON.stringify(actual))};
    // Smoke uses only generated signals. Retain events for cross-platform diagnosis.
    if(test)row.nativeEvents=raw;
    if(changed){
      const file=set+'-'+rate+'-'+method+'-'+rows.length+'.json.gz';
      writeFileSync(join(dir,file),gzipSync(JSON.stringify({row,ref,expected,actual,raw})));
      row.trace=file;
    }
    rows.push(row);
  });
}
for(const set of list)for(const rate of set==='dev'?[48000]:[48000,44100]){
  let buffer=[];
  const flush=()=>{if(buffer.length)for(const m of variantsToCheck)processGroup(buffer,m,rate,set);buffer=[];};
  const cases=set==='dev'?cards():sets[set](rate);
  for(const c of cases){
    const ref=c.ref??c.meta;
    if(test&&!/^(S01|S02|dense|repeats|silence)|36_19_-15|50_7_-9|47_19_-10|45_101_7|37_\d+_12/.test(ref.id))continue;
    const audio=Float64Array.from(c.audio,Math.fround);
    buffer.push({audio,ref});
    if(buffer.length===32)flush();
  }
  flush();
  for(const m of variantsToCheck)summary(set,m,rate);
}
assert(rows.length);
assert.equal(build,sha(readFileSync(exe)),'Native replay executable changed during comparison');
const manifest={build,node:process.version,cpu:os.cpus()[0].model,rows};
writeFileSync(join(dir,'native.json'),JSON.stringify(manifest));
if(rows.some(x=>x.changedNotes))process.exitCode=1;
