"""Negative counterparts to the genuine C2 re-pick test.

Vary the envelope of a continuing low string without a phase reset, then
challenge an actual mute with recorded Z01 clicks or a different note.
These related examples test robustness, not prevalence on a real guitar.
"""
import argparse
import struct
from functools import lru_cache
from pathlib import Path
import numpy as np

from v04_initial import replay_batch
from v06_eval import BUILD,PREVIOUS,folder,source
from v06_sustain import (CUT,END,MS,ROOTS,START,PRIOR,bed,combine,compress,convert,data,
    digest,grade,mixture,move,need,sha,stamp,validate,write)


@lru_cache(maxsize=1)
def clicks():
    r,x,_=source("Z01")
    rows=[]
    for obs in r["observations"]:
        a,b=obs["start"],obs["end"]
        if "licks, scrape" not in obs["comment"] or b-a<500*MS:
            continue
        if any(n["on"]<b and n["off"]>a for n in r["notes"]):
            continue
        # Align the strongest click within each marked interval. Only DI,
        # with a short fade at both boundaries, goes into the processor.
        y=x[a:b].copy()
        start=max(0,min(len(y)-400*MS,int(np.argmax(abs(y)))-50*MS))
        y=y[start:start+400*MS].copy()
        y[:8*MS]*=np.linspace(0,1,8*MS)
        y[-8*MS:]*=np.linspace(1,0,8*MS)
        rows.append(y)
    need(len(rows)>=3,"Noise intervals")
    return rows


def tests(group):
    for k in ROOTS:
        for order,series,mode in ((2,False,"plain"),(3,True,"slow"),(4,False,"bright"),(5,True,"swell")):
            x,r=mixture(k,order,series,mode)
            n=r["notes"][0]
            t=CUT-215*MS
            if group=="dip":
                for width in (8,22):
                    for gain in (-14,-22,-30):
                        # Hold the same underlying component, phase and pitch.
                        # Two raised-cosine sides, flat for the chosen width.
                        y=x.copy()
                        u=(np.arange(len(y))-t)/MS
                        a=.5-.5*np.cos(np.pi*np.clip((u+9)/9,0,1))
                        b=.5+.5*np.cos(np.pi*np.clip((u-width)/12,0,1))
                        y*=(1-(1-10**(gain/20))*a*b)
                        yield (k,order,mode,width,gain),y,r
                continue
            low=x.copy()
            low[t-8*MS:t]*=np.linspace(1,0,8*MS)
            low[t:]=0
            initial=move(n,0,t,n["id"])
            if group=="touch":
                for index in range(3):
                    for gap in (0,55):
                        y=low.copy()
                        z=clicks()[(index+k)%len(clicks())]
                        begin=t-25*MS+gap*MS
                        y[begin:begin+len(z)]+=z*np.float32(.55)
                        yield (k,order,mode,index,gap),y,dict(r,notes=[initial])
            if group=="change":
                for index in (0,1):
                    for level in (0,-12):
                        for gap in (0,37):
                            shift=t-START+gap*MS
                            y=low.copy()
                            a,m=bed(data("N02"),index,False,END-shift)
                            a[:182*MS]=0
                            a[182*MS:188*MS]*=np.linspace(0,1,6*MS)
                            y[shift:END]+=a*np.float32(.55*10**(level/20))
                            yield (k,order,mode,index,level,gap),y,dict(r,notes=[
                                initial,move(m,shift,END,m["id"])])


def run(a):
    root=folder(a.name)
    exe=PREVIOUS.parent/a.build/"replay-native.exe"
    out=dict(start=stamp(),binary=sha(exe),args=vars(a),script=sha(Path(__file__)),
             parents={k:source(k)[2] for k in ("N01","N02","Z01")},groups={})
    for group in a.groups:
        rows=[]
        result=out["groups"][group]=dict(rows=rows,traces={})
        pending=[]
        def flush():
            first=len(rows)
            buf=b"".join(struct.pack("<4i",rate,len(x),13,64)+x.astype("<f8").tobytes()
                         for k,rate,x,r in pending)
            batch=[]
            for flag in a.flags:
                for (k,rate,x,r),events in zip(pending,replay_batch(exe,buf,flag),strict=True):
                    score,detail=grade(r,events,rate,len(x))
                    rows.append(dict(key=k,rate=rate,flags=flag,pcm=digest(x.astype("<f4").tobytes()),
                               score=score,repeated=sum(abs(q["pitch"]-36)<=.5 for q in detail["extras"])))
                    batch.append(dict(events=events,score=detail,reference=r))
            path=root/f"{group}-{first}.json.gz"
            compress(path,batch)
            result["traces"][path.name]=sha(path)
            need(sha(exe)==out["binary"],"Restaged during replay")
            pending.clear()
        for key,y,r in tests(group):
            validate(r)
            need(np.isfinite(y).all() and np.max(abs(y))<1,"Invalid input")
            for rate in a.rates:
                pending.append((key,rate,convert(y,rate),r))
                if len(pending)==24:
                    flush()
        if pending:
            flush()
        result["summary"]={}
        for f in a.flags:
            subset=[t for t in rows if t["flags"]==f]
            s=combine([x["score"] for x in subset])
            s["repeated"]=sum(t["repeated"] for t in subset)
            result["summary"][str(f)]=s
            print(group,f,*(s[p] for p in ("cases","kept","stopped","high80","extras","repeated","clean")),flush=True)
        write(root/"run.json",out)
    out["end"]=stamp()
    write(root/"run.json",out)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--build",default=BUILD.name)
    ap.add_argument("--rates",nargs="+",type=int,choices=(48000,44100),default=[48000,44100])
    all_groups=["dip","touch","change"]
    ap.add_argument("--groups",nargs="+",choices=all_groups,default=all_groups)
    ap.add_argument("--flags",nargs="+",type=lambda x:None if x=="default" else int(x),default=[PRIOR,None])
    args=ap.parse_args()
    need(args.build.startswith("v06-") and Path(args.build).name==args.build and
         all(f is None or 0<=f<=0xffffffff for f in args.flags),"Invalid build")
    run(args)
