// Run the synthetic matrix and two timing passes sequentially. Recording
// use, including the injection benchmark, is a separate opt-in.
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';

const [prefix,...flags]=process.argv.slice(2);
assert(prefix && /^[\w-]+$/.test(prefix) && flags.every(f=>['--alternatives','--dev'].includes(f)),
  'Usage: node bench/bass-suite.mjs PREFIX [--alternatives] [--dev]');
const primary=['verifiedStrike','slicedBank','historyBank','riseBank','driftBank'];
const stages='checkedBank exposedBank checkedFir steadyBank unchanged';
const guards='singleBank coherentBank returnBank strictBank';
const general='guardedBank carriedBank levelBank';
const jobs=[
  ['factors','shiftBank equalizer shaped phaseBank decayBank stretched '+stages+' '+guards+
    ' filteredBank compactBank selectiveBank '+general],
  ['arrivals','shiftBank checkedBank exposedBank checkedFir '+guards+
    ' memoryBank alignedBank filteredBank compactBank selectiveBank '+general],
  ['proofs','shiftBank '+general],
  ['crossings','shiftBank equalizer shaped phaseBank decayBank stretched '+stages+
    ' singleBank coherentBank returnBank filteredBank compactBank selectiveBank '+general],
  ['fixed','stretched checkedBank exposedBank checkedFir returnBank alignedBank filteredBank compactBank selectiveBank guardedBank carriedBank'],
  ['gestures','stretched exposedBank checkedFir returnBank alignedBank filteredBank selectiveBank guardedBank carriedBank'],
  ['transfer','shiftBank carriedBank levelBank'],['challenge','carriedBank levelBank'],
  ['stress','exposedBank checkedFir guardedBank'],['overlap','guardedBank'],
  ['strings'],['interference'],['audit']
];
const local=flags.includes('--dev'),extra=flags.includes('--alternatives');
if(local) jobs.push(['dev','exposedBank checkedFir returnBank filteredBank selectiveBank guardedBank carriedBank']);
const names=jobs.map(([mode])=>prefix+'-'+mode).concat(prefix+'-cost',prefix+'-reverse');
for(const n of [prefix,...names,...(local?[prefix+'-injection']:[])])
  assert(!existsSync(join('bench-out',n)),'Output already exists: '+n);
function run(...args){
  const result=spawnSync(process.execPath,args,{stdio:'inherit'});
  if(result.error) throw result.error;
  if(result.status!==0) throw Error('Failed '+args.join(' '));
}
for(const [mode,alternatives] of jobs)
  run('bench/prediction-run.mjs',mode,prefix+'-'+mode,'--bass',...primary,
    ...(extra && alternatives?alternatives.split(' '):[]));
if(local) run('bench/bass-injection.mjs','--dev',prefix+'-injection',...primary,
  ...(extra?['equalizer','stretched','exposedBank','returnBank','guardedBank','carriedBank','levelBank']:[]));
const timed=['verifiedStrike','guardedBank','slicedBank','riseBank','driftBank'];
run('bench/prediction-run.mjs','cost',prefix+'-cost','--bass',...timed);
run('bench/prediction-run.mjs','cost',prefix+'-reverse','--bass',...timed.reverse());
run('bench/prediction-summary.mjs',prefix,...names);
run('bench/motion-view.mjs',prefix,'--bass');
