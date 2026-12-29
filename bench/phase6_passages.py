"""Failures and dynamic proxies for the nine development cards.

Read the full report (both passes) only after capture. Do not change the
reference, final scoring or apply a detector to a derived comparison clip.
"""
import argparse
from collections import Counter
from itertools import combinations
import math
from pathlib import Path
import numpy as np

from phase6_capture import DEV, WORK, RATE, read, write, sha, digest
from phase6_score import MS, quantiles, summary, div
from session_b import load_card


def ranks(v):
    z=np.asarray(v)
    return np.array([(z<x).sum()+.5*(z==x).sum() for x in z])


def dynamics(notes,ref,audio):
    # Relative level only on isolated notes within one take and register.
    # Neither string identity, pick force nor nominal velocity is known.
    entries=[]
    for n,y in zip(notes,ref["notes"],strict=True):
        a=y.get("transient") or y["on"]
        span=audio[a:min(a+100*MS,y["off"])].astype(float)
        if len(span)<100*MS or np.max(abs(span))==0:
            continue
        entries.append(dict(id=n["id"],key=n["key"],level=10*math.log10(np.mean(span*span)),
                            velocity=n.get("velocity"),d=n["ms"]))
    groups={}
    for key in sorted({e["key"] for e in entries}):
        g=sorted((e for e in entries if e["key"]==key),key=lambda e:e["level"])
        v=[e for e in g if e["velocity"] is not None]
        pairs=[(a,b) for a,b in combinations(v,2) if b["level"]-a["level"]>=3]
        a,b=[ranks([e[k] for e in v]) for k in ("level","velocity")]
        corr=float(np.corrcoef(a,b)[0,1]) if len(a)>=3 and np.ptp(a)*np.ptp(b)>0 else None
        groups[key]=dict(intended=len(g),count=len(v),rank=corr,
                         lowerHalfMisses=sum(x["velocity"] is None for x in g[:(len(g)+1)//2]),
                         pairs=len(pairs),inverted=sum(x["velocity"]>y["velocity"] for x,y in pairs),
                         tied=sum(x["velocity"]==y["velocity"] for x,y in pairs),notes=g)
    return groups


def slices(take,ref):
    ns=take["matched"]
    def interval(x):
        if x["hit"]:
            return x["d"],x["actualOff"] if x["actualOff"] is not None else ref["frames"]
        return 0,0
    groups={}
    for style in sorted({n["style"] for n in ns}):
        group=[n for n in ns if n["style"]==style]
        # Count extras inside the full passage, from the first lower
        # onset bound to the final upper off bound, including short rests.
        rs=[n for n in ref["notes"] if n["style"]==style]
        a=min(n["lo"] for n in rs)
        b=max(n["offHi"] for n in rs)
        es=[e for e in take["extras"] if a<=e["on"]<b]
        row=summary(group,es)
        row["misses"]=[n["id"] for n in group if not n["hit"]]
        row["errors"]=[n["id"] for n in group if n["wrong"]]
        row["double"]=sum("duplicate" in e["tags"] or "same" in e["tags"] for e in es)
        row["interval"]=[a,b]
        row["sameKeyMiss"]=sum(n["merged"] for n in group)
        row["ordered"]=0
        row["reversed"]=0
        rests=[]
        for x,y,r,q in zip(group,group[1:],rs,rs[1:]):
            if x["hit"] and y["hit"] and r["hi"]<q["lo"]:
                row["ordered"]+=1
                row["reversed"]+=(x["d"],x["seq"])>=(y["d"],y["seq"])
            if y["on"]<=x["off"]:
                continue
            # Gaps compare the matched pair, and explicitly check *all*
            # delivered events to find any remaining sound in the gap.
            observed=[interval(n) for n in ns if n["hit"]]
            observed.extend((e["on"],e["off"] or ref["frames"]) for e in take["extras"])
            ranges=sorted((max(u,x["off"]),min(v,y["on"])) for u,v in observed
                          if u<y["on"] and v>x["off"])
            t=x["off"]
            gap=0
            for lo,hi in ranges:
                gap=max(gap,lo-t)
                t=max(t,hi)
            gap=max(gap,y["on"]-t)
            ok=x["hit"] and x["actualOff"] is not None and y["hit"]
            rests.append(dict(after=x["id"],ms=(y["on"]-x["off"])/MS,
                              pairMs=(y["d"]-x["actualOff"])/MS if ok else None,
                              longestSilentMs=gap/MS))
        row["gaps"]=rests
        groups[style]=row
    return groups


def chords(take,ref):
    result=[]
    for g in take["groups"]:
        rows=[(n,x) for n,x in zip(ref["notes"],take["matched"],strict=True) if n.get("group")==g["group"]]
        start=min(n["lo"] for n,_ in rows)
        end=max(n["off"] for n,_ in rows)
        check=[n for n in take["extras"] if start<=n["on"]<end]
        result.append(dict(**g,style=rows[0][0]["style"],keys=[n["key"] for n,_ in rows],
                       attacksMs=[x["ms"] for _,x in rows],
                       offsetsMs=[x["release"] for _,x in rows],
                       bound=[div(x["inTune"],x["valid"]) for _,x in rows],extra=check))
    return result


def make(take,ref,audio):
    ns=take["matched"]
    if [n["id"] for n in ns]!=[n["id"] for n in ref["notes"]]:
        raise ValueError("Unexpected labels")
    card=take["card"]
    entry=dict(byStyle=slices(take,ref),reversed=take["reversals"],ordered=take["ordered"],
               missing=[n["id"] for n in ns if not n["hit"]],
               firstErrors=[n["id"] for n in ns if n["wrong"]],
               endings=dict(Counter(n["kind"] for n in ns)))
    if card=="P03":
        entry["lanes"]={}
        for role in sorted({n["role"] for n in ns}):
            group=[x for x in ns if x["role"]==role]
            entry["lanes"][role]=dict(**summary(group),missing=dict(Counter(x["key"] for x in group if not x["hit"])))
    if card=="P04":
        groups=[[x for x in ns if x["style"]==s] for s in ("riff1","riff2","riff3")]
        byIndex=list(zip(*groups,strict=True))
        entry["repetitions"]=dict(groups=len(byIndex),sameKey=sum(len({x["key"] for x in g})==1 for g in byIndex),
            allHit=sum(all(x["hit"] for x in g) for g in byIndex),
            all30=sum(all(x["hit"] and x["beforeOff"] and x["ms"]<=30 for x in g) for g in byIndex),
            allClean30=sum(all(x["hit"] and x["beforeOff"] and x["ms"]<=30 and not x["wrong"] for x in g) for g in byIndex),
            spreadMs=quantiles([max(x["ms"] for x in g)-min(x["ms"] for x in g) for g in byIndex if all(x["hit"] for x in g)]))
    if card=="P02":
        entry["chords"]=chords(take,ref)
    if card in ("N01","N02"):
        entry["dynamics"]=dynamics(ns,ref,audio)
    if card=="P05":
        entry["held"]=[{k:x.get(k) for k in ("id","voice","ch","key","velocity","ms","transientMs","absCents",
                         "valid","bound","inTune","outMs","drift","release","actualOff")} for x in ns]
    return entry


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("report")
    ap.add_argument("name")
    args=ap.parse_args()
    if not all(s.isalnum() for s in (args.name,args.report)):
        ap.error("Choose alphanumeric names")
    folder=WORK/args.report
    report=read(folder/"report.json")
    if report["cards"]!=list(DEV):
        raise ValueError("Nine development takes required")
    out=WORK/args.name
    out.mkdir()
    data=dict(report=sha(folder/"report.json"),source=sha(Path(__file__)),runs={})
    for c in DEV:
        audio=load_card(c)
        ref=read(WORK/"ref/development"/(c+".json"))
        for k in report["runs"]:
            target=folder/(k+"-scheduled")
            record=next(r for r in read(target/"failures.json") if r["card"]==c)
            if (record["files"]["input"]!=digest(audio.astype("<f4",copy=False).tobytes())
                    or record["labelHash"]!=sha(WORK/"ref/development"/(c+".json"))):
                raise ValueError("Changed development input")
            data["runs"].setdefault(k,{})[c]=make(read(target/(c+".json")),ref,audio)
    write(out/"passages.json",data)
    print("Audited",len(data["runs"]),"passes of",len(DEV),"development takes")


if __name__=="__main__":
    main()
