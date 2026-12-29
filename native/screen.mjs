import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {spawnSync} from 'node:child_process';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import os from 'node:os';
import {sha} from '../bench/audio.mjs';
import {pathToFileURL} from 'node:url';
import {replay,scripted} from '../bench/replay.mjs';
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
import {remixes,variations} from '../bench/reprise-cases.mjs';
import {clusters} from '../bench/phase6-cases.mjs';


const sets={trials,audit,crossings,gestures,strings,transfer,decays,rebuilds,variations,sustains,proofs,arrivals,factors,overlaps,interference,challenge,stress,clusters};
export const exe=process.env.PITCH_REPLAY??('bench-out/native/replay-native'+(process.platform==='win32'?'.exe':''));
export function run(group,mode,width=64){
  const input=[];
  for(const {audio,ref} of group){
    assert(audio instanceof Float64Array);
    input.push(Buffer.from(new Int32Array([ref.rate,audio.length,mode,width]).buffer),
      Buffer.from(audio.buffer,audio.byteOffset,audio.byteLength));
  }
  const result=spawnSync(exe,[],{input:Buffer.concat(input),maxBuffer:128*1024*1024});
  if(result.error)throw result.error;
  assert.equal(result.status,0,result.stderr?.toString());
  const output=result.stdout.toString().trim().split(/\r?\n/).map(JSON.parse);
  assert.equal(output.length,group.length);
  return output;
}
export function deliver({audio,ref},raw,width=64){
  const source=raw.map(([u,k,ch,value,velocity,id])=>({u,type:['on','off','bend'][k],ch,id,
    ...(k===2?{value}:{key:value,velocity})}));
  const {tap,events}=replay(audio,ref.rate,scripted(source),{blocks:width?[width]:[32,128,64,256,48,96,192],work:1});
  assert.equal(events.length,raw.length);
  const {issues,voices,open}=decode(events);
  assert.deepEqual(issues,[]);
  return {events,tap,voices,open};
}
export function measure(item,output,mode,set,width=64){
  const {events:raw,...cost}=output,{ref}=item;
  const {voices,open,tap,events}=deliver(item,raw,width);
  const row={set,mode,rate:ref.rate,id:ref.id,group:ref.group,slice:ref.slice,tap,cost,open,
    frames:item.audio.length,starts:voices.length,eventHash:sha(JSON.stringify(raw.map(x=>x.slice(0,5)))),
    notes:voices.map(v=>[v.key,v.d,v.off,v.ch])};
  if(!ref.notes)return row;
  const s=score(ref,events);
  return {...row,attacks:s.attacks,by30:s.curve[4].count,extra:s.fp,miss:s.fn,early:s.tags.earlyOff,
    late:s.tags.lateOff,complete:+(!open&&!s.fp&&s.curve[4].count===s.attacks&&!s.tags.earlyOff&&!s.tags.lateOff),
    intended:ref.notes.map(n=>[n.key,n.on,n.off]),perNote:s.perNote,expression:s.expression,tags:s.tags};
}
export function report(rows){
  const sum=k=>rows.reduce((s,x)=>s+(x[k]??0),0);
  const cost=k=>rows.reduce((s,x)=>s+x.cost[k],0);
  const {set,rate,mode}=rows[0];
  if(set==='dev'){
    console.log(set,rate,mode,rows.length,'unscored, starts',sum('starts'),'open',sum('open'));
    return;
  }
  console.log(set,rate,mode,rows.length,'complete',sum('complete'),'timely',sum('by30'),'/',sum('attacks'),
    'extra',sum('extra'),'miss',sum('miss'),'early',sum('early'),'late',sum('late'),'open',sum('open'),
    'starts',sum('starts'),'us/block',(cost('us')/cost('blocks')).toFixed(2),'over',cost('misses'));
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [name,ids,...args]=process.argv.slice(2);
  assert(name&&/^[\w-]+$/.test(name)&&ids&&ids.split(',').every(s=>/^(?:[0-9]|1[0-5])$/.test(s)));
  const modes=ids.split(',').map(Number);
  assert.equal(new Set(modes).size,modes.length);
  for(const option of args.filter(k=>k.startsWith('--')))
    assert(['--all','--48','--dev','--remix','--trace'].includes(option),'Unknown option '+option);
  const list=args.includes('--all')?Object.keys(sets):args.filter(v=>!v.startsWith('--'));
  if(args.includes('--dev'))list.push('dev');
  if(args.includes('--remix'))list.push('remix');
  assert(list.length&&list.every(k=>Object.hasOwn(sets,k)||['dev','remix'].includes(k)&&args.includes('--'+k)));
  const dir=join('bench-out',name),build=sha(readFileSync(exe));
  assert.equal(new Set(list).size,list.length);
  const files=['native/engine.cpp','native/engine.hpp','native/duet.hpp','native/dsp.hpp','native/replay.cpp',
    'native/poly.hpp','native/harmonics.hpp','native/partial-frame.hpp','native/pick.hpp','native/stack.hpp',
    'native/chords.hpp','native/attacks.hpp','native/bass.hpp','native/screen.mjs','bench/replay.mjs',
    'bench/score.mjs','bench/duet-cases.mjs','bench/reprise-cases.mjs','bench/cards.mjs','bench/phase6-cases.mjs'];
  const code=Object.fromEntries(files.map(path=>[path,sha(readFileSync(path))]));
  mkdirSync(dir);
  const rows=[];
  for(const set of list)for(const rate of ['dev','remix'].includes(set)||args.includes('--48')?[48000]:[48000,44100]){
    let items=[];
    const flush=()=>{
      if(!items.length)return;
      for(const mode of modes){
        const data=run(items,mode);
        data.forEach((v,i)=>rows.push(measure(items[i],v,mode,set)));
        if(args.includes('--trace'))writeFileSync(join(dir,[set,rate,mode,rows.length].join('-')+'.json.gz'),
          gzipSync(JSON.stringify(items.map(({ref},i)=>({ref,...data[i]})))));
      }
      items=[];
    };
    for(const c of set==='dev'?cards():set==='remix'?remixes():sets[set](rate)){
      const ref=c.ref??c.meta;
      items.push({ref,audio:Float64Array.from(c.audio,Math.fround)});
      if(items.length===32)flush();
    }
    flush();
    for(const m of modes)report(rows.filter(v=>v.mode===m&&v.set===set&&v.rate===rate));
  }
  assert.equal(build,sha(readFileSync(exe)));
  writeFileSync(join(dir,'screen.json'),JSON.stringify({build,code,node:process.version,cpu:os.cpus()[0].model,
    os:os.release(),settings:{blocks:[64],work:1,threshold:.002,grace:16},rows}));
}
