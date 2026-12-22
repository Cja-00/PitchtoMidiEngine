// Offline driver. The stream receives only the current audio block and its index.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {join} from 'node:path';
import os from 'node:os';
import {sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {continuation,configurations} from './continuation.mjs';
import {trials} from './trials.mjs';
import {cards} from './cards.mjs';
import {score,decode} from './score.mjs';
import {replay,schedules} from './replay.mjs';

const [mode,name,...args]=process.argv.slice(2);
assert(['fixed','dev','cost','stress','overlap','challenge','interference','strings','transfer','audit','gestures','crossings','factors','arrivals','proofs','decays','sustains','rebuilds'].includes(mode) && /^[\w-]+$/.test(name));
const config={...configurations};
const modules=['prediction-run','continuation','trials','synthetic','replay','score','cards','audio','stems','inspection'];
let stream=continuation;
if(args.includes('--extension')){
  const extra=await import('./prediction-plus.mjs');
  Object.assign(config,extra.variants);
  modules.push('prediction-plus','evidence');
  stream=extra.stream;
}
if(args.includes('--articulation')){
  const extra=await import('./articulation.mjs');
  Object.assign(config,extra.variants);
  modules.push('articulation','shared','prediction-plus','evidence');
  stream=extra.stream;
}
const paired=args.includes('--duet');
const bass=args.includes('--bass')||paired;
const attacks=args.includes('--attacks')||bass;
const motion=args.includes('--strings')||attacks;
if(motion){
  const extra=await import('./independence.mjs');
  Object.assign(config,extra.variants);
  modules.push('independence','articulation','shared','prediction-plus','evidence');
  stream=extra.stream;
}
if(attacks){
  const extra=await import('./excitation.mjs');
  Object.assign(config,extra.variants);
  modules.push('excitation');
  stream=extra.stream;
}
if(bass){
  const extra=await import('./bass-prediction.mjs');
  Object.assign(config,extra.variants);
  modules.push('bass-prediction','duet','partial-life');
  stream=extra.stream;
}
const selected=args.filter(v=>!['--extension','--articulation','--strings','--attacks','--bass','--duet'].includes(v));
const keys=selected.length?selected:Object.keys(config);
assert(keys.length===new Set(keys).size && keys.every(k=>Object.hasOwn(config,k)));
const stress=mode==='stress'?(await import('./prediction-stress.mjs')).stress:null;
if(stress) modules.push('prediction-stress');
const extraTiming=mode==='cost' && (args.includes('--articulation') || motion);
const strings=['transfer','audit','gestures','crossings'].includes(mode)?(await import('./string-cases.mjs'))[mode]:
  (mode==='strings'||(extraTiming&&motion))?(await import('./string-cases.mjs')).strings:null;
if(strings) modules.push('string-cases','separation-challenge','overlap-cases');
const entries=['factors','arrivals','proofs'].includes(mode)?(await import('./bass-cases.mjs'))[mode]:null;
const bassTiming=mode==='cost' && bass?(await import('./bass-cases.mjs')).proofs:null;
if(entries || bassTiming) modules.push('bass-cases','overlap-cases');
const overlaps=(mode==='overlap'||extraTiming)?(await import('./overlap-cases.mjs')).overlaps:null;
if(overlaps) modules.push('overlap-cases');
const challenge=mode==='challenge'?(await import('./separation-challenge.mjs')).challenge:null;
if(challenge) modules.push('overlap-cases','separation-challenge');
const interference=mode==='interference'?(await import('./line-cases.mjs')).interference:null;
if(interference) modules.push('line-cases');
const decays=['decays','sustains','rebuilds'].includes(mode)||(mode==='cost'&&paired)?
  (await import('./duet-cases.mjs'))[mode==='cost'?'decays':mode]:null;
if(decays) modules.push('duet-cases');
const root=join('bench-out',name);
mkdirSync(root);
const save=(file,content)=>{
  const txt=JSON.stringify(content);
  writeFileSync(join(root,file),file.endsWith('.gz')?gzipSync(txt):txt,{flag:'wx'});
};
const manifest={mode,node:process.version,platform:os.release(),cpu:os.cpus()[0].model,
  code:Object.fromEntries(modules.map(n=>[n,sha(readFileSync(new URL('./'+n+'.mjs',import.meta.url)))])),
  config:Object.fromEntries(keys.map(n=>[n,config[n]])),inputs:[]};
const table=[];
const timingCases=new Set(['silence','S01-48-upper','S02-bend','dense','repeats']);
const motionTraces=['upperBend_36_2_-6_hi','upperBend_50_3_-15_hi','lowerBend_43_3_-15_lo','detune_43_2_-15_hi',
  'fade_50_2_-6_hi','one_36_evenFade','tail_48_79_8','sustain_55_flutter','comb_43_12_-6_lo',
  'samePhase_36_92_12','newPhase_36_92_12','vibrato-36','sustain_48_bend','sustain_55_tremolo'];
if(strings) for(const id of motionTraces) timingCases.add(id);
if(bassTiming) for(const id of ['plainEntry_36_8719_12','movingEntry_36_8719_12',
  'changeEntry_36_8719_12','changeOnly_36_8719_12','lowerThird_36_1601']) timingCases.add(id);
if(extraTiming) for(const id of ['S02-range','S02-noise','grid_48_0_-12_upper',
  'sameBand_36_12_-12_hi','picks_48_85_0','picks_48_85_1']) timingCases.add(id);
const pairTraces=['repick_36_12_-15','upperMute_36_12_-15','ring_36_12_-15',
  'carry_47_19_-10','stopHigh_47_19_-10','stopLow_47_19_-10','liftHigh_47_19_-10','pickHigh_47_19_-10',
  'bassMute_36_12_-15','dip_36_12_-15','fade_36_12_-15','softPick_36_12_-15',
  'bassPick_36_12_-15','restart_36_12_-15','repick_43_19_-21',
  'bassPick_36_19_-15','bassDip_36_19_-15','upperMute_36_19_-15','restart_36_19_-15',
  'dip_36_19_-15','latePick_36_12_-9','longRing_36_12_-9','lateMute_36_12_-9'];
if(decays) for(const id of ['upperMute_36_19_-15','bassDip_36_19_-15','bassPick_36_19_-15',
  'repick_43_19_-21','restart_36_19_-15']) timingCases.add(id);
const keep=new Set([...pairTraces,'S01-timbre','S01-48-upper','S02-bend','S02-range','dense','repeats',
  'entry_40_45131_12_-24','entry_36_93841_12_-18','entry_40_93841_12_-24',
  'swellPick_37_91_5','flutterPick_37_114_12','swellPick_47_154_19',
  'comb_43_12_-6_hi_26017','restricted_36_12_-12_hi_26017',
  'bassStiff_36_12_-18_high','complete_36_19_-18_low','harmonic_36_12_-18_high',
  'complete_43_12_-12_low','upperStiff_36_12_-18_high','alone_36_high_0.00007_0',
  'plainEntry_36_8719_12','movingEntry_36_8719_12','changeEntry_36_8719_12',
  'evenChange_36_45131','entry_36_93841_19_-24','lowerThird_36_1601',
  'flutterPick_36_91_12','glidePick_43_147_19','flutterHold_36_91_12','glideHold_43_147_19',
  'fixedPick_45_67_7','wavering_45_67_19','N03-B1',
  'glidePick_37_112_12','glideHold_37_112_12','glidePick_36_147_12','flutterHold_36_91_7',
  'grid_48_150_0_upper','grid_48_150_-6_upper',
  'fixedPick_38_67_12','changedPick_45_101_19','wavering_38_67_12','N07-02','N02-10','Z01-02-scrape',
  'grid_48_0_-12_upper','grid_55_500_-18_bass','N03-B3','N04-03','N07-01','B01-02','Z01-01-clicks',
  'single-36-even','sameBand_36_12_-12_hi','plucked_36_12_-6_hi','picks_48_85_1','picks_55_60_0',
  'picks_48_85_0','beat-36','grid_55_-30_-18_upper','noise-36-hum60','S02-noise',
  'line_strong_60_36_0.018','line_rich_60_36_0.09','N05-01','N06-05','Z01-01-scrape',...motionTraces]);
function run(audio,ref,slice){
  const {id,rate,frames}=ref;
  const timed=mode==='cost',dev=mode==='dev';
  if(timed && !timingCases.has(id)) return;
  const input={...ref,pcmHash:digest(audio),slice};
  manifest.inputs.push(input);
  for(const blocks of timed?schedules():[[64]]) for(const method of keys){
    const trace=[];
    const verbose=!timed && keep.has(id) && rate===48000;
    const inspect=!!entries && ref.notes.length>1;
    const engine=stream(rate,config[method],verbose||inspect?f=>trace.push(f):null);
    const r=replay(audio,rate,engine,{blocks,measured:timed,work:timed?0:1});
    const {events}=r;
    assert.equal(r.tap,input.pcmHash);
    const starts=events.filter(e=>e.type==='on');
    const voices=decode(events);
    assert.equal(voices.issues.length,0,id);
    if(config[method].exclusive){
      const held=new Map();
      for(const e of events){
        if(e.type==='on'){
          assert(!held.has(e.key),id+' occupied key '+e.key);
          held.set(e.key,e.id);
        }else if(e.type==='off'){
          assert.equal(held.get(e.key),e.id,id+' unexpected release');
          held.delete(e.key);
        }
      }
    }
    const row={id,rate,slice,method,frames,seconds:frames/rate,hash:sha(JSON.stringify(events)),
      starts:starts.length,open:voices.open};
    let result;
    if(timed) row.cost=r.cost;
    // Evaluate the first entry after replay. No labels enter the observer.
    if(inspect){
      const n=ref.notes[1];
      const attempts=trace.filter(f=>f.reason && f.u>=n.on && f.u<n.on+.030*rate &&
        f.q && Math.abs(f.q.pitch-n.key)<=.5);
      row.entry={proposal:attempts.length,periodic:attempts.filter(f=>f.q.error<=.14).length,
        eligible:attempts.filter(f=>['eligible','continuous','on'].includes(f.reason)).length,
        rejected:attempts.filter(f=>f.reason==='continuous').length};
    }
    if(dev){
      // Only a navigation diagnostic. No association, timing or release score.
      row.near=ref.cues.map(q=>({key:q.key,at:q.at,n:starts.filter(e=>
        e.d>=q.at-.05*rate && e.d<q.at+.12*rate && e.key===q.key).length}));
      row.group=ref.card==='Z01'?id.split('-')[2]:ref.card;
    }else{
      const s=score(ref,events);
      result=s;
      const expr=s.expression;
      Object.assign(row,{attacks:s.attacks,tp:s.tp,fp:s.fp,fn:s.fn,
        timely:s.curve.map(c=>c.count),clean:s.curve.map(c=>Math.round((c.cleanFraction??0)*s.attacks)),
        pairN:ref.notes.length===2?s.joint.eligible:0,pairHits:ref.notes.length===2?s.joint.success:0,
        notes:s.perNote.map(n=>({...n,key:ref.notes.find(x=>x.id===n.id).key})),tags:s.tags,
        pitch95:expr.p95AbsCents,motion:expr.motionRmsCents,stillMax:expr.stillMaxCents,
        observed:expr.observedFrames,valid:expr.validFrames,swaps:expr.swaps});
    }
    if(verbose || dev) save(method+'_'+id+'.json.gz',{input,method,events,result,trace});
    table.push(row);
  }
  if(manifest.inputs.length%50===0) console.log('Completed',manifest.inputs.length);
}
if(mode==='dev'){
  for(const {audio,meta} of cards()) run(audio,meta,'dev');
}else for(const rate of [48000,44100]){
  const sources=extraTiming?[trials,overlaps,...(strings?[strings]:[]),...(bassTiming?[bassTiming]:[]),...(decays?[decays]:[])]:
    [decays??entries??strings??interference??challenge??overlaps??stress??trials];
  for(const source of sources) for(const {audio,ref,slice} of source(rate)) run(audio,ref,slice);
}
save('manifest.json',manifest);
save('rows.json.gz',table);
console.log({mode,inputs:manifest.inputs.length,rows:table.length,digest:sha(JSON.stringify(table))});
