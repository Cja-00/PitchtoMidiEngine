// Inspect a private listening pack. Never play or upload audio.
import fs from "node:fs";
import assert from "node:assert/strict";
import vm from "node:vm";
import crypto from "node:crypto";

const name=process.argv[2]??"p6-hearing";
assert.match(name,/^p6-[a-zA-Z0-9-]+$/);
const folder="bench-out/"+name;
const page=fs.readFileSync(folder+"/index.html","utf8");
const audit=JSON.parse(fs.readFileSync(folder+"/audit/audit.json","utf8"));
const hash=f=>crypto.createHash("sha256").update(fs.readFileSync(folder+"/"+f)).digest("hex");
assert.equal(audit.index,hash("index.html"));
const rows=page.match(/id="trials">([^<]*)<\/script>/)[1];
const js=page.match(/<script>\n([\s\S]*?)<\/script>/)[1];
class Item{
  constructor(tag){
    this.tag=tag;
    this.children=[];
    this.evt={};
    this.value="";
    this.checked=false;
    this.paused=true;
  }
  append(child){this.children.push(child)}
  addEventListener(k,v){this.evt[k]=v}
  setAttribute(k,v){this[k]=v}
  pause(){this.paused=true}
}
const ids=new Map([...page.matchAll(/<(\w+)[^<>]*\sid="([^"]+)"/g)].map(([,t,n])=>[n,new Item(t)]));
ids.get("trials").textContent=rows;
const context={document:{createElement:t=>new Item(t),getElementById:id=>ids.get(id)}};
vm.createContext(context);
vm.runInContext(js,context);
const players=vm.runInContext("players",context);
const trials=JSON.parse(rows);
const dual=trials.length===12;
assert.equal(trials.length,dual?12:6);
assert.equal(players.length,5*trials.length);
assert.equal(ids.get("passages").children.length,trials.length);
assert.equal(ids.get("prev").disabled,true);
for(const [i,node] of ids.get("passages").children.entries()){
  node.evt.click();
  const parts=ids.get("parts").children;
  assert.equal(parts.filter(q=>!q.hidden).length,1);
  assert.equal(parts[i].hidden,false);
  assert.equal(node["aria-pressed"],"true");
  const r=trials[i];
  assert.deepEqual(audit.trials[i].key,r.key);
  assert.equal(audit.trials[i].patch,r.patch);
  assert.equal(ids.get("next").disabled,i===trials.length-1);
  assert.equal(ids.get("prev").disabled,i===0);
  const hashes=[];
  for(const [j,ch] of [..."RABCD"].entries()){
    const e=players[i*5+j];
    assert.equal(e.src,(i+1)+"-"+ch+".wav");
    assert.equal(e.volume,.4);
    assert.equal(e.preload,"none");
    assert.ok(!e.autoplay);
    e.paused=false;
    e.evt.play();
    assert.equal(players.filter(v=>!v.paused).length,1);
    const bytes=fs.readFileSync(folder+"/"+e.src);
    const h=hash(e.src);
    hashes.push(h);
    assert.equal(audit.trials[i].hashes[ch],h);
    assert.equal(bytes.toString("ascii",0,4),"RIFF");
    assert.equal(bytes.readUInt32LE(24),48000);
    assert.equal(bytes.length,44+2*Math.round((r.end-r.start)*48000));
    for(let k=44;k<bytes.length;k+=2) assert.ok(Math.abs(bytes.readInt16LE(k))<=7865);
  }
  assert.equal(new Set(hashes).size,4);
  for(const [a,b] of [[1,2],[1,3],[1,4],[2,3],[2,4],[3,4]]){
    assert.equal(hashes[a]===hashes[b],r.key["RABCD"[a]]===r.key["RABCD"[b]]);
  }
  if(dual&&i>=6){
    const earlier=audit.trials[i-6];
    assert.equal(r.card,earlier.card);
    assert.notEqual(r.patch,earlier.patch);
    assert.equal(hashes[0],earlier.hashes.R);
    for(const p of "ABCD"){
      const arm=r.key[p];
      const a=audit.wire[r.card+"-pad-"+arm],b=audit.wire[r.card+"-short-"+arm];
      assert.equal(a.deliveries,b.deliveries);
      assert.notEqual(a.audio,b.audio);
      assert.equal(a.controls.length,2);
    }
  }
}
ids.get("prev").evt.click();
assert.equal(vm.runInContext("index",context),trials.length-2);
ids.get("next").evt.click();
assert.equal(vm.runInContext("index",context),trials.length-1);
const state=vm.runInContext("choices",context);
state[0].A.Cut.checked=true;
state[0].C.Pick.checked=true;
state[0].note.value="Example at 1.5";
state[1].tie.checked=true;
ids.get("sheet").evt.toggle();
const text=ids.get("ratings").value;
assert.ok(text.includes("A  Cut")&&text.includes("C  Pick")&&text.includes("Example at 1.5")&&text.includes("Tie or none"));
assert.doesNotMatch(text,/Ensemble|Joint|MIDI Guitar/);
state[0].note.value="changed";
ids.get("parts").evt.input();
assert.doesNotMatch(ids.get("ratings").value,/Example/);
assert.doesNotMatch(page,/https?:|autoplay|localStorage|fetch\(|XMLHttpRequest|WebSocket/);
assert.ok(page.includes("default-src 'none'"));
console.log("Checked",trials.length,"trials,",players.length,"local tracks, duplicates, ratings, isolated playback and labels.");
