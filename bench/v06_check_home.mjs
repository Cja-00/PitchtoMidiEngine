// Interactive worksheet smoke test. No clipboard access, browser or storage.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const file='docs/44-v0.6-home.html';
const html=readFileSync(file,'utf8');
assert.match(html,/default-src 'none'/);
assert.doesNotMatch(html,/(https?:|<audio|<iframe|XMLHttpRequest|fetch\(|localStorage|eval\(|<form|document\.cookie)/i);
const script=html.match(/<script>([\s\S]+)<\/script>/)[1];
const elements=new Map();
class Field {
    constructor(value=''){this.value=value;this.handlers={};this.style={};this.dataset={}}
    set innerHTML(value){
        this.markup=value;
        for(const [,id] of value.matchAll(/\bid="([\w-]+)"/g))elements.set(id,new Field());
    }
    get innerHTML(){return this.markup}
    addEventListener(event,fn){this.handlers[event]=fn}
    setAttribute(key,value){this[key]=value}
    querySelector(){return null}
    querySelectorAll(){return []}
    focus(){this.focused=true}
    select(){this.selected=true}
    scrollIntoView(){}
    getBoundingClientRect(){return {top:40}}
    emit(event,data={}){return this.handlers[event](data)}
    click(){return this.emit('click')}
}
for(const [,id] of html.matchAll(/\bid="([\w-]+)"/g)){
    elements.set(id,new Field());
}
const el=id=>elements.get(id);
el('release').value='Short release';
el('first').value='Focus';
const document={getElementById:el};
let copied='',printed=false;
const navigator={clipboard:{writeText:async s=>{copied=s}}};
const window={addEventListener(){},print(){printed=true}};
const ctx=vm.createContext({document,navigator,window});
const js=s=>vm.runInContext(s,ctx);
js(script);
function action(bucket,dataset) {
    return el(bucket).emit('click',{target:{closest:()=>({dataset})}});
}
const click=dataset=>action('stage',dataset);
const select=pick=>action('nav',{pick});
const input=(arm,index,value)=>el('stage').emit('input',
    {target:{id:arm?'field':'memo',dataset:arm?{input:arm,index}:{},value}});
const checkOrder=o=>assert.deepEqual(js('order(selected).join(",")'),o);
for(const [id,expected] of [['quick',6],['full',18]]){
    el(id).click();
    const duration=js('visible().reduce((total,t)=>total+parseInt(t.time),0)');
    assert.equal(duration,expected);
    const names=js('visible().map(t=>t.key).join(",")').split(',');
    assert.equal(names.length,id==='quick'?4:8);
    for(const [index,key] of names.entries()){
        select(key);
        checkOrder(index%2?'Clarity,Focus':'Focus,Clarity');
        assert.ok(el('stage').innerHTML.includes('aria-pressed'));
        assert.ok(el('stage').innerHTML.includes(js('selected.title')));
        click({vote:'Unclear'});
        assert.ok(el('output').value.includes(js('selected.tab')+' · Unclear'));
        click({vote:'Unclear'});
        assert.ok(!el('output').value.includes('Unclear'));
    }
}
const tuning=[0,67,64,57,50,43,36];
const positions=JSON.parse(js('JSON.stringify(Object.values(notes))'));
for(const [string,fret,n,key,hz] of positions){
    assert.equal(tuning[string]+fret,key,n);
    assert.ok(Math.abs(440*2**((key-69)/12)-Number(hz))<.0051,n);
}
select('solo');input('Focus',0,'0');input('Clarity',1,'1');input('',0,'Noise & <draft> after 6 s');
click({vote:'Focus'});click({go:'next'});
assert.equal(js('selected.key'),'upper');
el('first').value='Clarity';el('first').emit('change');checkOrder('Focus,Clarity');
click({go:'prev'});checkOrder('Clarity,Focus');
assert.ok(el('stage').innerHTML.includes('Noise &amp; &lt;draft&gt;'));
assert.ok(el('output').value.includes('Extra notes / 3 holds = 0'));
assert.ok(el('output').value.includes('Early cuts / 3 holds = 1'));
assert.ok(!el('output').value.includes('Missed G3'));
select('picking');click({arm:'Clarity',bpm:'180'});
assert.equal(el('field-Clarity-0').value,'180');
assert.ok(el('output').value.includes('Same pitch · bpm = 180'));
el('buffer').value='64';el('session').emit('input');
el('quick').click();assert.equal(js('selected.key'),'solo');
assert.ok(el('output').value.includes('Same pitch · bpm = 180'));
assert.ok(el('output').value.includes('Buffer (samples) — 64'));
assert.equal(el('counter').textContent,'1 of 4 rated');
select('cross');click({go:'next'});assert.equal(el('report').open,true);
el('verdict').value='Keep both';el('verdict').emit('input');
await el('copy').click();assert.equal(copied,el('output').value);
assert.ok(copied.endsWith('Keep both'));
navigator.clipboard=undefined;await el('copy').click();assert.equal(el('output').selected,true);
el('full').click();el('print').click();assert.ok(printed);
assert.equal(el('printable').innerHTML.split('class="card"').length-1,8);
assert.ok(!el('printable').innerHTML.includes('<draft>'));
console.log('Home worksheet passed · 8 tests, 2 routes, counterbalancing, input, feedback, print, copy and fallback');
