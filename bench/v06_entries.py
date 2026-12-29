"""Ringing chord to three separate DI attacks. Keep v0.5 construction and scores.

Vary only the designated development excerpt and overlap. The reference, its
pitch and the three isolated controls are unavailable to native replay.
"""
import argparse
from collections import Counter
import importlib.util
from pathlib import Path
import re
import struct
from unittest.mock import patch

import numpy as np
from phase6_surge import convert
import v05_handoff as earlier
from v06_compare import need
from v06_eval import BUILD, CLARITY, OUT, RATE, digest, read, source
from v06_suite import stage

# The check configuration may be used only on the frozen selection.
DEV={"P01":(24,27,31,35,38,40,44,46), "P04":(3,4,5,10,11,14,17,26)}
CHECK={"P01":(25,32,34,39,48,54,58,61),"P04":(28,34,41,46,51,56,60,66)}


def settings(phase):
    need(phase in ("dev","check"),"Unknown split")
    if phase=="check":
        return CHECK,(-83,-161), (2,4,6), ("room","strong")
    return DEV,(-116,), (1,3,5), ("room","low","strong","light")


def sources():
    return {k:source(k) for k in ("P02","N01","P01","P04")}


def entries(data,phase):
    choices,gaps,groups,roots=settings(phase)
    for card,starts in choices.items():
        for ix,start in enumerate(starts):
            for p,group in enumerate(groups):
                for ri,root in enumerate(roots):
                    gap=gaps[(ix+p+ri)%len(gaps)]
                    # Use the exact original blend, clipping checks, gating
                    # and labelling, changing only the list of admissible cuts.
                    with patch.dict(earlier.EXCERPTS,{card:(start,3)}), patch.object(earlier,"GAPS",gaps):
                        audio,r=earlier.passage(data,group,root,card,gap)
                    yield dict(group=group,root=root,card=card,start=start,gap=gap,
                               key=r["notes"][-3]["key"]),audio,r


def trials(data,args):
    for meta,audio,r in entries(data,args.phase):
        for rate in args.rates:
            x=convert(audio,rate)
            need(np.isfinite(x).all() and abs(x).max()<1,"Clipping")
            info=dict(**meta,rate=rate,frames=len(x),pcm=digest(x.tobytes()))
            yield info,r,struct.pack("<4i",rate,len(x),13,64)+x.astype("<f8").tobytes()


def measure(r,events,frames,rate):
    row,detail=earlier.evaluate(r,events,frames,rate)
    first=detail["matched"][-3]
    row.update(first80=int(first["hit"] and first["beforeOff"] and not first["wrong"]),
               gotFirst=int(first["hit"]),latency=first["ms"] if first["hit"] else None,
               early=detail["early"],late=detail["late"],hung=detail["hanging"])
    return row,detail


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--phase",choices=("dev","check"),default="dev")
    ap.add_argument("--rates",nargs="+",type=int,choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument("--build",default=BUILD.name)
    ap.add_argument("--flags",nargs="+",type=lambda v:None if v=="default" else int(v),
                    default=[CLARITY,None])
    a=ap.parse_args()
    if a.phase=="check":
        from v06_freeze import verify
        verify()
        need(a.build==BUILD.name and a.flags==[CLARITY,None] and a.rates==[RATE,44100],"Frozen only")
    need(re.fullmatch(r"v06-[a-zA-Z0-9-]+",a.build) and
         all(v is None or 0<=v<=0xffffffff for v in a.flags),"Invalid variant")
    spec=importlib.util.spec_from_file_location("texture",stage("texture"))
    impl=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(impl)
    impl.run_trials(sources(),a,trials,measure,__file__)
    for flag in a.flags:
        rows=[r for r in read(OUT/a.name/"run.json")["rows"] if r["flags"]==flag]
        print(flag,len(rows),{k:sum(r[k] for r in rows) for k in
              ("first","first80","by30","by80","n","prior","kept","fp","stale80","clean","open")})


if __name__=="__main__":
    main()
