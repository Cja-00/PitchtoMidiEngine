// Compare native executions on identical synthetic inputs, including voice IDs.
import assert from 'node:assert/strict';
import {readJSON} from '../bench/audio.mjs';

function index(file) {
  const {rows,node}=readJSON(file);
  assert(rows.length>0);
  const cases=new Map();
  for(const {set,method,rate,id,tap,noteHash,eventHash} of rows){
    const key=JSON.stringify([set,method,rate,id]);
    assert(set!=='dev' && !cases.has(key),key);
    for(const digest of [tap,noteHash,eventHash])assert.match(digest,/^[0-9a-f]{64}$/);
    cases.set(key,{tap,noteHash,eventHash});
  }
  return {cases,node};
}
const [reference,candidate]=process.argv.slice(2).map(index);
assert.equal(candidate.node,reference.node,'Use the same Node version for generation');
assert.equal(candidate.cases.size,reference.cases.size);
let differences=0;
for(const [key,expected] of reference.cases){
  const actual=candidate.cases.get(key);
  assert(actual,'Missing '+key);
  const reason=actual.tap!==expected.tap?'input':
    actual.noteHash!==expected.noteHash?'notes or IDs':
    actual.eventHash!==expected.eventHash?'bend events':null;
  if(reason){console.error(key,reason);differences++;}
}
console.log(reference.cases.size,'cases,',differences,'differences');
if(differences)process.exitCode=1;
