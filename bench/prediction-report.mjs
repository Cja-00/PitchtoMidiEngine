// Render a standalone comparison. No waveform data or external resources.
import {join} from 'node:path';
import {readFileSync,writeFileSync} from 'node:fs';
import {readJSON} from './audio.mjs';
import assert from 'node:assert/strict';

const [summary,...directories]=process.argv.slice(2);
assert(directories.length && [summary,...directories].every(v=>/^[\w-]+$/.test(v)));
const root=join('bench-out',summary);
function csv(folder,name){
  const [h,...lines]=readFileSync(join(folder,name+'.csv'),'utf8').trim().split(/\r?\n/);
  const keys=h.split(',');
  return lines.map(l=>Object.fromEntries(l.split(',').map((s,i)=>[keys[i],s===''?null:isNaN(+s)?s:+s])));
}
const active=csv(root,'active').filter(r=>r.mode==='fixed');
const offsets=csv(root,'offset').filter(r=>r.mode==='fixed');
const paired=[],intervals=[];
let source;
for(const name of directories){
  const dir=join('bench-out',name);
  const info=readJSON(join(dir,'summary.json'));
  if(source) assert.deepEqual(info.inputs,source);
  source=info.inputs;
  paired.push(...csv(dir,'paired'));
  for(const row of info.rows.filter(r=>!r.key && !r.db)){
    assert(!intervals.some(r=>r.method===row.method));
    intervals.push(row);
  }
}
for(const a of intervals){
  const g=paired.filter(r=>r.method===a.method);
  assert(g.length===180 && g.reduce((s,r)=>s+r.clean30,0)===a.clean30);
}
// A displayed cell counts only clean, timely entries with an uninterrupted
// previously delivered bass in both branches. Collapse by level or key locally.
const data={active,offsets,paired:paired.map(({id,key,method,half,db,withBass30})=>
  [Number(id.slice(-2)),key,method,half,db,withBass30])};
const html=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PitchtoMidiEngine • New attacks over a ringing string</title>
<style>
body{background:#f6f6f1;color:#142e38;max-width:1050px;margin:auto;padding:3.5vw;font:16px/1.5 system-ui}
header{border-top:6px solid #166757}small{font-weight:700;letter-spacing:.13em;color:#166757}
h1,h2{letter-spacing:-.035em;line-height:1.14;margin:.45em 0}
h1{font-size:clamp(28px,4vw,46px)}p{max-width:83ch}
section{padding:22px;background:#fff;margin:1.4em 0;border:1px solid #dde2dc}
select{font:inherit;padding:.25em;background:white;color:inherit;border:1px solid #b4c6c4}label{display:inline-block;margin:0 12px 8px 0}
table{border-collapse:collapse;font-variant-numeric:tabular-nums;min-width:100%;white-space:nowrap}
th,td{border-bottom:1px solid #d8deda;padding:.45em .65em;text-align:right}th:first-child,td:first-child{text-align:left}
.scroll{overflow-x:auto}.bar{width:36%}i{background:#13705a;display:block;height:13px}tr:nth-child(2) i{background:#b84d2d}
aside,footer{font-size:14px;color:#465e66;margin:1em 0}.em{font-weight:650}
</style>
<header><p><small>PITCHTOMIDIENGINE / PHASE 4 / DEVELOPMENT</small></p><h1>Can a quiet note be heard over a ringing string?</h1>
<p>A repeating waveform lets us predict the next few milliseconds of a held note. Subtracting a delayed copy can reveal the pattern of a new pluck even when a shared harmonic gets quieter.</p></header>
<section><small>01 / REAL BASS · GENERATED UPPER</small><h2>Same bass, with and without an upper note</h2>
<p>Each trial adds C3 or G3 to an isolated guitar C2. A hit needs one correct new start within 30 ms, no other new start through 80 ms, a quiet control window and the same bass ID still active after 100 ms.</p>
<label>Upper <select id="key"><option value="0">Both</option><option value="48">C3</option><option value="55">G3</option></select></label>
<label>Level <select id="level"><option value="0">All</option><option value="-6">−6 dB</option><option value="-12">−12 dB</option><option value="-18">−18 dB</option></select></label>
<label>Timing <select id="phase"><option value="2">Both</option><option value="0">Original</option><option value="1">½ cycle later</option></select></label>
<div class="scroll" id="real"></div><aside>All 180 combinations share 15 recorded bass takes in one session. The upper uses two timing offsets. These are controlled additions. Naturally played pairs still require independent labels.</aside></section>
<section><small>02 / EXACT SYNTHETIC REFERENCES</small><h2>Timing of the upper attack</h2>
<label>Sample rate <select id="rate"><option value="48000">48 kHz</option><option value="44100">44.1 kHz</option></select></label>
<p>Each column contains 16 combinations of two pitches, four levels and two mute orders. A negative offset means the upper arrived first. A joint success requires a correctly matched bass and timely upper that both last through the intended overlap.</p><div class="scroll" id="grid"></div>
<h2>Overall cost of the mistakes</h2><div class="scroll" id="whole"></div>
<aside>The 110 active clips include 233 attacks and 100 pairs. The 80-case grid above is a subset. Clean starts exclude wrong first guesses. Low false-start counts can hide misses and early releases.</aside></section>
<footer>Simulated 64-sample blocks and one sample of work. This is a development diagnostic. No live latency, holdout or player-accuracy claim.</footer>
<script>
const {active,offsets,paired}=§;
const names={guardedRaw:'Direct waveform',guardedDelay:'Delayed copy',guardedTable:'Held waveform table',softer:'Less high-frequency emphasis',softStrict:'Lower emphasis + stricter match',precise:'Fractional lag + independent partials',aligned:'Aligned delay',softAligned:'Lower emphasis + alignment',loss:'Signed release',softLoss:'Lower emphasis + signed release',locked:'Separate simultaneous series'};
Object.assign(names,{settled:'Protected release',refined:'Protected + fractional',combined:'Combined',softCombined:'Combined + lower emphasis'});
const $=id=>document.getElementById(id);
function table(id,header,rows){
 $(id).innerHTML='<table><tr>'+header.map(c=>'<th>'+c+'</th>').join('')+'</tr>'+
 rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</table>';
}
function draw(){
 const k=+$('key').value,d=+$('level').value,p=+$('phase').value,rate=+$('rate').value;
 const keys=Object.keys(names);
 const a=paired.filter(x=>(!k||x[1]===k)&&(!d||x[4]===d)&&(p===2||x[3]===p));
 table('real',['Comparison','Hits','Share',''],keys.filter(m=>a.some(x=>x[2]===m)).map(m=>{
   const b=a.filter(x=>x[2]===m),n=b.reduce((s,x)=>s+x[5],0),percent=Math.round(100*n/b.length);
   return [names[m],n+' / '+b.length,percent+'%','<div style="width:185px"><i style="width:'+percent+'%"></i></div>'];
 }));
 const available=keys.filter(m=>active.some(x=>x.method===m&&x.rate===rate));
 table('grid',['Comparison','−30 ms','Together','+30 ms','+150 ms','+500 ms'],available.map(m=>
   [names[m],...[-30,0,30,150,500].map(t=>offsets.find(x=>x.rate===rate&&x.method===m&&x.offset===t).pairHits)]));
 table('whole',['Comparison','Clean 30 ms','Pairs','Misses','Extras/min','Early Off','Late Off'],available.map(m=>{
   const r=active.find(x=>x.rate===rate&&x.method===m);
   return [names[m],r.clean30,r.pairHits,r.fn,r.fpMinute.toFixed(1),r.early,r.late];
 }));
}
for(const el of document.querySelectorAll('select'))el.onchange=draw;
draw();
</script></html>`;
writeFileSync(join(root,'findings.html'),html.replace('§',JSON.stringify(data).replaceAll('<','\\u003c')),{flag:'wx'});
