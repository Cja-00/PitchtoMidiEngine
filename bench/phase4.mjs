// Phase 4 matrix, using child processes to isolate runs and heap state.
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import assert from 'node:assert/strict';
import {join} from 'node:path';
const [prefix,scope]=process.argv.slice(2);
assert(prefix && /^[\w-]+$/.test(prefix) && ['synthetic','with-dev'].includes(scope),
  'Usage: node bench/phase4.mjs FRESH_PREFIX synthetic|with-dev');
const dev=scope==='with-dev';
const series={
  f1:'',f2:'guardedDelay split locked richer strict lighter softer smooth',
  f3:'guardedDelay fractional independent precise softer softStrict softConfirm softIndependent',
  f4:'guardedDelay softer aligned softAligned loss softLoss',
  f5:'guardedDelay settled refined combined softCombined',
  d1:'guarded guardedRaw guardedTable decay',d2:'guardedDelay locked softer smooth',
  d3:'softStrict softConfirm softIndependent',d4:'aligned softAligned loss softLoss',d5:'combined softCombined',
  t1:'guarded guardedRaw guardedTable',t2:'guardedDelay split locked softer smooth',
  t3:'guardedDelay precise softStrict softConfirm softIndependent',t4:'aligned softAligned loss softLoss',
  t5:'guardedDelay settled refined combined softCombined',
  s1:'guarded guardedRaw guardedDelay',s2:'precise softer softStrict softIndependent',s3:'combined softCombined'
};
const added={insert1:'',insert2:'aligned softAligned loss softLoss',insert3:'settled refined combined softCombined'};
const folders=Object.keys(series).filter(k=>dev || k[0]!=='d');
const name=k=>prefix+'-'+k;
const report=name('results');
for(const path of [report,...folders.map(name),...dev?Object.keys(added).map(name):[]])
  assert(!existsSync(join('bench-out',path)),'Choose a fresh prefix');
function execute(script,...args){
  const result=spawnSync(process.execPath,['bench/'+script+'.mjs',...args],{stdio:'inherit'});
  assert.equal(result.status,0,script+' failed '+args.join(' '));
}
const methods=str=>str?str.split(' '):[];
for(const k of folders){
  const mode={f:'fixed',d:'dev',t:'cost',s:'stress'}[k[0]];
  execute('prediction-run',mode,name(k),...k[1]==='1'?[]:['--extension'],...methods(series[k]));
}
execute('prediction-summary',report,...folders.map(name));
if(dev){
  for(const [k,list] of Object.entries(added)) execute('insertion',name(k),...methods(list));
  execute('prediction-report',report,...Object.keys(added).map(name));
}
