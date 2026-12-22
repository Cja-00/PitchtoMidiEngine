// Blind review packets deliberately omit player cues, pitches and machine output.
import {readJSON,sha} from './audio.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';

export function blank(audit){
  return {reviewer:'',clips:audit.files.map(({id,sha256,rate,frames})=>
    ({id,sha256,rate,frames,checked:false,events:[]}))};
}
function check(template,packet){
  assert(typeof packet.reviewer==='string' && packet.reviewer.trim(),'Missing reviewer');
  assert.equal(packet.clips.length,template.clips.length);
  for(const [i,c] of packet.clips.entries()){
    const expected=template.clips[i];
    for(const k of ['id','sha256','rate','frames']) assert.equal(c[k],expected[k],'Changed excerpt '+expected.id);
    assert(c.checked===true && Array.isArray(c.events),'Unchecked '+c.id);
    for(const n of c.events){
      assert(['intended','acoustic-only','ambiguous'].includes(n.class),c.id);
      const times=[n.lo,n.on,n.hi];
      if(n.off!=null) times.push(n.offLo,n.off,n.offHi);
      else assert(n.censored===true && n.offLo==null && n.offHi==null,'Mark a censored tail explicitly');
      assert(times.every((t,j)=>Number.isSafeInteger(t)&&t>=(times[j-1]??0)&&t<=c.frames),c.id);
      assert(n.on<c.frames && (n.off==null || n.off>n.on),c.id);
      if(n.class==='intended' || n.initialMidi!=null)
        assert(Number.isFinite(n.initialMidi) && n.initialMidi>=0 && n.initialMidi<=127,c.id);
    }
  }
}
export function differences(audit,a,b){
  const template=blank(audit);
  check(template,a);check(template,b);
  assert.notEqual(a.reviewer.trim().toLowerCase(),b.reviewer.trim().toLowerCase(),'Need distinct reviewers');
  const flags=[];
  for(const [i,c] of a.clips.entries()){
    const other=b.clips[i];
    const flag=(reason,event=null)=>flags.push({id:c.id,reason,event});
    if(c.events.length!==other.events.length){
      flag('event count');
      continue;
    }
    // Match in temporal order. A changed chord order is for human resolution.
    const sort=clip=>[...clip.events].sort((x,y)=>x.on-y.on || (x.initialMidi??0)-(y.initialMidi??0));
    const right=sort(other);
    for(const [j,n] of sort(c).entries()){
      const m=right[j];
      if(n.class!==m.class || n.class==='ambiguous') flag('class or ambiguity',j);
      if(Math.abs(n.on-m.on)*1000>3*c.rate) flag('attack',j);
      if((n.initialMidi==null)!==(m.initialMidi==null) ||
         Math.abs(n.initialMidi-m.initialMidi)>.25) flag('pitch',j);
      if(n.off==null || m.off==null) flag('censored release',j);
      else if(Math.abs(n.off-m.off)*1000>15*c.rate) flag('release',j);
    }
  }
  return {clips:template.clips.length,flags,requiresHumanSignoff:true};
}
if(process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url){
  const [name,left,right]=process.argv.slice(2);
  assert(/^[\w-]+$/.test(name) && !!left===!!right);
  const root=join('bench-out',name);
  const audit=readJSON(join(root,'audit.json'));
  const result=left ? {...differences(audit,readJSON(left),readJSON(right)),
    hashes:[left,right].map(p=>sha(readFileSync(p)))} : blank(audit);
  const path=join(root,left?'disagreements.json':'blind.json');
  writeFileSync(path,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
  console.log(path);
}
