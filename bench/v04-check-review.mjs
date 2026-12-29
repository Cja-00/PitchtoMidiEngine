// Exercise the local report and every pick without playing audio or opening a port.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import fs from "node:fs";
import vm from "node:vm";

const tag=process.argv[2]??"v04-review";
assert.match(tag,/^v04-[a-zA-Z0-9-]+$/);
const base="bench-out/"+tag+"/";
const page=fs.readFileSync(base+"index.html","utf8");
const audit=JSON.parse(fs.readFileSync(base+"audit.json","utf8"));
assert.equal(createHash("sha256").update(page).digest("hex"),audit.page);
assert.match(page,/default-src 'none'/);
assert.doesNotMatch(page,/<(?:audio|video|iframe)|https?:|(?:fetch|XMLHttpRequest)\(/i);
class Item {
  constructor(){this.children=[];}
  replaceChildren(){this.children=[];}
  append(btn){this.children.push(btn);}
  setAttribute(k,v){this[k]=v;}
  querySelector(q){assert.equal(q,'[value="rest"]');return this.rest??={};}
}
const ids=new Map([...page.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],new Item()]));
const get=id=>ids.get(id);
for(const [,id,v] of page.matchAll(/<select id="([^"]+)"><option value="([^"]+)"/g)) get(id).value=v;
get("data").textContent=page.match(/id="data">([^<]+)<\/script>/)[1];
const context={document:{getElementById:get,createElement:()=>new Item()}};
vm.createContext(context);
const run=code=>vm.runInContext(code,context);
run(page.match(/<script>\s*([\s\S]*?)<\/script>/)[1]);
function change(id,value){
  get(id).value=value;
  get(id).onchange();
}
function whereExpected(count){
  assert.equal(run("selected.length"),count);
  assert.equal(get("browse").hidden,!count);
  if(count){
    assert.equal(get("prev").disabled,true);
    get("position").value=String(count-1);
    get("position").oninput();
    assert.equal(get("next").disabled,true);
    assert.doesNotMatch(get("inspector").innerHTML,/NaN|undefined|Infinity/);
  }
}
for(const name of ["scheduled","live"]){
  const a=audit.summary[name];
  change("source",name);
  change("take","all");
  change("filter","all");
  whereExpected(367);
  for(const [limit,i] of [[20,3],[30,4],[50,5],[80,6]]){
    change("limit",String(limit));
    const hits=[a.old.by[i],a.new.by[i]];
    const labels=[...get("bars").innerHTML.matchAll(/<strong>(\d+) \/ 367/g)].map(m=>Number(m[1]));
    assert.deepEqual(labels,hits);
    if(limit!==50){
      for(const [key,field] of [["won","gained"],["lost","lost"]]){
        change("filter",key);
        whereExpected(a.changes[limit][field]);
      }
    }
    change("filter","late");
    whereExpected(367-hits[1]);
  }
  change("filter","merge");
  whereExpected(a.new.merged);
  change("filter","all");
  for(let i=0;i<367;i++){
    get("position").value=String(i);
    get("position").oninput();
    assert.match(get("marker").textContent,/P0[134]-\d{3}/);
    assert.doesNotMatch(get("inspector").innerHTML,/NaN|undefined|Infinity/);
  }
  for(const btn of [...get("quick").children]){
    btn.onclick();
    assert.equal(run("extras.flat().every(e=>notes.some(n=>n.id.startsWith(e.card)))"),true);
    assert.equal(get("quick").children.filter(x=>x["aria-pressed"]==="true").length,1);
  }
  for(const [card,n,rests] of [["P01",95,82],["P03",182,0],["P04",90,52]]){
    change("take",card);
    change("filter","all");
    whereExpected(n);
    if(name==="live"){
      change("filter","rest");
      whereExpected(rests);
    }
  }
}
console.log("Both clocks, deadlines, sections, 734 pick views, merges and recorded rests agree.");
