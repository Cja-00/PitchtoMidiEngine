// Exercise the local score viewer without a network, browser or DAW.
// This checks the report data and interactions, not the browser's layout.
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const name = process.argv[2] ?? 'p6-review';
assert.match(name, /^p6-[\w-]+$/);
const template = readFileSync(new URL('phase6-review.html', import.meta.url), 'utf8').replaceAll('\r\n','\n');
const file = readFileSync('bench-out/'+name+'/index.html','utf8');
const data = file.match(/<script type="application\/json" id="study">([^<]*)<\/script>/)?.[1];
assert.ok(data);
assert.equal(template.replace('<!--PHASE6_JSON-->',()=>data), file);
const parsed = JSON.parse(data);
const script = template.match(/<script>\n([\s\S]*?)<\/script>/)[1];

class Element {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.style = {};
    this.callbacks = {};
    this.value = '';
    this.textContent = '';
  }
  append(e) {this.children.push(e);}
  replaceChildren() {this.children = [];}
  setAttribute(k,v) {this[k] = v;}
  addEventListener(k,f) {this.callbacks[k] = f;}
  change(v) {this.value=String(v); this.callbacks.change();}
  get text() {return this.textContent+' '+this.children.map(c=>c.text).join(' ');}
}
const ids = new Map();
for(const [,tag,id] of template.matchAll(/<(\w+)[^<>]*\sid="([^"]+)"/g)) {
  assert(!ids.has(id));
  ids.set(id, new Element(tag));
}
const get = id => {
  assert.ok(ids.has(id), 'unknown id '+id);
  return ids.get(id);
};
get('study').textContent = data;
const doc = {createElement:tag=>new Element(tag),getElementById:get};
vm.runInNewContext(script, {document:doc}, {timeout:5000});
const now = ()=>get('info').text;
const clean = () => assert.doesNotMatch(now()+get('results').text, /(?:\bundefined\b|\bnull\b|NaN|Infinity)/);
const arm = get('arm'), take = get('take'), filter = get('choice');
let n=0, count=0, extras=0;
for (const group of Object.values(parsed.groups)) {
  const entries = Object.values(group.cards);
  for (const cards of [entries,...entries.map(c=>[c])]) {
    take.change(n++);
    const notes = cards.flatMap(c=>c.notes);
    for (const limit of parsed.deadlines) {
      get('limit').change(limit);
      for (const [i,k] of parsed.arms.entries()) {
        const matched = notes.filter(r => r[k].d!=null && r[k].d<r.offHi && r[k].d-r.on<=limit*48);
        const cells = get('results').children[i].children;
        assert.equal(cells[2].textContent,matched.length+' / '+notes.length);
        assert.equal(cells[3].textContent,matched.filter(r=>!r[k].wrong).length);
        assert.equal(cells[4].textContent,notes.filter(r=>r[k].d==null).length);
        assert.equal(cells[5].textContent,cards.reduce((s,c)=>s+c.extra[k].length,0));
      }
    }
    get('limit').change(30);
    if(cards.length!==1)continue;
    for (const [j,note] of notes.entries()) {
      get('event').change(j);
      assert.ok(now().includes(note.id));
      clean();
      count++;
    }
    get('event').change(0);
    assert.ok(get('prev').disabled);
    if(notes.length>1){
      get('next').callbacks.click();
      assert.ok(now().includes(notes[1].id));
      get('prev').callbacks.click();
      assert.ok(now().includes(notes[0].id));
    }
    for (const k of parsed.arms) {
      arm.change(k);
      for(const mode of ['deadline','miss','preceded','cut','tail','extra']){
        filter.change(mode);
        const len = get('event').children.length;
        assert.equal(get('selection').hidden,len===0);
        clean();
        if(mode==='extra'){
          assert.equal(len,cards[0].extra[k].length);
          for(let j=0;j<len;j++){
            get('event').change(j);
            assert.ok(now().includes('extra start'));
            clean();
            extras++;
          }
        }
      }
      filter.change('all');
    }
  }
}
console.log(n,'views across',parsed.deadlines.length,'deadlines.',count,'notes and',extras,'extra starts inspected.');
