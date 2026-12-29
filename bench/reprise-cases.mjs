// Local development only. All four phrases are resynthesized with
// imposed gates from the middle of authorized, unreviewed mixed DI takes.
// Times below describe those gates. No player annotations are inferred.
import assert from 'node:assert/strict';
import {cards} from './cards.mjs';
import {random,samples} from './audio.mjs';
import {ring} from './duet-cases.mjs';

// A separate family with detuning, changed pick positions and damping,
// independently stretched bass attacks and two explicit challenges to
// the assumptions behind the continuation model.
export function* variations(rate){
  const s=t=>samples(rate,t),frames=s(1170);
  for(const root of [36,39,46,50])for(const gap of [7,12,19])for(const db of [-8,-16]){
    const seed=931715+root*67+gap*5-db,rng=random(seed);
    const group=[root,gap,db].join('_'),level=.061*10**(db/20);
    const on=s(382+70*rng()),change=on+s(88+195*rng());
    const bass={id:'bass',key:root,on:s(40)+seed%253,off:on+s(6+6*rng())};
    const top={id:'top',key:root+gap+.21*(rng()-.5),on:s(181+47*rng()),off:s(957)};
    const again={id:'again',key:root+.08*(rng()-.5),on,off:s(1034)};
    const first=ring(rate,frames,bass,rng,.061,.195,.000061);
    const second=ring(rate,frames,again,rng,.046,.151,.000073);
    const high=ring(rate,frames,top,rng,level,.163,.000042);
    const ramp=s(5+8*rng());
    const actions=['hold','stopTop','stopBass','dipTop','repeatTop','dipBass'];
    if(gap===7&&root>=48)actions.push('third');
    for(const slice of actions){
      const notes=[bass,{...top},{...again}],audio=new Float64Array(frames);
      if(slice==='repeatTop'||slice==='stopTop')notes[1].off=change+ramp;
      if(slice==='stopBass')notes[2].off=change+ramp;
      let extra=null;
      if(slice==='repeatTop'||slice==='third'){
        const n={id:'last',key:slice==='third'?root-12:top.key,on:change,off:s(913)};
        notes.push(n);
        extra=ring(rate,frames,n,rng,slice==='third'?.069:level*.77,.192,.000039);
      }
      for(let i=0;i<frames;i++){
        const t=Math.max(0,i-change),fade=Math.max(0,1-t/ramp);
        const dip=1-.74*Math.min(1,t/s(19),Math.max(0,(s(99)-t)/s(43)));
        const low=slice==='dipBass'?dip:slice==='stopBass'?fade:1;
        const upper=slice==='dipTop'?dip:slice==='stopTop'||slice==='repeatTop'?fade:1;
        audio[i]=first[i]+low*second[i]+upper*high[i]+(extra?extra[i]:0);
      }
      yield {audio,ref:{id:slice+'_'+group,rate,frames,db,slice,group,notes,change,split:'synthetic',seed}};
    }
  }
}

export function* remixes(){
  const rate=48000,frames=rate*1.12|0;
  const all=Array.from(cards()).filter(c=>['N01','N02'].includes(c.meta.card));
  const select=key=>all.filter(c=>c.meta.cues[0].key===key);
  const lows=select(36);
  assert.equal(lows.length,15);
  function cut({meta,audio},level){
    assert.equal(meta.split,'dev');assert.equal(meta.session,'date-A');assert.equal(meta.rate,rate);
    const index=meta.cues[0].at+9600;
    const clip=audio.subarray(index,index+frames);
    assert.equal(clip.length,frames);
    const rms=Math.sqrt(clip.subarray(0,3840).reduce((s,x)=>s+x*x,0)/3840);
    assert(rms>0);
    return {clip:clip.map(x=>level*x/rms),source:{id:meta.id,hash:meta.sha256,index,gain:level/rms}};
  }
  for(const key of [48,55])for(const [i,base] of lows.entries()){
    const highs=select(key);
    assert.equal(highs.length,6);
    const db=[-9,-13,-17][i%3],gain=.039*10**(db/20);
    const stems=[cut(base,.039),cut(highs[i%6],gain),cut(lows[(i+1)%15],.035),cut(highs[(i+3)%6],gain*.88)];
    const group=base.meta.id+'_'+key;
    const lower=19500+137*i,change=lower+5500+351*i;
    for(const slice of ['hold','stopTop','stopBass','dipTop','repeatTop']){
      const notes=[{key:36,on:2010+29*i,off:lower+432},{key,on:9780+83*i,off:42510},
        {key:36,on:lower,off:46800}];
      if(slice==='stopTop'||slice==='repeatTop')notes[1].off=change+432;
      if(slice==='stopBass')notes[2].off=change+432;
      if(slice==='repeatTop')notes.push({key,on:change,off:42510});
      const audio=new Float64Array(frames);
      for(const [j,n] of notes.entries()){
        n.id=['bass','upper','again','repeat'][j];
        for(let t=n.on;t<n.off;t++){
          const fade=Math.min(1,(t-n.on)/161,(n.off-t)/432);
          const dip=j===1&&slice==='dipTop'?Math.max(0,Math.min(1,(t-change)/920,(change+4620-t)/2140)):0;
          audio[t]+=stems[j].clip[t-n.on]*fade*(1-.69*dip);
        }
      }
      assert(audio.every(v=>Math.abs(v)<1));
      yield {audio,ref:{id:slice+'_'+group,rate,frames,db,slice,group,notes,change,split:'dev',
        sources:stems.slice(0,notes.length).map(s=>s.source),labelState:'imposed gates and nominal keys'}};
    }
  }
}
