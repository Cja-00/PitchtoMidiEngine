"""Retrospective evidence for earlier, audible mutes in the development takes.

The pitch and the search region are known for this study only. These early
alarms are independent of v0.5 decisions. Use replay for any product claim.
"""
from pathlib import Path
import numpy as np

from v06_eval import OUT,PREVIOUS,source,read,write,sha,stamp
from v06_novelty import FILTER


def level(x,t,n,lag=0):
    return np.sqrt(np.mean(x[t[:,None]-lag*12+np.arange(-n*12,0)]**2,axis=1))


def trajectory(y,t,key):
    root=440*2**((key-69)/12.)
    n=min(672,max(96,round(2.6*12000/root)))
    bands=np.arange(1,min(12,int(3900/root))+1)
    # Hann weighted projections at integer harmonics. A partial can move
    # within the window's main lobe but is not tracked individually.
    rows=np.arange(-n,0)
    kernel=np.hanning(n)*np.exp(-2j*np.pi*bands[:,None]*root*rows/12000)*4/(n-1)
    result=np.abs(y[t[:,None]+rows]@kernel.T)
    return result


def cue(eligible,alarm,hold=3):
    run=np.convolve((eligible&alarm).astype(float),np.ones(hold),mode='full')
    return np.flatnonzero(run>=hold)[:1]


def choices(y,n):
    start,finish=n["on"]/4,n["off"]/4
    times=np.arange(int(start//24+2)*24,int(finish)+90*12,24)
    total=trajectory(y,times,n["key"]).sum(axis=1)
    peak=np.maximum.accumulate(total)
    r=level(y,times,10)
    edge=level(y,times,9,0)
    body=level(y,times,24,20)
    dark=level(np.diff(y,2),times-2,10)
    old=level(np.diff(y,2),times-2,24,20)
    energy=level(y,times,24,40)
    elapsed=(times-start)/12
    eligible=(elapsed>68)&(body>.004)
    candidates=dict(harmonic=cue(elapsed>68,total<.05*peak,1),
        weighted=cue(eligible,(edge<.32*body)&(total<.24*peak)),
        falling=cue(eligible,(edge<.32*body)&(dark<.55*old)),
        steep=cue(eligible,(edge<.265*body)&(edge<.34*energy),4),
        combined=cue(eligible,(r<.32*body)&(r<.42*energy)&((total<.32*peak)|(dark<.35*old)),3))
    return {k:float((times[q[0]]-finish)/12) if q.size else None for k,q in candidates.items()}


def summarize(rows):
    for name in rows[0]["cues"]:
        values=[x["cues"][name] for x in rows]
        on=[v for v in values if v is not None and -20<=v<=50]
        print(name,len(rows),"early",sum(v is not None and v< -20 for v in values),
            "timely",len(on),"by25",sum(v<=25 for v in on),
            "median",round(float(np.median(on)),1) if on else None)


def main():
    directory=OUT/"ReleaseCues"
    directory.mkdir()
    d=dict(start=stamp(),script=sha(Path(__file__)),parents={},rows=[])
    for k in ("P01","P04","P05","N01","N02","N06"):
        ref,audio,meta=source(k)
        d["parents"][k]=meta
        y=np.convolve(audio,FILTER)[3::4]
        earlier=read(PREVIOUS/"PlayerTakes/None"/(k+"-0.json"))
        for n,v in zip(ref["notes"],earlier["matched"],strict=True):
            if n["endType"] not in ("drop","mute","natural","file-cut","damped","decay-unclear"):
                continue
            if n["off"]+95*48>=len(audio):
                continue
            if any(other['id']!=n['id'] and other['on']<n['off'] and n['on']<other['off']
                   for other in ref["notes"]):
                continue
            d["rows"].append(dict(card=k,note=n["id"],pitch=n["key"],kind=n["endType"],
                                span=(n["off"]-n["on"])/48,old=v.get("release"),cues=choices(y,n)))
        print(k,len(d["rows"]),flush=True)
    d["end"]=stamp()
    write(directory/"run.json",d)
    for name,condition in (("short",lambda r:r["kind"]=="drop"),
        ("slow stops",lambda r:r["kind"]=="drop" and (r["old"] or 0)>30),
        ("mute",lambda r:r["kind"]=="mute"),("other",lambda r:r["kind"] not in ("drop","mute"))):
        subset=[r for r in d["rows"] if condition(r)]
        if subset:
            print(name,flush=True)
            summarize(subset)


if __name__=="__main__":
    main()
