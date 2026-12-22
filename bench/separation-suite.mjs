// Sequential replay keeps timed screens away from the other detector jobs.
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';

const [prefix,...flags]=process.argv.slice(2);
assert(prefix && /^[\w-]+$/.test(prefix) && flags.every(x=>['--dev','--alternatives'].includes(x)),
  'Usage: node bench/separation-suite.mjs PREFIX [--dev] [--alternatives]');
const main=['reference','unique','protectedEntry','shield','threeLine'];
const jobs=[
  ['fixed','f','envelope chain contrast variation joint fitted noBlock rotate restore upper flux treble stable texture sparse short selective joined compact clean high period light candidate cautious ungated'],
  ['overlap','o','envelope chain contrast variation joint fitted noBlock rotate restore upper flux treble stable texture sparse short selective joined compact clean period light candidate cautious ungated lineRelease'],
  ['interference','i','lineRelease'],
  ['challenge','x','chain joint fitted joined compact clean candidate cautious ungated'],
  ['stress','s','fitted joined compact clean period candidate cautious ungated']
];
if(flags.includes('--dev')) jobs.push(['dev','d','chain contrast variation joint restore fitted flux stable texture joined compact clean candidate cautious ungated light']);
const names=jobs.map(([,tag])=>prefix+'-'+tag);
names.push(prefix+'-cost',prefix+'-reverse');
for(const dir of [...names,prefix]) assert(!existsSync(join('bench-out',dir)),'Output already exists: '+dir);
function invoke(...args){
  const status=spawnSync(process.execPath,args,{stdio:'inherit'});
  if(status.error) throw status.error;
  if(status.status!==0) throw Error('Replay failed '+args.join(' '));
}
for(const [mode,tag,others] of jobs){
  const extra=flags.includes('--alternatives')?others.split(' '):[];
  invoke('bench/prediction-run.mjs',mode,prefix+'-'+tag,'--articulation',...main,...extra);
}
invoke('bench/prediction-run.mjs','cost',prefix+'-cost','--articulation',...main);
invoke('bench/prediction-run.mjs','cost',prefix+'-reverse','--articulation',...main.slice().reverse());
invoke('bench/prediction-summary.mjs',prefix,...names);
