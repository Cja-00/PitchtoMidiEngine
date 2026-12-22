import {readFileSync,writeFileSync,mkdirSync,readdirSync,existsSync} from 'node:fs';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import os from 'node:os';
import assert from 'node:assert/strict';
import {sha,readJSON,samples,decodeWav,encodeWav} from './audio.mjs';
import {fixtures} from './synthetic.mjs';
import {replay,scripted,schedules,variable} from './replay.mjs';
import {score} from './score.mjs';
import {probe,probeRef,fromWire,midiFile,portEvents} from './probe.mjs';
import {audit,mix,loadStems} from './stems.mjs';

const base=dirname(fileURLToPath(import.meta.url));
const json=o=>JSON.stringify(o,null,2)+'\n';
const hashFile=p=>sha(readFileSync(p));
const log=x=>console.log(json(x).trim());
const protocol='phase2-1';
function writer(dir) {
  if (existsSync(dir) && readdirSync(dir).length) throw new Error('Choose an empty output directory: '+dir);
  mkdirSync(dir,{recursive:true});
  return (p,data)=>{
    const path=join(dir,p);
    mkdirSync(dirname(path),{recursive:true});
    const body=Buffer.isBuffer(data)||typeof data==='string'?data:json(data);
    writeFileSync(path,body,{flag:'wx'});
    return sha(body);
  };
}
function provenance() {
  const files=readdirSync(base).filter(n=>n.endsWith('.mjs')||n.endsWith('.ps1')).sort();
  return {protocol,toolHashes:Object.fromEntries(files.map(n=>[n,hashFile(join(base,n))])),
    node:process.version,system:os.type()+' '+os.release(),cpu:os.cpus()[0]?.model,
    threads:'single JS callback',seed:71,clock:'sample zero at WAV start',range:48};
}
function saveClip(save,folder,clip) {
  const {audio,ref}=clip;
  const name=folder+'/'+ref.id;
  const wav=encodeWav(audio,ref.rate);
  const sha256=save(name+'.wav',wav);
  const reference=save(name+'.ref.json',{...ref,sha256});
  return {name,sha256,reference,rate:ref.rate,frames:ref.frames,excluded:ref.exclude??null};
}

function graph(result) {
  const pts=result.curve.map(p=>[70+6*p.ms,210-165*(p.fraction??0)]);
  const ticks=result.curve.map((p,i)=>'<text x="'+pts[i][0]+'" y="230">'+p.ms+'</text>').join('');
  const labels=[0,50,100].map(v=>'<text x="35" y="'+(215-1.65*v)+'">'+v+'%</text>').join('');
  const draw=result.attacks ? '<polyline points="'+pts.map(p=>p.join(',')).join(' ')+'" stroke="#007968" stroke-width="3" fill="none"/>'+
    pts.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="4" fill="#007968"/>').join('') :
    '<text x="310" y="130">No intended attacks</text>';
  return '<svg xmlns="http://www.w3.org/2000/svg" width="620" height="270" viewBox="0 0 620 270">'+
    '<rect width="620" height="270" fill="white"/><g font-family="sans-serif" font-size="13" fill="#182629" text-anchor="middle">'+
    '<text font-size="16" x="310" y="24">Timely attacks (n = '+result.attacks+')  ·  '+result.falsePerMinute.toFixed(2)+' false triggers/min</text>'+
    '<path d="M70 45V210H560" stroke="#687479" fill="none"/>'+labels+ticks+draw+
    '<text x="310" y="255">Delivery deadline (ms)</text></g></svg>\n';
}

// Positive control: create a known event schedule outside the runner. The responder
// never receives the reference, musical context or unprocessed future audio.
function program(ref,delayMs=0) {
  const rows=[];
  ref.notes.forEach((n,i)=>{
    const ch=2+i%6;
    function add(t,type,fields) {
      rows.push({u:t+samples(ref.rate,delayMs),target:t,lookahead:samples(ref.rate,delayMs),
        o:type==='on'?n.on:null,type,ch,...fields});
    }
    add(n.on,'bend',{value:8192});
    add(n.on,'on',{key:n.key,velocity:96,id:n.id});
    for (const [t,key] of n.curve??[]) add(t,'bend',{value:Math.round(8192+(key-n.key)*8192/48)});
    add(n.off,'off',{key:n.key,id:n.id});
  });
  return rows;
}

function variants(save,rate) {
  const hashes={};
  for (const [name,opt] of Object.entries({base:{},oneSample:{gap:1},block64:{gap:64},block256:{gap:256},
      swap:{swap:true},transpose:{transpose:5},prebend:{prebend:true},mismatch:{memberRange:24}})) {
    const w=probe(rate,opt),ref=probeRef(rate,opt);
    const path='probe/'+rate+'/'+name;
    hashes[name]=save(path+'.wire.json',w);
    save(path+'.mid',midiFile(w));
    save(path+'.ref.json',ref);
    save(path+'.events.json',fromWire(w));
    const local=score(ref,fromWire(w),{range:w.memberRange});
    assert(local.tp===3 && local.open===0);
    if (name==='mismatch') assert(local.expression.motionRmsCents>20);
    else assert(local.expression.motionRmsCents<.3);
    save(path+'.offline-score.json',local);
  }
  return hashes;
}

function demo(dir) {
  const save=writer(dir), clips=[], ledger=[], cost=[], routes={};
  for(const rate of [44100,48000]) {
    routes[rate]=variants(save,rate);
    for(const c of fixtures(rate)) {
      const meta=saveClip(save,'audio/'+rate,c);
      clips.push(meta);
      if (meta.excluded) continue;
      const {audio}=decodeWav(readFileSync(join(dir,meta.name+'.wav')));
      const script=program(c.ref,8);
      save(meta.name+'.script.json',script);
      for (const blocks of schedules()) {
        const run=replay(audio,rate,scripted(script),{blocks,work:1});
        const result=score(c.ref,run.events);
        assert(result.tp===result.attacks && !result.fp && !result.open,'Script mismatch '+meta.name);
        const name='runs/'+rate+'/'+c.ref.id+'-'+blocks.join('_');
        const events=save(name+'.events.json',run.events);
        const scored=save(name+'.score.json',result);
        cost.push({name,...run.cost});
        ledger.push({name,events,scored,tap:run.tap,blocks,rate,clip:c.ref.id,attacks:result.attacks,
          fp:result.fp,fn:result.fn,deadlines:result.curve.map(x=>x.count)});
      }
    }
  }
  const ref=readJSON(join(base,'fixtures/N03.ref.json'));
  const events=readJSON(join(base,'fixtures/N03.events.json'));
  const n03=score(ref,events);
  save('N03.svg',graph(n03));
  save('N03.score.json',n03);
  save('cost.json',cost);
  save('ledger.csv',['case,rate,blocks,attacks,fp,fn,d5,d10,d15,d20,d30,d50,d80',
    ...ledger.map(r=>[r.clip,r.rate,r.blocks.join('/'),r.attacks,r.fp,r.fn,...r.deadlines].join(','))].join('\n')+'\n');
  const stable=save('deterministic.json',{protocol,clips,ledger,routes,n03});
  const summary={clips:clips.length,ambiguous:clips.filter(c=>c.excluded).length,
    replays:ledger.length,probes:Object.values(routes).reduce((n,x)=>n+Object.keys(x).length,0),
    deterministicSHA256:stable};
  save('manifest.json',{...provenance(),...summary,scope:'scripted controls only',
     workSamples:1,lookaheadMs:8,boundary:'simulated block sink',rates:[44100,48000]});
  log(summary);
}

function inspect(root,split,session) {
  assert(['dev','holdout'].includes(split) && session,'Specify dev or holdout, and a distinct session ID');
  const files=readdirSync(root).filter(s=>s.toLowerCase().endsWith('.wav')).sort();
  assert(files.length,'No WAV files in session');
  return files.map(file=>{
    const {audio,...info}=decodeWav(readFileSync(join(root,file)));
    const facts={file,session,split,performance:session+'/'+file,rate:info.rate,
      frames:info.frames,sha256:info.sha256,bits:info.bits,format:info.format};
    return split==='dev'?{...facts,peak:info.peak,rails:info.rails,rms:info.rms}:facts;
  });
}

function execute([cmd,...args]) {
  if (cmd==='demo') return demo(args[0]??'bench-out/demo');
  if (cmd==='probe') {
    const save=writer(args[0]??'bench-out/route');
    for (const rate of [44100,48000]) variants(save,rate);
    save('manifest.json',{...provenance(),scope:'offline wire fixtures only'});
    return log({variants:16});
  }
  if (cmd==='score') {
    const [source,capture,dir,range='48',boundary]=args;
    const ref=readJSON(source),data=readJSON(capture);
    if (!Array.isArray(data)) assert.equal(data.rate,ref.rate,'Capture rate mismatch');
    if (data.kind==='phase2-mpe-v1') assert(!boundary,'Wire schedule cannot be scored as a captured port');
    const events=Array.isArray(data)?data:
      data.kind==='phase2-mpe-v1'?fromWire(data):portEvents(data,boundary);
    const result=score(ref,events,{range:Number(range)});
    if (dir) {
      const save=writer(dir);
      save('score.json',result);
      save('deadlines.svg',graph(result));
      save('manifest.json',{...provenance(),range:Number(range),ref:hashFile(source),capture:hashFile(capture),
        boundary:data.kind==='phase2-mpe-v1'?'scheduled only':boundary??'supplied event delivery times',rate:ref.rate});
    }
    return log(result);
  }
  if (cmd==='replay') {
    const [file,script,dir,block='64',mode='ideal']=args;
    const input=decodeWav(readFileSync(file)), rows=readJSON(script);
    const blocks=block==='variable'?variable:[Number(block)];
    assert(['paced','ideal'].includes(mode) && blocks.every(n=>Number.isInteger(n)&&n>=32&&n<=256));
    assert(rows.every(e=>e.u<input.frames),'Script outside source');
    const run=replay(input.audio,input.rate,scripted(rows),{blocks,trace:true,paced:mode==='paced'});
    const save=writer(dir);
    save('events.json',run.events);
    save('clock.json',run.records);
    save('manifest.json',{...provenance(),boundary:'block sink',mode,
      audio:input.sha256,rate:input.rate,script:hashFile(script),tap:run.tap,cost:run.cost});
    return log({sent:run.events.length,cost:run.cost});
  }
  if (cmd==='inventory') {
    const [root,split,session,output]=args;
    const rows=inspect(resolve(root),split,session);
    audit(rows);
    writeFileSync(output,json(rows),{flag:'wx'});
    return log({session,files:rows.length});
  }
  if (cmd==='audit') {
    assert(args.length>=2,'Supply both session inventories');
    const rows=args.flatMap(readJSON);
    assert(new Set(rows.map(r=>r.split)).size===2,'Need dev and holdout');
    audit(rows);
    return log({files:rows.length,crossPartitionDuplicates:0});
  }
  if (cmd==='mix') {
    const [index,dir]=args, stems=loadStems(index);
    const save=writer(dir),clips=[];
    for (const c of mix(stems)) clips.push(saveClip(save,'mixtures',c));
    save('manifest.json',{...provenance(),parents:hashFile(index),clips});
    return log({mixtures:clips.length});
  }
  throw new Error('Use demo, probe, replay, score, inventory, audit or mix. See bench/README.md.');
}
execute(process.argv.slice(2));
