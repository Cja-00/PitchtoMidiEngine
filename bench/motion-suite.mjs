// Sequential cost passes. The local recording diagnostic is opt-in.
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';

const [prefix,...flags]=process.argv.slice(2);
assert(prefix && /^[\w-]+$/.test(prefix) && flags.every(x=>['--dev','--alternatives'].includes(x)),
  'Usage: node bench/motion-suite.mjs PREFIX [--dev] [--alternatives]');
const main=['control','combinedMotion','phaseReset'];
const jobs=[
  ['fixed','coupled carriers owned evolving flowing smooth follow'],
  ['strings','amplitude phase coupled level angle carriers relativeDecay scatter renew bundle owned evolving staggered flowing smooth follow collapse evidence'],
  ['challenge','amplitude phase coupled conservative carriers owned evolving smooth follow'],
  ['overlap','coupled carriers scatter renew bundle owned evolving flowing smooth follow evidence'],
  ['stress','owned conservative evolving'],
  ['interference',''],
  ['transfer','conservative'],
  ['audit','']
];
if(flags.includes('--dev')) jobs.push(['dev','coupled carriers owned evolving flowing']);
const names=[...jobs.map(([mode])=>prefix+'-'+mode),prefix+'-cost',prefix+'-reverse'];
for(const name of [prefix,...names]) assert(!existsSync(join('bench-out',name)),'Output already exists: '+name);
function run(...args){
  const result=spawnSync(process.execPath,args,{stdio:'inherit'});
  if(result.error) throw result.error;
  if(result.status!==0) throw Error('Failed '+args.join(' '));
}
for(const [mode,others] of jobs){
  const extra=flags.includes('--alternatives') && others?others.split(' '):[];
  run('bench/prediction-run.mjs',mode,prefix+'-'+mode,'--strings',...main,...extra);
}
run('bench/prediction-run.mjs','cost',prefix+'-cost','--strings',...main);
run('bench/prediction-run.mjs','cost',prefix+'-reverse','--strings',...main.slice().reverse());
run('bench/prediction-summary.mjs',prefix,...names);
run('bench/motion-view.mjs',prefix);
