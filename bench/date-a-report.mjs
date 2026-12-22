// Single-file local diagnostics. No audio or remote dependencies.
import {readJSON} from './audio.mjs';
import {join} from 'node:path';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const folder=process.argv[2]??'date-A';
assert(/^[A-Za-z0-9_-]+$/.test(folder));
const root=join('bench-out',folder);
const {pairs,ranges,early,phase,summary,delayed}=readJSON(join(root,'inspection.json'));
const html=[];
const teal='#137264',rust='#b44222',ink='#182d39';
const label=(x,y,v,anchor='start',fill=ink)=>`<text x="${x}" y="${y}" text-anchor="${anchor}" fill="${fill}">${v}</text>`;
const line=(x,y,a,b,c,w=1)=>`<line x1="${x}" y1="${y}" x2="${a}" y2="${b}" stroke="${c}" stroke-width="${w}"/>`;
const svg=(height,body)=>`<svg viewBox="0 0 880 ${height}" xmlns="http://www.w3.org/2000/svg">${body}</svg>`;
html.push(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PitchtoMidiEngine · NST date A</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:980px;padding:4vw 3vw;background:#f7f7f3;color:#182d39;font:17px/1.55 system-ui}
header{border-top:5px solid #137264}small{font-size:13px;letter-spacing:.12em;font-weight:700;color:#137264}
h1,h2{line-height:1.16;letter-spacing:-.025em;margin:.5em 0}h1{font-size:clamp(26px,4.8vw,48px)}
section{padding:24px;margin:20px 0;background:white;border:1px solid #dddeda;break-inside:avoid}
p{max-width:80ch}svg{display:block;width:100%;font-size:15px;font-variant-numeric:tabular-nums}
aside,footer{font-size:14px;color:#485d62}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{text-align:right;border-bottom:1px solid #dddeda;padding:6px 9px}td:first-child,th:first-child{text-align:left}
@media(max-width:600px){section{padding:10px}table{font-size:13px}td,th{padding:4px}}
</style><header><p><small>PITCHTOMIDIENGINE  /  PHASE 2  /  NST DATE A</small></p>
<h1>When adding a note makes a frequency quieter</h1>
<p>On all 15 isolated low C attacks, the octave component was stronger than the fundamental at every sampled window. Adding a real octave could still make that component fall.</p></header>
<section><small>01 / PLAYED PAIRS</small><h2>Change around the upper entry</h2>
<p>Dots show the change at the shared frequency between two 250 ms windows. Lines show the spread across nine window and timing choices. Rust marks a decrease. Each row is one performance.</p>`);
const x=db=>400+28*db;
let chart='';
for(let k=-8;k<=12;k+=2) {
  chart+=line(x(k),30,x(k),478,k===0?ink:'#e4e7e6',k===0?1.6:1);
  chart+=label(x(k),20,k,'middle');
}
pairs.forEach((p,i)=>{
  const y=52+i*35+(i>=6?19:0),v=p.sharedChangeDB,r=ranges.find(t=>t.id===p.id);
  const color=v<0?rust:teal;
  chart+=label(6,y+5,p.id+'  '+(p.upper===48?'C3':'G3'));
  chart+=line(x(r.min),y,x(r.max),y,color,4);
  chart+=`<circle cx="${x(v)}" cy="${y}" r="6" fill="${color}" stroke="white"/>`;
  chart+=label(860,y+5,(v>0?'+':'')+v.toFixed(2)+' dB','end',color);
});
html.push(svg(490,chart));
html.push(`<aside>Fixed frequencies 130.81 Hz and 196.22 Hz. Each window ends or starts 100 ms from a provisional cue. The spread measures sensitivity to 100, 250 and 400 ms windows with −20, 0 and +20 ms cue shifts. The ranges are descriptive.</aside></section>
<section><small>02 / CONTROLLED MIXTURES</small><h2>Same notes and levels, different timing</h2>
<p>C2 take N01-11 and C3 take N02-09. The upper is 6 dB lower by isolated first-100-ms RMS. Only its start time changes. Each bar compares the mixture with the same bass alone, 50–300 ms after the upper entry.</p>`);
const example=phase.find(p=>p.ids[0]==='N01-11' && p.key===48 && p.level===-6);
const y=db=>116-17*db;
let bars='';
for(const k of [-6,-4,-2,0,2,4]) {
  bars+=line(72,y(k),858,y(k),k===0?ink:'#e4e7e6')+label(60,y(k)+5,k+' dB','end');
}
example.changes.forEach((r,i)=>{
  const left=80+49*i,v=r.changeDB;
  bars+=`<rect x="${left}" y="${Math.min(y(0),y(v))}" width="31" height="${Math.abs(17*v)}" fill="${v<0?rust:teal}"/>`;
  bars+=label(left+15,y(v)+(v<0?17:-7),v.toFixed(1),'middle');
  if(i%2===0) bars+=label(left+15,273,(r.lag/48).toFixed(2),'middle');
});
html.push(svg(310,bars+label(440,303,'Upper entry after bass attack (ms)','middle')));
html.push(`<aside>Relative timing spans less than one C3 period. The same note can reinforce or partially cancel a bass harmonic. This demonstrates a possible cause without assigning causation to an individual live take.</aside></section>
<section><small>03 / FIRST 100 MS</small><h2>What the total level misses</h2>
<p>Each checkpoint compares total RMS from the upper cue through that time against the identical bass alone. The 256 combinations reuse just two groups of stems.</p>
<table><thead><tr><th>Window</th><th>Level fell</th><th>Change within ±0.5 dB</th><th>Cases</th></tr></thead><tbody>`);
for (const ms of [10,20,30,50,80,100]) {
  const group=early.filter(r=>r.ms===ms);
  const count=f=>group.filter(f).length;
  const cell=v=>`<td>${v} (${Math.round(v*100/group.length)}%)</td>`;
  html.push(`<tr><td>${ms} ms</td>${cell(count(r=>r.changeDB<0))}${cell(count(r=>Math.abs(r.changeDB)<.5))}<td>${group.length}</td></tr>`);
}
const drops=offset=>delayed.filter(r=>r.offset===offset && r.changeDB<0).length;
html.push(`</tbody></table><p>Moving the 30 ms window 15 or 30 ms later reduces the number of decreases from ${drops(0)} to ${drops(15)} and ${drops(30)} respectively. Cue timing matters.</p>
<p>Include both the played pairs and phase-shifted controls in later tests. A required rise in one frequency or total level could suppress a genuine note.</p>
<aside>Counts overlap. The offsets inherit uncertainty from provisional attack cues. No detector was evaluated. Do not convert these counts to a tracker miss rate.</aside></section>
<footer>One development session · ${summary.reviewCues} provisional cues · ${summary.replays} replay checks · holdout untouched</footer></html>`);
writeFileSync(join(root,'findings.html'),html.join('\n'),{flag:'wx'});
