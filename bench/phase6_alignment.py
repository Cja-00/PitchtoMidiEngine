"""Attack-alignment diagnostics on existing development DI. No tuning or reserve.

At 48 kHz the mixed tracker uses 96-, 192- and some 384-sample analysis
intervals. Vary only the number of leading zero samples. Retain whole files,
the requested On/Off offsets, and every failure. These trials share a player
and a performance. Do not count them as extra independent takes.
"""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import re
import numpy as np

from phase6_capture import WORK, read, write, sha, digest, stamp
from phase6_score import score, until, at
from phase6_live_replay import RATE, WIDTH, START, known, source, render, wire


def alignments(card):
    if card not in START:
        raise ValueError("Only development performances")
    return range(0,384,1 if card in ("P02","P05") else 8)


def voices_at(voices,when):
    return [dict(id=v["id"],member=v["ch"],key=v["key"],pitch=at(v,when),on=v["on"],off=v["off"])
            for v in voices if v["on"]<=when<until(v)]


def exact(voices,keys):
    """All target pitches present to within 50 cents, with no extra members."""
    actual=sorted(n["pitch"] for n in voices)
    return len(keys)==len(actual) and all(abs(k-p)<=.5 for k,p in zip(sorted(keys),actual))


def inspect(ref,events,voices):
    s=score(ref,(voices,{},{}))
    out={k:v for k,v in s.items() if k not in ("matched","joint")}
    out["events"]=len(events)
    out["faults"]=[dict(id=m["id"],hit=m["hit"],ms=m["ms"],early=m["early"],late=m["late"],
                        hanging=m["hanging"],wrong=m["wrong"],merged=m["merged"])
                   for m in s["matched"] if not m["hit"] or m["early"] or m["late"] or m["wrong"]]
    if ref["card"]=="P05":
        # Lifetime independent of the attack deadline. Require one identity
        # over the steady part, and account for late delivery separately.
        held=[]
        for n,m in zip(ref["notes"],s["matched"],strict=True):
            start=n["on"]+RATE//10
            end=n["offLo"]-RATE//50
            seen=[v for v in voices if v["on"]<end and start<until(v)]
            stable=bool(len(seen)==1 and seen[0]["on"]<=start and until(seen[0])>=end
                        and abs(at(seen[0],start)-n["initial"])<=.5 and
                        all(abs(p-n["initial"])<=.5 for t,p in seen[0]["points"] if start<=t<end))
            held.append(dict(id=n["id"],steady=stable,hit=m["hit"],ms=m["ms"],release=m["release"],
                             count=len(seen),early=m["early"],late=m["late"]))
        out["held"]=held
    if ref["card"]=="P02":
        for g in out["groups"]:
            ns=[n for n in ref["notes"] if n["group"]==g["group"]]
            if len(ns)!=4 or sorted(n["key"] for n in ns)!=[48,55,64,71]:
                raise ValueError("Unexpected Cmaj7 reference")
            t=max(n["on"] for n in ns)+round(.4*RATE)
            live=voices_at(voices,t)
            g.update(sample=t,members=live,voicing=exact(live,[n["key"] for n in ns]),
                     c2=any(abs(v["pitch"]-36)<=.5 for v in live))
    return out


def summarize(records):
    """Report the range, median and exact number of affected input alignments."""
    grid=[v["data"] for v in records]
    def rng(xs):
        return [min(xs),float(np.median(xs)),max(xs)]
    def pitch(c):
        return [sum(g["voicing"] for g in v["groups"]) for v in c]
    out={k:rng([v[k] for v in grid]) for k in
         ("starts","tp","fp","wrong","early","late","hanging","merged","correct","open")}
    out["by"]=[rng(list(z)) for z in zip(*(v["by"] for v in grid))]
    out["n"]=len(grid)
    out["complete"]=sum(v["tp"]==v["attacks"] and not v["fp"] for v in grid)
    out["misses"]=dict(Counter(m["id"] for v in grid for m in v["faults"] if not m["hit"]))
    if grid[0]["card"]=="P02":
        out["chords"]=dict(completeAt400=sum(n==6 for n in pitch(grid)),counts=rng(pitch(grid)),
                          allBy80=sum(all(g["80"] for g in v["groups"]) for v in grid))
        for n,rows in enumerate(zip(*(v["groups"] for v in grid)),1):
            out["chords"][str(n)]={k:sum(g[k] for g in rows) for k in ("voicing","30","50","80","c2")}
    if grid[0]["card"]=="P05":
        out["held"]=dict(allSteady=sum(all(g["steady"] for g in v["held"]) for v in grid))
        for n,rows in enumerate(zip(*(v["held"] for v in grid)),1):
            out["held"][str(n)]=dict(steady=sum(g["steady"] for g in rows),
                                     matches=sum(g["hit"] for g in rows),
                                     release=rng([g["release"] for g in rows if g["release"] is not None])
                                             if any(g["release"] is not None for g in rows) else None)
    return out


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--cards",nargs="+",choices=list(START),default=list(START))
    ap.add_argument("--smoke",action="store_true",help="Use just offsets 0, 64 and 256")
    args=ap.parse_args()
    if not re.fullmatch("[A-Za-z0-9]+",args.name) or len(args.cards)!=len(set(args.cards)):
        ap.error("Use a fresh alphanumeric name and distinct takes")
    versions=known()
    dest=WORK/args.name
    dest.mkdir()
    path=WORK/"ref/development"
    meta=dict(start=stamp(),versions={k:versions[k] for k in ("host","binary")},
              source={str(p):sha(p) for p in [Path(__file__),Path("bench/phase6_live_replay.py"),
                      Path("bench/phase6_score.py")]},smoke=args.smoke,
              cards=args.cards,rate=RATE,width=WIDTH,clock="requested",summary={})
    write(dest/"run.json",meta)
    for card in args.cards:
        refpath=path/(card+".json")
        ref=read(refpath)
        samples=source(card,versions)
        if ref["frames"]!=len(samples) or ref["split"]!="development":
            raise ValueError("Changed timing labels or group")
        folder=dest/card
        folder.mkdir()
        records=[]
        phases=[0,64,256] if args.smoke else list(alignments(card))
        for i,prefix in enumerate(phases):
            whole=np.pad(samples,(prefix,0))
            payload,log=render(whole)
            # A sustained voice at a cut is a result. Never create a missing
            # Off or omit that alignment from the denominator.
            events,voices=wire(payload,prefix,len(whole),require_closed=False)
            result=inspect(ref,events,voices)
            z=folder/f"{prefix}.csv.gz"
            z.write_bytes(gzip.compress(payload,compresslevel=3,mtime=0))
            (folder/f"{prefix}.txt").write_bytes(log)
            records.append(dict(prefix=prefix,wire=sha(z),log=digest(log),data=result))
            if i%16==0 or i+1==len(phases):
                print(stamp(),card,i+1,"of",len(phases),result["by"][-3:],result["fp"],flush=True)
        stats=summarize(records)
        write(folder/"results.json",dict(reference=sha(refpath),input=digest(samples.tobytes()),
                                         records=records,stats=stats))
        print(card,stats.get("held",stats.get("chords",stats["tp"])),flush=True)
        meta["summary"][card]=dict(file=sha(folder/"results.json"),stats=stats)
        write(dest/"run.json",meta)
    if known()!=versions:
        raise ValueError("Changed host or build")
    meta["end"]=stamp()
    write(dest/"run.json",meta)


if __name__=="__main__":
    main()
