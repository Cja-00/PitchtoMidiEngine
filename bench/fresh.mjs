// Read-only quality checks before any detector sees a fresh performance.
import {readFileSync,mkdirSync,writeFileSync,realpathSync,existsSync} from 'node:fs';
import {join,relative,isAbsolute} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {decodeWav,sha} from './audio.mjs';
import {digest} from './inspection.mjs';
import {blank} from './review.mjs';
import {cards} from './cards.mjs';

const required=['N01','N02','N03','N04','N05','N06','N07','B01','Z01'];
export function inspectFresh(sheet,load,known){
  const field=k=>sheet.split(/\r?\n/).find(line=>line.startsWith(k+' ='))?.split('=').slice(1).join('=').trim();
  assert.equal(field('Partition (dev or holdout)'),'holdout');
  assert.equal(field('Permission for local benchmark use')?.toLowerCase(),'yes');
  const label=field('Session ID and date');
  const date=label?.match(/^date-B,\s*(\d{4}-\d{2}-\d{2})$/)?.[1];
  assert(date&&date>'2026-12-21'&&Number.isFinite(Date.parse(date))&&
    new Date(date).toISOString().slice(0,10)===date,'Need a new recording date after date A');
  const seen=new Set(known),files=[],absent=[];
  for(const card of [...required,'R01']){
    const data=load(card+'.wav');
    if(!data){absent.push(card);continue;}
    const {audio,sha256,rails,frames,peak,rms,rate,bits,format}=decodeWav(data);
    assert(rate===48000&&bits>=24,'Retain the native primary recording format for '+card);
    assert(frames>=rate*5&&peak>0&&rms>0&&!rails,'Short, silent or clipped '+card);
    const pcm=digest(audio);
    for(const key of [sha256,pcm]){
      assert(!seen.has(key),'Repeated recording '+card);
      seen.add(key);
    }
    files.push({id:'take-'+String(files.length+1).padStart(2,'0'),card,frames,sha256,pcm,rate,bits,format,peak,rms});
  }
  assert(files.length,'No named takes');
  return {label,split:'holdout',sheet:sha(sheet),files,absent,detectorRun:false,requiresReview:true};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [name,path]=process.argv.slice(2);
  assert(name&&/^[\w-]+$/.test(name)&&path,'Supply a new run name and a session folder');
  const folder=realpathSync(path);
  const read=file=>{
    const candidate=join(folder,file);
    if(!existsSync(candidate))return null;
    const actual=realpathSync(candidate),rel=relative(folder,actual);
    assert(rel&&!rel.startsWith('..')&&!isAbsolute(rel),'File outside session');
    return readFileSync(actual);
  };
  const sheet=read('session.txt')?.toString('utf8').replace(/^\uFEFF/,'');
  assert(sheet,'Missing session sheet');
  const refs=new Set();
  for(const {meta,audio} of cards()){
    refs.add(meta.sha256);refs.add(meta.sourceHash);refs.add(digest(audio));
  }
  const audit=inspectFresh(sheet,read,refs);
  const dir=join('bench-out',name);
  mkdirSync(dir);
  for(const [file,data] of [['audit',audit],['blind',blank(audit)]])
    writeFileSync(join(dir,file+'.json'),JSON.stringify(data,null,2)+'\n',{flag:'wx'});
  console.log(audit.files.length,'cards checked, absent',audit.absent.join(' ')||'none');
  console.log('Review packet only. No detector ran.');
}
