// Self-contained visual audit. Only specified synthetic traces are read.
import {existsSync,readFileSync,writeFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {decode} from './score.mjs';

const name=process.argv[2];
assert(name && /^[\w-]+$/.test(name));
const dir=join('bench-out',name);
const {sources}=JSON.parse(readFileSync(join(dir,'index.json')));
const attacks=process.argv.includes('--attacks');
const bass=process.argv.includes('--bass');
const duet=process.argv.includes('--duet');
const methods=duet?
  [['riseBank','Bass prediction'],['pairJoint','Both strings']]:bass?
  [['verifiedStrike','Single delay'],['riseBank','Harmonic fit'],['driftBank','Drift correction']]:attacks?
  [['phaseReset','Phase reset'],['relativeStrike','Immediate'],['verifiedStrike','Confirmed']]:
  [['control','Prior detector'],['combinedMotion','Relative phase'],['phaseReset','Phase reset']];
const cases=duet?[
  ['restart_36_19_-15','Mute and return','G3 stops for 34 ms. Look for a release followed by a new note while the low C continues.'],
  ['repick_43_19_-21','Quiet re-pick','A second, overlapping upper attack starts around 410 ms. Check that the bass keeps its original voice.'],
  ['glidePick_37_112_12','Re-pick in motion','The upper note moves down in pitch. A second pick at 290 ms should end only its first voice.'],
  ['bassDip_36_19_-15','Bass dip','The bass briefly drops in level and recovers. Neither string should start again.'],
  ['upperMute_36_19_-15','Upper mute','Only G3 ends at the change. The blue line should continue without a new stroke.'],
  ['bassPick_36_19_-15','Bass re-pick','C2 is picked again while G3 keeps ringing. Both strings should finish in their original registers.'],
  ['ring_36_12_-15','Missed octave','A false neighbouring note starts before the intended C3. The correct two-string model never gets established.']
]:bass?[
  ['bassStiff_36_12_-18_high','Quiet octave','The bass has stretched partials. A quieter C3 enters at 215 ms and should stop before C2.'],
  ['complete_36_19_-18_low','Quiet G3','Both strings have stretched partials and different pick positions. The upper should survive the bass mute.'],
  ['plainEntry_36_8719_12','Steady bass','The second note is a C3 above a sustained C2. Compare this with the next two tabs.'],
  ['movingEntry_36_8719_12','Moving bass','C2 now has light vibrato. The last row allows a small timing correction shared by all the bass harmonics.'],
  ['changeEntry_36_8719_12','After a swell','The even bass harmonics rise before C3 enters. Check both the attack and how long the upper lasts.'],
  ['lowerThird_36_1601','Third string','C3 and G3 ring together. C2, marked in orange, really does join them at 423 ms.']
]:attacks?[
  ['glidePick_36_147_12','Pick during a bend','Both strings keep their pitch trajectories. Watch for the second upper attack at 344 ms.'],
  ['grid_48_150_0_upper','Upper mute','When the octave ends at 750 ms, only the bass should continue. Compare the extra attack in the middle row.'],
  ['wavering_45_67_19','Vibrato','There is one upper attack at 218 ms. Subsequent motion should stay on that voice.'],
  ['picks_55_60_0','Damped repeats','Five separate G3 attacks sit over one uninterrupted C2. Each upper note ends 12 ms before the next pick.'],
  ['flutterHold_36_91_7','Fifth over C2','The upper string changes pitch without a fresh attack. This interval was particularly vulnerable to interference.'],
  ['glidePick_37_112_12','Difficult entry','The upper string has a second attack and a falling pitch. The strings have slightly stretched partials.']
]:[
  ['upperBend_50_3_-15_hi','Upper bend','Listen for the equivalent of one sustained high note. Each new vertical stroke marks a new MIDI attack.'],
  ['fade_50_2_-6_hi','Faster decay','The upper string fades faster and stops first. Compare the ends of the three output lines with the reference.'],
  ['tail_48_79_8','Ringing picks','Five upper picks are spaced 79 ms apart. Each starts while the previous tail still sounds.'],
  ['sustain_55_tremolo','Tremolo','The high note changes in level. There should be only one upper attack.'],
  ['samePhase_36_92_12','Same phase','Every upper pluck starts at the same harmonic phases. The second and fourth strokes are quieter.'],
  ['newPhase_36_92_12','Varied phase','The five attacks share the previous timing and levels. Only the phases change.']
];
function read(method,id){
  for(const s of sources){
    if(!['strings','transfer','gestures','crossings','fixed','audit','overlap','factors','proofs','decays'].includes(s.mode)) continue;
    assert(/^[\w-]+$/.test(s.name));
    const file=join('bench-out',s.name,method+'_'+id+'.json.gz');
    if(existsSync(file)){
      const t=JSON.parse(gunzipSync(readFileSync(file)));
      assert(t.input.split==='synthetic' && t.input.id===id && t.input.rate===48000);
      return t;
    }
  }
  throw Error('Missing 48 kHz trace for '+method+' '+id);
}
const round=x=>Math.round(x*10)/10;
function panel([id,title,hint],index){
  const rows=methods.map(([m,label])=>({label,...read(m,id)}));
  const {input}=rows[0];
  const {rate,frames}=input,top=input.notes[1].key;
  const x=t=>round(172+734*t/frames);
  const grid=[];
  for(let ms=0;ms<frames*1000/rate;ms+=100){
    const left=x(ms*rate/1000);
    grid.push(`<path d="M${left} 10V432" stroke="#e1e6e8"/><text x="${left}" y="455" text-anchor="middle">${ms}</text>`);
  }
  const notes=input.notes.map(n=>({start:n.on,end:n.off,key:n.key,points:n.curve??[[n.on,n.key]]}));
  const charts=[{label:'Played',parts:notes},...rows.map(({label,events,input:ref})=>{
    assert.equal(ref.pcmHash,input.pcmHash);
    return {label,parts:decode(events).voices.map(v=>({start:v.d,end:v.off??frames,key:v.key,points:v.points}))};
  })];
  for(const [i,{label,parts}] of charts.entries()){
    const y=i*106+75;
    grid.push(`<text class="name" x="4" y="${y-25}">${label}</text>
      <text x="4" y="${y-5}">${parts.length} starts</text>
      <path d="M170 ${y+34}H914" stroke="#bcc7ce"/>`);
    for(const n of parts){
      const upper=Math.abs(n.key-top)<3;
      const bass=Math.abs(n.key-input.notes[0].key)<3;
      const base=upper?top:bass?input.notes[0].key:n.key;
      const color=upper?'#087563':bass?'#244f97':'#b0472d';
      const height=p=>round(y+(upper?-31:bass?11:-7)-Math.max(-1,Math.min(2,p-base))*13);
      const line=n.points.filter(([t])=>t<=n.end);
      if(!line.length) continue;
      const y0=height(line[0][1]);
      let d=`M${x(n.start)} ${y0}`;
      for(const [t,p] of line) d+='H'+x(t)+'V'+height(p);
      d+='H'+x(n.end);
      grid.push(`<g stroke="${color}" fill="none"><title>MIDI ${round(n.key)}, ${round(n.start*1000/rate)} to ${round(n.end*1000/rate)} ms</title>
        <path d="${d}" stroke-width="3"/><path d="M${x(n.start)} ${y0-8}v16" stroke-width="3"/></g>`);
    }
  }
  if(duet){
    const trace=rows.at(-1).trace.filter(t=>t.duet);
    grid.push('<text class="name" x="4" y="370">Evidence</text>',
      '<text fill="#a6422c" x="4" y="392">Bass error</text>',
      '<text fill="#087563" x="4" y="413">Upper level</text>');
    if(!trace.length) grid.push('<text x="185" y="392">No eligible pair</text>');
    for(const [color,get] of [['#a6422c',d=>d.root?.error],['#087563',d=>d.partials?.relative]]){
      let last=-Infinity,d='';
      for(const t of trace){
        const value=get(t.duet);
        if(!Number.isFinite(value)) continue;
        d+=(t.u-last>.005*rate?'M':'L')+x(t.u)+' '+round(426-78*Math.min(1,value));
        last=t.u;
      }
      if(d) grid.push('<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="1.7"/>');
    }
    grid.push('<path d="M170 426H914" stroke="#bcc7ce"/>');
  }
  return `<section id="case-${index}" ${index?'hidden':''}><h2>${title}</h2><p>${hint}</p>
  <div class="plot"><svg role="img" aria-label="${title} note histories by method" viewBox="0 0 930 477">${grid.join('')}<text x="4" y="455">Time in ms</text></svg></div>
  ${duet?'<p class="code">Evidence for the two-string model, 0 to 1. Orange shows relative error in bass harmonics, capped at 1. Green shows the mean level of selected upper harmonics relative to their starting peaks. Gaps indicate unavailable evidence.</p>':''}
  <table><thead><tr><th>Detector</th><th>By 30 ms</th><th>Extra</th><th>Missed</th><th>Early / late Off</th></tr></thead><tbody>
  ${rows.map(({label,result:r})=>`<tr><th>${label}</th><td>${r.curve[4].count} / ${r.attacks}</td><td>${r.fp}</td><td>${r.fn}</td><td>${r.tags.earlyOff} / ${r.tags.lateOff}</td></tr>`).join('')}</tbody></table>
  <p class="code">${id} · 48 kHz · 64 samples · simulated scheduling</p></section>`;
}
const html=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PitchtoMidiEngine · Voice traces</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f4;color:#132b32;font:16px/1.45 system-ui,sans-serif}main{max-width:1060px;margin:auto;padding:3vw}header{font-size:13px;letter-spacing:.1em;text-transform:uppercase;color:#34616a}h1{font-size:clamp(26px,4vw,40px);letter-spacing:-.04em;margin:.15em 0 .5em}h2{font-size:22px;margin:0}p{margin:.25em 0 1em}nav{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:18px}button{font:inherit;font-size:14px;padding:8px 13px;cursor:pointer;color:inherit;background:white;border:1px solid #c1cfd2;border-radius:7px}button[aria-pressed=true]{background:#183b40;color:white}section{background:white;border-radius:14px;padding:2.4%;border:1px solid #d7e1df}.plot{overflow-x:auto}svg{width:100%;min-width:695px}text{font:13px system-ui;fill:#506471}text.name{font-size:16px;font-weight:600;fill:#183b40}table{border-collapse:collapse;text-align:right;width:100%;font-size:14px}td,th{padding:8px;border-bottom:1px solid #e1e6e8}th:first-child{text-align:left}.code{font-size:12px;color:#5f7078;margin:16px 0 0}.key{font-size:14px}b{color:#244f97}b:first-child{color:#087563}b:last-child{color:#b0472d}
</style><main><header>PitchtoMidiEngine &nbsp; / &nbsp; Phase 4 &nbsp; / &nbsp; Synthetic replay</header><h1>Which attacks reached the output?</h1>
<nav>${cases.map(([,title],i)=>`<button aria-controls="case-${i}" aria-pressed="${i===0}">${title}</button>`).join('')}</nav>
<p class="key"><b>Upper</b> · <b>Bass</b> · <b>Other pitch</b> &nbsp; | &nbsp; Strokes mark starts. Height shows pitch movement within each register. Hover over a line for timing.</p>
${cases.map(panel).join('')}</main>
<script>const buttons=document.querySelectorAll('button');buttons.forEach(b=>b.onclick=()=>buttons.forEach(t=>{t.setAttribute('aria-pressed',String(t===b));document.getElementById(t.getAttribute('aria-controls')).hidden=t!==b;}));</script></html>`;
writeFileSync(join(dir,duet?'duet-traces.html':bass?'bass-traces.html':attacks?'attack-traces.html':'voice-traces.html'),html,{flag:'wx'});
