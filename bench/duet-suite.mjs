// Sequential replay, explicit local opt-in and unpaced callback timing.
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';

const [name,...args]=process.argv.slice(2);
assert(name && /^[\w-]+$/.test(name) && args.every(x=>['--alternatives','--dev'].includes(x)),
  'Usage: node bench/duet-suite.mjs PREFIX [--alternatives] [--dev]');
const include=args.includes('--dev'),alternate=args.includes('--alternatives');
const primary=['riseBank','pairJoint','pairRenew','pairSelective'];
const early='pairOff pairKeep pairPick pairPitch';
const checks='pairJump pairLoss pairGuard';
const changes='pairTrack pairSharp pairResume pairCare pairWide pairDip';
const bands='pairBands pairCue pairEdge pairFollow pairFall pairIsolate';
const renewal='pairAnchor pairRefit pairBridge pairWindow pairRelay pairPivot pairHandoff pairSplit';
const extra={
  crossings:[early,checks,'pairResume pairCare pairWide pairDip',bands,'pairNear pairCautious'],
  arrivals:[early,checks,'pairSign pairUnique',changes,bands,'pairNear pairCautious'],
  decays:['verifiedStrike pairJump pairGuard pairBase pairBoth pairSign pairUnique',changes,renewal,
    'pairCue pairEdge pairFall pairIsolate pairSurvive pairLower pairNear pairFifth pairCautious'],
  gestures:[early,checks,'pairResume pairNear'],
  proofs:[early,'pairResume'],
  sustains:['verifiedStrike pairLower pairNear pairLong'],
  rebuilds:[renewal],
  audit:['pairHandoff pairSplit pairAnchor'],
  factors:['pairSign pairUnique'],
  transfer:['pairLoss pairSign pairUnique']
};
const modes=[...Object.keys(extra),'fixed','stress','strings','overlap','challenge','interference'];
if(include){modes.push('dev');extra.dev=['pairCautious'];}
const outputs=[...modes,'cost','reverse','refit-cost','refit-reverse'].map(k=>name+'-'+k);
const local=include?[name+'-injections',name+'-gains',name+'-paired',name+'-fifths']:[];
for(const n of [name,...outputs,...local]) assert(!existsSync(join('bench-out',n)),'Already exists: '+n);
function run(file,...params){
  const res=spawnSync(process.execPath,['bench/'+file+'.mjs',...params],{stdio:'inherit'});
  if(res.error) throw res.error;
  if(res.status!==0) throw Error('Failed '+file+' '+params.join(' '));
}
for(const mode of modes){
  const others=alternate && extra[mode]?extra[mode].join(' ').split(' '):[];
  run('prediction-run',mode,name+'-'+mode,'--duet',...primary,...others);
}
if(include){
  run('bass-injection','--dev',local[0],...primary,
    ...(alternate?'pairLoss pairTrack pairSharp pairResume pairCare pairWide pairDip pairBands pairCue pairEdge pairFollow pairFall pairIsolate pairNear pairCautious'.split(' '):[]));
  run('bass-injection','--dev',local[1],'--gain-study','riseBank','pairJoint','pairSelective');
  run('duet-audio','--dev',local[2],...primary,
    ...(alternate?['verifiedStrike','pairCare','pairEdge','pairIsolate','pairNear','pairCautious']:[]));
  run('duet-audio','--dev',local[3],'--fifths',...primary);
}
for(const [label,group] of [['',primary.slice(0,3)],['refit-',['pairJoint','pairSelective']]]){
  run('prediction-run','cost',name+'-'+label+'cost','--duet',...group);
  run('prediction-run','cost',name+'-'+label+'reverse','--duet',...group.slice().reverse());
}
run('prediction-summary',name,...outputs);
run('motion-view',name,'--duet');
