"""Development controls for a lower string changing mode while already sounding.

Reweight bands of existing N01 DI offline, preserving their phases. N02 and P05
are independent recorded upper attacks. Only mono mixtures enter native replay.
Do not infer the frequency of this failure on an actual sustainer.
"""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import numpy as np

from phase6_score import at, until, validate
from phase6_surge import convert
from v05_eval import (BUILD, MS, RATE, REASONS, annotate, decode, delivered, digest,
                      read, replay, sha, source, stamp, write)
from v05_held import bed
from v05_intervals import move
from v06_compare import OUT, need

LAB = OUT.parent / "v06-lab"
PRIOR = (1 << 31) - 1
START = 200 * MS
SHIFT = 835 * MS + 11
CUT = 1715 * MS + 23
END = 2121 * MS + 9
LENGTH = END + 205 * MS
ORDER = (2, 3, 4, 5)
ROOTS = (0, 2, 5, 6, 10, 12)
DYNAMICS = {"slow":(485, .23), "quick":(41, .23), "bright":(92, .024),
            "swell":(230, .085), "fast":(19, .12), "plain":(241, 1.)}


@lru_cache(maxsize=3)
def data(card):
    need(card in ("N01", "N02", "P05"), "Use only designated development files")
    return source(card)


@lru_cache(maxsize=9)
def component(index, order, family):
    """Smooth frequency masks, made once per development parent for this test only."""
    x,n = bed(data("N01"), index, False, END)
    a = x.astype(float)
    length = 1 << (END+2*RATE-1).bit_length()
    f = np.fft.rfftfreq(length, 1./RATE)
    hz = 440 * 2**((36-69)/12)
    mask = np.zeros_like(f)
    for h in range(order, 13 if family else order + 1, order):
        # Keep natural motion within the band. Avoid spectral leakage into
        # a neighbouring order. Add no artificial phase or oscillation.
        distance = abs(f - hz*h)
        mask += .5 + .5*np.cos(np.pi*np.clip((distance-10)/17,0,1))
    part = np.fft.irfft(np.fft.rfft(a, n=length)*mask, n=length)[:END]
    span = slice(SHIFT-100*MS, CUT)
    gain = min(48., float(np.linalg.norm(a[span])/max(1.e-6,np.linalg.norm(part[span]))))
    return a,n,part,gain


def mixture(index, order, family, mode, upper=None, level=0, timing="solo", skew=0):
    a,n,part,gain = component(index,order,family)
    delay, depth = DYNAMICS[mode]
    start = SHIFT+skew
    pos = np.arange(END)
    change = .5-.5*np.cos(np.pi*np.clip((pos-start)/(MS*delay),0,1))
    if mode in ("swell","fast"):
        change *= .5+.5*np.cos(np.pi*np.clip((pos-start-delay*MS-226*MS)/(MS*delay),0,1))
    if mode == "plain":
        change[:] = 0
    # The original prefix is identical in every solo/positive comparison.
    x = np.zeros(LENGTH)
    x[:END] = (1.-(1.-depth)*change)*a + (1.-depth)*change*part*gain
    low_stop = CUT if timing == "bass-first" else END
    x[low_stop-8*MS:low_stop] *= np.linspace(1,0,8*MS)
    x[low_stop:] = 0
    notes = [move(n,0,low_stop,n["id"])]
    if upper:
        entry = start + (385 if timing == "late" else 38)*MS
        stop = END if timing in ("bass-first","late") else CUT
        offset = entry - START
        y,m = bed(data(upper[0]),upper[1],False,stop-offset)
        x[offset:stop] += y*10**(level/20.)
        notes.append(move(m,offset,stop,m["id"]))
    # Identical gain for solo, pair and plain controls including soft entries.
    x = (x*.55).astype("<f4")
    need(np.isfinite(x).all() and np.max(abs(x))<1, "Invalid level")
    ref = dict(card="N01", rate=RATE, frames=len(x), notes=notes, split="development-derivative")
    validate(ref)
    return x,ref


def cases(group):
    for i,root in enumerate(ROOTS):
        if group in ("solo","small","extended"):
            if group=="small" and i not in (0,3,4):
                continue
            if group!="extended":
                yield root,2,False,"plain"
            for k in ORDER:
                for family in (False,True):
                    modes = ("swell","fast") if group=="extended" else ("slow","quick","bright")
                    for mode in modes:
                        yield root,k,family,mode
        elif group in ("pairs","plain","quiet","other"):
            for k in (2,3):
                for family in (False,True):
                    for timing in ("bass-first","upper-first","late"):
                        for db in ((-12,-18) if group=="quiet" else (0,-6)):
                            upper = ("N02",2*(i%4)+k-2)
                            if group=="other":
                                upper = ("P05",k-2)
                            mode = "plain" if group=="plain" else ("slow" if family else "quick")
                            if mode=="plain" and family:
                                continue
                            yield root,k,family,mode,upper,db,timing
        else:
            raise ValueError(group)


def grade(ref, events, rate, length):
    def local(t):
        return (t*RATE+rate-1)//rate
    records=decode((local(u),local(d),*e) for u,d,*e in delivered(events,length))
    result=annotate(ref,records)
    voices={v["seq"]:v for v in records[0]}
    low=result["matched"][0]
    high=result["matched"][1] if len(result["matched"])==2 else None

    def stable(m):
        if not m or not m["hit"]:
            return False
        t=m["off"]-20*MS
        v=voices[m["seq"]]
        return v["on"]<=t<until(v) and abs(at(v,t)-m["key"])<=.5

    def tight(m):
        return stable(m) and m["release"] is not None and -16<=m["release"]<=80

    row=dict(low=low["hit"], kept=stable(low), stopped=tight(low), high=bool(high),
             high30=bool(high and high["hit"] and high["ms"]<=30),
             high50=bool(high and high["hit"] and high["ms"]<=50),
             high80=bool(high and high["hit"]), upper=tight(high),
             extras=result["fp"], extraKeys=[int(round(e["pitch"])) for e in result["extras"]],
             stray=int(result["fp"]>0), early=result["early"], late=result["late"],
             hung=result["hanging"], open=result["open"], valid=low["valid"], tune=low["inTune"],
             clean=tight(low) and (not high or tight(high)) and not result["fp"] and not result["open"])
    return row, result


def combine(rows):
    s=Counter(cases=len(rows))
    for r in rows:
        s.update({k:int(v) for k,v in r.items() if k!="extraKeys"})
    s["keys"]=dict(Counter(key for r in rows for key in r["extraKeys"]))
    return dict(s)


def compress(path, doc):
    path.write_bytes(gzip.compress(json.dumps(doc,separators=(",",":"),allow_nan=False).encode(),mtime=0))


def run(args):
    root=OUT/args.name
    need(re.fullmatch("[a-zA-Z0-9-]+",args.name) is not None,"New experiment name required")
    root.mkdir(parents=True)
    exe=(BUILD if args.build=="v05" else OUT.parent/args.build)/"replay-native.exe"
    setup=dict(utc=stamp(),args=vars(args),exe=sha(exe),script=sha(Path(__file__)),
               inputs={k:data(k)[0]["source"] for k in ("N01","N02","P05")},results={})
    write(root/"run.json",setup)
    for group in args.groups:
        for rate in args.rates:
            rows=[]
            for j,key in enumerate(cases(group)):
                x,r=mixture(*key)
                y=x if rate==RATE else convert(x,rate)
                raw,log=replay(exe,y,args.flags,rate=rate,debug=True)
                grade_row,result=grade(r,raw["events"],rate,len(y))
                rows.append(dict(case=key,hash=digest(y.astype("<f4").tobytes()),score=grade_row))
                if not args.light:
                    compress(root/f"{group}-{rate}-{j}.json.gz", dict(source=key,reference=r,
                             events=raw["events"],decisions=log.decode().splitlines(),result=result))
                if j%30==29:
                    print(stamp(),group,rate,j+1,flush=True)
            summary=combine([r["score"] for r in rows])
            print(group,rate,summary,flush=True)
            setup["results"][f"{group}-{rate}"]=dict(summary=summary,rows=rows)
            write(root/"run.json",setup)
    need(sha(exe)==setup["exe"] and sha(Path(__file__))==setup["script"], "Build or probe changed")
    setup["end"]=stamp()
    write(root/"run.json",setup)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--groups",nargs="+",default=["solo"])
    ap.add_argument("--build",default="v06-lab")
    ap.add_argument("--rates",nargs="+",type=int,choices=(44100,48000),default=[48000])
    ap.add_argument("--flags",type=int)
    ap.add_argument("--light",action="store_true")
    run(ap.parse_args())
