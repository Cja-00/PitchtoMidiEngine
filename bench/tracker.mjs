import {analyzer,fit,shortlist} from './evidence.mjs';
import {samples} from './audio.mjs';

export const settings=[.06,.09,.12,.16,.20,.25,.30,.38,.46,.55,.65,.80];
export const methods=['M','A','B','C'];
export const base={threshold:.25,confirm:2,grace:20,feedback:true};
const word=(pitch,key)=>Math.min(16383,Math.max(0,Math.round(8192+(pitch-key)*8192/48)));

// Research state, one instance per continuous epoch. No ID or member stealing.
export function policy(rate,options={}){
  const {threshold,confirm,grace}=Object.assign({},base,options);
  if(!(threshold>0 && Number.isInteger(confirm) && confirm>=1 && grace>=0)) throw new Error('Policy settings');
  const graceFrames=samples(rate,grace);
  let pending=[],active=[],serial=0;
  function release(v,u,out,why){
    const {ch,key,id}=v;
    out.push({u,type:'off',ch,key,id,why},{u,type:'bend',ch,value:8192});
    active.splice(active.indexOf(v),1);
  }
  function advance(u,scores,out){
    const remaining=scores.filter(q=>q.support>=threshold).sort((a,b)=>b.support-a.support);
    function closest(pitch,tol){
      let index=-1;
      for(let j=0;j<remaining.length;j++){
        const dist=Math.abs(remaining[j].pitch-pitch);
        if(dist<tol){index=j;tol=dist;}
      }
      if(index>=0) return remaining.splice(index,1)[0];
    }
    for(const v of [...active]){
      const q=closest(v.pitch,.72);
      if(!q){
        v.lost??=u;
        if(u-v.lost>=graceFrames) release(v,u,out,'lost');
        continue;
      }
      v.lost=null;
      v.pitch=q.pitch;
      v.level=q.level;
      const value=word(v.pitch,v.key);
      if(value!==v.value){
        out.push({u,type:'bend',ch:v.ch,value,id:v.id});
        v.value=value;
      }
    }
    const next=[];
    function track(q,n,first){
      if(n<confirm){
        next.push({pitch:q.pitch,n,first});
        return;
      }
      // Optional research veto at commitment only. Continue the existing
      // tentative history so a later observation can resolve the ambiguity.
      if(options.admit && !options.admit(q,u)){
        next.push({pitch:q.pitch,n:confirm,first});
        return;
      }
      if(options.mono && active.length) release(active[0],u,out,'mono replacement');
      if(active.length>=6) return;
      let ch=2;
      while(active.some(v=>v.ch===ch)) ch++;
      const key=Math.round(q.pitch),value=word(q.pitch,key),id=++serial;
      // Attributable amplitude sets attack force independently of support.
      const velocity=Math.min(127,Math.max(1,Math.round(127*Math.sqrt(q.level/.35))));
      active.push({id,key,ch,value,pitch:q.pitch,level:q.level,lost:null});
      out.push({u,type:'bend',ch,value},{u,o:first,type:'on',key,velocity,id,ch,why:'confirmed'});
    }
    for(const p of pending){
      const q=closest(p.pitch,.6);
      if(q) track(q,p.n+1,p.first);
    }
    for(const q of remaining) track(q,1,u);
    pending=next;
  }
  return {advance,held:()=>active.filter(v=>v.lost==null),stop(u){
    const out=[];
    for(const v of [...active]) release(v,u,out,'stop');
    pending=[];
    return out;
  }};
}

export function decision(rate,method,options={},observe){
  if(!methods.includes(method)) throw new Error('Method');
  const state=policy(rate,{...options,mono:method==='M'});
  function frame(f,out,precomputed){
    const held=options.feedback===false?[]:state.held();
    const scores=precomputed??fit(f,method,held);
    state.advance(f.u,scores,out);
    if(observe) observe(f,shortlist(f,held),scores,state.held());
  }
  return {frame,stop:state.stop};
}
export function tracker(rate,method,options={},observe){
  const feed=analyzer(rate,method==='M'),state=decision(rate,method,options,observe);
  const process=(block,start)=>{
    const out=[];
    feed(block,start,f=>state.frame(f,out));
    return out;
  };
  process.stop=state.stop;
  return process;
}

// Offline memoization for paired runs. A frame is released only at its original u.
export function cacheFrames(audio,rate,mono){
  const frames=[];
  analyzer(rate,mono)(audio,0,f=>frames.push(f));
  return frames;
}
export function cached(rate,method,frames,options={},observe,fits){
  const state=decision(rate,method,options,observe);
  if(fits && options.feedback!==false) throw new Error('Shared fit requires frozen proposals');
  let i=0;
  return (block,start)=>{
    const out=[];
    while(i<frames.length && frames[i].u<start+block.length){
      state.frame(frames[i],out,fits?.[i]);
      i++;
    }
    return out;
  };
}
