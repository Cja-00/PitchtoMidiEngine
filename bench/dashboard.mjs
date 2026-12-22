// Standalone local plot. Only aggregate numeric results for synthetic fixtures.
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [fixed,policy,challenge]=process.argv.slice(2);
function csv(name){
  assert(/^[\w-]+$/.test(name));
  const [keys,...lines]=readFileSync(join('bench-out',name,'report','active.csv'),'utf8').trim().split(/\r?\n/);
  const names=keys.split(',');
  return lines.map(line=>Object.fromEntries(line.split(',').map((x,i)=>[names[i],x])));
}
const data=[...csv(fixed),...csv(policy),...csv(challenge)].filter(r=>!['silent','base'].includes(r.variant))
  .map(r=>{
    assert(/^[MABC]$/.test(r.method) && /^[a-z0-9]+$/.test(r.variant));
    return [r.method,r.variant,...['rate','threshold','attacks','fp','fpMin','by10','by20','by30','by50',
      'clean30','pairHits','pairN','early','late','tp','fn','octaves','offAbs95'].map(k=>+r[k])];
  });
assert(data.every(r=>r.slice(2).every(Number.isFinite)) && data.length===196);
const page=`<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PitchtoMidiEngine • Fixed methods</title>
<style>
body{font:16px/1.55 system-ui;background:#f5f5ef;color:#16333a;margin:0 auto;padding:3vw;max-width:1050px}
h1,h2{line-height:1.15;letter-spacing:-.035em}h1{font-size:clamp(27px,4vw,44px);margin:.4em 0}
p{max-width:82ch}header{border-top:5px solid #136e65;padding-top:1em}
small{font-weight:700;letter-spacing:.1em;color:#136e65}section{background:white;padding:1.3em;margin-top:1em;border:1px solid #ddd}
select{padding:.4em;background:white;color:#16333a;font:inherit;border:1px solid #9ab4ae;margin-left:.4em}
label{margin-right:1.1em}table{font-variant-numeric:tabular-nums;border-collapse:collapse;width:100%;white-space:nowrap}
td,th{text-align:right;border-bottom:1px solid #ddd;padding:.4em .6em}td:first-child,th:first-child{text-align:left}
.scroll{overflow:auto}svg{width:100%;font:14px system-ui;fill:#16333a}footer{margin-top:1.2em;font-size:14px}
</style><header><small>PITCHTOMIDIENGINE / PHASE 3 AND 4 / DEVELOPMENT</small>
<h1>Can an upper note enter without disturbing the bass?</h1>
<p>No fixed method met the target of one false start per active minute. Each rate covers the same 233 synthetic attacks in 110 active clips. The 100 two-note examples include 80 variations on three synthetic stems. The rate selections repeat the material.</p></header>
<label>Sample rate<select id="rate"><option value="48000">48 kHz</option><option value="44100">44.1 kHz</option></select></label>
<label>Support threshold<select id="threshold"></select></label>
<label>Method<select id="method"><option value="C">C · Joint</option><option value="B">B · Greedy</option><option value="A">A · Direct</option><option value="M">M · Mono</option></select></label>
<section><small>01 / BASELINES WITH HELD VOICES</small>
<h2>Timely notes and false starts</h2>
<div class="scroll" id="main"></div>
<p>Clean means a correct start by 30 ms with no earlier wrong start in its matching window. Pair success requires an on-time upper, a matched bass and continuity during their overlap. Each column gives a count except the last.</p>
<div id="chart"></div>
<p>The curve shows all 12 support thresholds for the selected method. The horizontal scale is logarithmic. Moving toward the upper left would mean more clean starts with fewer audible mistakes.</p></section>
<section><small>02 / SINGLE CHANGES AT FIXED SUPPORT 0.25</small>
<h2>What changes when a new note has to wait?</h2>
<div class="scroll" id="changes"></div>
<p>Changing the threshold above affects only the baseline comparison. Each row here changes one rule from the 0.25 baseline. The two harmonic tests apply to polyphonic methods only.</p>
</section><footer>One simulated sample of work after block collection, 64-sample blocks. These are timing controls. Real callback cost and the unreviewed guitar takes are reported separately. No holdout, synth or player score is implied.</footer>
<script>
const data=§, el=id=>document.getElementById(id);
const names={M:'Mono',A:'Direct',B:'Greedy',C:'Joint',feedback:'Unchanged',coherence:'Three harmonics',novelty:'Spectral rise',grace10:'10 ms grace',confirm4:'Four observations'};
const thresholds=[...new Set(data.map(d=>d[3]))].sort((a,b)=>a-b);
el('threshold').innerHTML=thresholds.map(v=>'<option>'+v+'</option>').join('');
el('threshold').value='0.25';
function table(rows,field){
 const head=['Method or change','10 ms','20 ms','30 ms','50 ms','Clean / 233','Pairs / 100','Extras','Extras/min'];
 return '<table><tr>'+head.map(s=>'<th>'+s+'</th>').join('')+'</tr>'+rows.map(r=>
 '<tr>'+[names[r[field]],r[7],r[8],r[9],r[10],r[11],r[12],r[5],r[6].toFixed(1)].map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</table>';
}
function draw(){
 const rate=+el('rate').value,t=+el('threshold').value,m=el('method').value;
 const a=data.filter(r=>r[2]===rate && r[1]==='feedback');
 el('main').innerHTML=table(a.filter(r=>r[3]===t),0);
 el('changes').innerHTML=table(data.filter(r=>r[2]===rate&&r[0]===m&&r[3]===.25&&r[1]!=='frozen'),1);
 const x=v=>69+Math.log10(v)*201,y=v=>275-v*1.03;
 const text=(a,b,s)=>'<text x="'+a+'" y="'+b+'" text-anchor="middle">'+s+'</text>';
 let svg='<svg viewBox="0 0 920 334" aria-label="Clean starts against false starts per minute">';
 for(const n of [0,50,100,150,200,233]) svg+=text(39,y(n)+5,n)+'<path stroke="#dde5e4" d="M69 '+y(n)+'H885"/>';
 for(const n of [1,10,100,1000,10000]) svg+=text(x(n),297,n)+'<path stroke="#dde5e4" d="M'+x(n)+' 35V275"/>';
 const series=a.filter(r=>r[0]===m);
 svg+=text(114,19,'Clean starts')+text(460,327,'False starts per active minute')+'<polyline fill="none" stroke="#136e65" stroke-width="2" points="'+series.map(r=>x(r[6])+','+y(r[11])).join(' ')+'"/>';
 for(const r of series) svg+='<circle cx="'+x(r[6])+'" cy="'+y(r[11])+'" r="'+(r[3]===t?8:4)+'" fill="'+(r[3]===t?'#ad401c':'#136e65')+'"><title>Support '+r[3]+', '+r[11]+' clean, '+r[6].toFixed(1)+' extras/min</title></circle>';
 el('chart').innerHTML=svg+'</svg>';
}
for(const s of document.querySelectorAll('select'))s.onchange=draw;
draw();
</script></html>`;
const path=join('bench-out',fixed,'comparison.html');
writeFileSync(path,page.replace('§',JSON.stringify(data)),{flag:'wx'});
console.log(path);
