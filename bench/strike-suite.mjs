// Phase 4 offline attack comparison. No private inputs by default.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {join} from 'node:path';

const [prefix,...flags]=process.argv.slice(2);
assert(prefix && /^[\w-]+$/.test(prefix) && flags.every(x=>['--dev','--alternatives'].includes(x)),
  'Usage: node bench/strike-suite.mjs PREFIX [--dev] [--alternatives]');
const methods=['phaseReset','quick','guardedStrike','relativeStrike','verifiedStrike'];
const shapes='curvature envelopeStep phaseStep curved growth clear singleRise';
const probes='movingStrike sharpStrike steadyStrike longStrike';
const recovery='softStrike lowStrike lenientStrike rescueStrike';
const jobs=[
  ['fixed','curved growth support clear '+recovery],
  ['strings',shapes+' movingStrike sharpStrike'],
  ['overlap','curved growth support clear singleRise riseOnly movingStrike sharpStrike steadyStrike'],
  ['transfer','curved growth support clear'],
  ['audit',shapes+' support riseOnly highRise '+probes],
  ['gestures',shapes+' combinedMotion '+probes+' '+recovery],
  ['crossings',recovery],['stress'],['challenge'],['interference']
];
if(flags.includes('--dev')) jobs.push(['dev',shapes+' support movingStrike sharpStrike']);
const names=[...jobs.map(([mode])=>prefix+'-'+mode),prefix+'-cost',prefix+'-reverse'];
for(const name of [prefix,...names]) assert(!existsSync(join('bench-out',name)),'Output already exists: '+name);
function run(...args){
  const result=spawnSync(process.execPath,args,{stdio:'inherit'});
  if(result.error) throw result.error;
  if(result.status!==0) throw Error('Failed '+args.join(' '));
}
for(const [mode,options] of jobs){
  const extra=flags.includes('--alternatives') && options?options.split(' '):[];
  run('bench/prediction-run.mjs',mode,prefix+'-'+mode,'--attacks',...methods,...extra);
}
// Profile the baseline, the equivalent optimization and the full candidate.
const timed=['phaseReset','quick','verifiedStrike'];
run('bench/prediction-run.mjs','cost',prefix+'-cost','--attacks',...timed);
run('bench/prediction-run.mjs','cost',prefix+'-reverse','--attacks',...timed.reverse());
run('bench/prediction-summary.mjs',prefix,...names);
run('bench/motion-view.mjs',prefix,'--attacks');
