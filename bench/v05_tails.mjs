// Append silence to all date-A and interference cases. Check the full
// pre-cut stream against the screen before interpreting any later event.
import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {sha} from './audio.mjs';
import {cards} from './cards.mjs';
import {interference} from './line-cases.mjs';

const [name, version] = process.argv.slice(2);
assert.match(name, /^v05-[A-Za-z0-9-]+$/);
assert.ok(['v04', 'v05'].includes(version));
const current = version === 'v05';
const base = 'bench-out/';
const build = current ? 'v05-candidate' : 'v04-articulate';
const check = current ? 'v05-scr-final' : 'v05-scr-articulate';
process.env.PITCH_REPLAY = join(base, build, 'replay-native.exe');
process.env.RAPID_FLAGS = String(current ? 2147483647 : 16777215);
const {exe, run, measure} = await import('../native/screen.mjs');
const screen = readFileSync(join(base, check, 'screen.json'));
const original = JSON.parse(screen);
assert.equal(original.build, sha(readFileSync(exe)));
const seen = new Set();
const key = r=>[r.set,r.rate,r.id].join('/');
const index = new Map(original.rows.filter(x=>['dev','interference'].includes(x.set)).map(x=>[key(x),x]));
const rows = [], mode = 13;
function* inputs(){
  for(const c of cards()) yield ['dev',48000,c];
  for(const rate of [48000,44100]) for(const c of interference(rate)) yield ['interference',rate,c];
}
for (const [set,rate,c] of inputs()) {
  const ref = {rate,id:(c.ref ?? c.meta).id};
  const id = key({set,...ref});
  const expected = index.get(id);
  assert.ok(expected && !seen.has(id),id);
  seen.add(id);
  const audio = Float64Array.from(c.audio, Math.fround);
  const short = {ref, audio};
  const long = {ref, audio: new Float64Array(audio.length + rate)};
  long.audio.set(audio);
  // Reopen replay for each arm so the voice ID counter also has the same origin.
  const [truncated] = run([short], mode);
  const [padded] = run([long], mode);
  const hit = measure(short, truncated, mode, set);
  for (const k of ['tap','frames','starts','open','eventHash']) {
    assert.deepEqual(hit[k],expected[k], ref.id+' '+k);
  }
  const complete = measure(long, padded, mode, set);
  assert.deepEqual(padded.events.filter(e=>e[0]<audio.length), truncated.events);
  const tail = padded.events.filter(e=>e[0]>=audio.length);
  const off = tail.filter(e=>e[1]===1);
  const ends = off.map(e=>(e[0]+1-audio.length)*1000/rate);
  const data = {set, rate, id:ref.id, original:hit.eventHash, padded:complete.eventHash,
    before:hit.open, after:complete.open, ends, latePicks:complete.starts-hit.starts, tail};
  if (hit.open || tail.length) console.log(id, hit.open, complete.open, ends, data.latePicks);
  rows.push(data);
}
assert.equal(rows.length, index.size);
assert.equal(original.build, sha(readFileSync(exe)));
const out = join(base,name);
mkdirSync(out);
writeFileSync(join(out,'tails.json'), JSON.stringify({screen:sha(screen), build:original.build,
  script:sha(readFileSync(new URL(import.meta.url))), mode, padSeconds:1, rows}, null, 2));
const sum = k=>rows.reduce((a,x)=>a+x[k],0);
console.log(version,rows.length,'matched prefixes, open at cut',sum('before'),
  'open after one second',sum('after'),'later starts',sum('latePicks'),
  'latest off',Math.max(0,...rows.flatMap(x=>x.ends)),'ms');
assert.equal(sum('after'), 0);
assert.equal(sum('latePicks'), 0);
