// Compare native executions on identical synthetic inputs, including voice IDs.
import assert from 'node:assert/strict';
import {readJSON,sha} from '../bench/audio.mjs';

function index(file) {
  const {rows,node}=readJSON(file);
  assert(rows.length>0);
  const cases=new Map();
  for(const {set,method,rate,id,tap,noteHash,eventHash,nativeEvents} of rows){
    const key=JSON.stringify([set,method,rate,id]);
    assert(set!=='dev' && !cases.has(key),key);
    for(const digest of [tap,noteHash,eventHash])assert.match(digest,/^[0-9a-f]{64}$/);
    if(nativeEvents)assert.equal(sha(JSON.stringify(nativeEvents)),eventHash,key);
    cases.set(key,{tap,noteHash,eventHash,nativeEvents});
  }
  return {cases,node};
}
// Measure the held 14-bit value after all messages at each sample boundary.
function describe(a,b){
  if(!a || !b)return '';
  const bends=events=>events.filter(e=>e[1]===2);
  const left=bends(a),right=bends(b),x=new Map(),y=new Map();
  let i=0,j=0,max=0,first;
  while(i<left.length || j<right.length){
    const u=Math.min(left[i]?.[0]??Infinity,right[j]?.[0]??Infinity);
    while(left[i]?.[0]===u){x.set(left[i][2],left[i][3]);i++;}
    while(right[j]?.[0]===u){y.set(right[j][2],right[j][3]);j++;}
    for(let ch=2;ch<=7;ch++){
      const delta=Math.abs((x.get(ch)??8192)-(y.get(ch)??8192));
      if(delta && first===undefined)first=u;
      max=Math.max(delta,max);
    }
  }
  return `first held difference ${first??'none'}, max ${max} words (${(max*4800/8192).toFixed(2)} cents)`;
}
const [win,mac,flag]=process.argv.slice(2);
assert(!flag || flag==='--regression');
const reference=index(win),candidate=index(mac);
const known=flag?readJSON(new URL('./smoke-baseline.json',import.meta.url)):[];
if(flag)assert.equal(reference.cases.size,204,'Unexpected smoke case count');
assert.equal(candidate.node,reference.node,'Use the same Node version for generation');
assert.equal(candidate.cases.size,reference.cases.size);
let differences=0,recorded=0;
for(const [key,expected] of reference.cases){
  const actual=candidate.cases.get(key);
  assert(actual,'Missing '+key);
  const reason=actual.tap!==expected.tap?'input':
    actual.noteHash!==expected.noteHash?'notes or IDs':
    actual.eventHash!==expected.eventHash?'bend events':null;
  if(!reason)continue;
  differences++;
  const diagnostic=reason==='bend events'?describe(expected.nativeEvents,actual.nativeEvents):'';
  if(reason==='bend events' && known.some(row=>JSON.stringify(row.case)===key &&
    row.input===expected.tap && row.windows===expected.eventHash && row.macOS===actual.eventHash)){
    recorded++;
    console.warn('::warning::Recorded bend discrepancy',key,diagnostic);
  }else console.error(key,reason,diagnostic);
}
console.log(reference.cases.size,'cases,',differences,'differences,',recorded,'recorded in baseline');
if(differences!==recorded)process.exitCode=1;
