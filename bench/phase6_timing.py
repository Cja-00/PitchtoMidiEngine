"""Recheck complete P6 and common cost runs from the retained records.

Read-only on all inputs. No synth or detector loading. Keep partial blocks,
observer variants, maxima and every miss, even in the 30 s warm-up.
"""
import argparse
import gzip
from pathlib import Path
import re

import numpy as np

from phase6_budget import ARMS, OUT, LOADS, observe, stats
from phase6_capture import WORK, read, write, sha, clock
from phase6_cost import COLUMNS, analyze, dist

def longest(mask):
    edges=np.flatnonzero(np.diff(np.r_[False,mask,False]))
    return int(max(edges[1::2]-edges[::2],default=0))


def audit_clock(end,wall,wait,rate,nominal,summary,fixture):
    """Recount deadlines. Split short tail blocks from the declared widths."""
    width=np.diff(np.r_[0,end])
    if not len(width) or np.any(width<1) or np.any(width>256):
        raise ValueError("Out of range block sizes")
    expected={nominal} if nominal>0 else {32,48,64,96,128,192,256}
    warm=end<=30*rate
    # In the common host the block straddling 30 s belongs to the next period.
    budget=width*(1.e9/rate)
    over=wall>budget
    slips=wall+wait>budget
    for section,mask in (("warm",warm),("steady",~warm)):
        m=summary[section]
        if ((mask&over).sum()!=m["over"] or (mask&slips).sum()!=m.get("slip",m.get("slips"))
                or mask.sum()!=m["blocks"]):
            raise ValueError("Timing totals do not reconcile")
    def where(i):
        tick=int(end[i]-1)%(30*rate)
        name=next((f["id"] for f in fixture if f["start"]<=tick<f["end"]),"padding")
        return dict(end=int(end[i]),width=int(width[i]),us=wall[i].item()*.001,
                    waitUs=wait[i].item()*.001,phase=tick,fixture=name)
    def peak(delay):
        return where(int(np.argmax(np.where(warm,-np.inf,delay))))
    sizes={}
    for n in np.unique(width[~warm]):
        ix=(width==n)&~warm
        sizes[str(n)]=dict(n=int(ix.sum()),regular=int(n) in expected,
                ratio=dist(wall[ix]/budget[ix]),over=int(over[ix].sum()),slips=int(slips[ix].sum()))
    p99=[v["ratio"][2] for v in sizes.values() if v["regular"]]
    if not p99 or (wall<0).any() or (wait<0).any():
        raise ValueError("No complete regular blocks")
    unique=np.unique((end[over&~warm]-1)%(30*rate),return_counts=True)
    repeats=max(unique[1],default=0)
    return dict(first=where(0),peak=peak(wall),worstRatio=peak(wall/budget),
                worstSlip=peak(wall+wait-budget),
                maxSuccessiveOver=longest(over[~warm]),maxSuccessiveSlip=longest(slips[~warm]),
                mostOverAtSameSample=int(repeats),sizes=sizes,worstRegularP99=max(p99),
                partialOver=sum(v["over"] for v in sizes.values() if not v["regular"]),
                partialSlips=sum(v["slips"] for v in sizes.values() if not v["regular"]))


def load_limits(folder,rate,checksum):
    manifest=read(folder/f"{rate}.json")
    if (sha(folder/f"{rate}.f32")!=checksum or manifest["sha"]!=checksum
            or manifest["rate"]!=rate or manifest["frames"]!=30*rate):
        raise ValueError("Unexpected measurement fixture")
    return manifest["fixtures"]


def callback(folder,meta):
    cfg=meta["settings"]
    arms=[(1,0),(0,0),(1,1)] if cfg["observer"] else [(1,0)]
    seconds=cfg["seconds"]
    paced=int(not cfg["offline"])
    want=[f"{r}_{w}_{seconds}_{paced}{t}{c}" for w in cfg["widths"] for r in cfg["rates"] for t,c in arms]
    if list(meta["records"])!=want:
        raise ValueError("Expected complete callback schedule")
    all_rows={}
    sig={}
    for key,checksum in meta["records"].items():
        path=folder/(key+".json")
        if sha(path)!=checksum:
            raise ValueError("Measurement changed")
        z=read(path)
        rate,width=z["rate"],z["width"]
        fixture=load_limits(OUT/cfg["inputs"],rate,meta["versions"][str(rate)])
        if (z["seconds"]!=seconds or z["paced"]!=paced or z["versions"]!=meta["versions"]
                or z["events"][0]!=z["events"][1] or not z["events"][0] or z["peakEvents"]>z["capacity"]
                or sig.setdefault(rate,(z["events"],z["wire"]))!=(z["events"],z["wire"])):
            raise ValueError("Inconsistent callbacks or messages")
        snap=np.asarray(z["memory"],dtype=np.int64)
        if (snap.shape[1]!=6 or (np.diff(snap[:,0])<0).any() or snap[-1,0]!=(30+3*seconds)*rate
                or int(snap[:,2].max()-snap[0,1])!=z["peakOverBase"]):
            raise ValueError("Inconsistent snapshots")
        scale=3*seconds
        active=[s for s in z["memory"] if s[0]>=rate*30]
        if (active[-1][3]-active[0][3]!=z["steadyPrivateDelta"] or
                max(row[3] for row in active)!=z["peakPrivate"]):
            raise ValueError("Inconsistent private memory")
        row=dict(rate=rate,width=width,trace=z["trace"],capture=z["capture"],seconds=seconds,
                 events=z["events"],wire=z["wire"],peakEvents=z["peakEvents"],voices=z["maxVoices"],
                 meanUs=z["meanProcessUs"],threadCores=z["threadCPUSeconds"]/scale,
                 privateGrowth=z["steadyPrivateDelta"],privatePeakIncrease=z["steadyPeakPrivateDelta"],
                 peakWS=z["peakWS"],peakIncrement=z["peakOverBase"],initialPrivateDelta=z["privateIncrease"],
                 loopSeconds=z["wallNs"]*1.e-9,speed=(30+scale)*1.e9/z["wallNs"],
                 meanCycles=sum(p[2] for p in z["stages"][1:])/sum(p[0] for p in z["stages"][1:]))
        if z["trace"]:
            trace=folder/(key+".bin")
            if sha(trace)!=z["traceHash"] or analyze(trace,z)!=z["summary"]:
                raise ValueError("Changed trace or summary")
            t=np.fromfile(trace,dtype=COLUMNS)
            row["clock"]=audit_clock(t["end"],t["wall"],t["late"],rate,width,z["summary"],fixture)
            row["summary"]={k:{p:v for p,v in r.items() if p!="sizes"} for k,r in z["summary"].items()}
            del t
        all_rows[key]=row
    return all_rows


def common(folder,meta):
    cfg=meta["settings"]
    want=[f"{rate}-{width}-{arm}" for rate,width,arm in meta["schedule"]]
    matrix={f"{r}-{w}-{a}" for r in cfg["rates"] for w in cfg["widths"] for a in ARMS}
    if list(meta["records"])!=want or len(want)!=len(matrix) or set(want)!=matrix:
        raise ValueError("Incomplete common schedule")
    out={}
    for key,h in meta["records"].items():
        path=folder/(key+".json")
        if sha(path)!=h:
            raise ValueError("Measurement changed")
        z=read(path)
        rate,width,span=z["rate"],z["width"],z["span"]
        if (key!=f"{rate}-{width}-{z['arm']}" or z["key"]!=key or span!=cfg["seconds"]
                or z["fixture"]!=meta["fixtures"][str(rate)]):
            raise ValueError("Wrong identity or condition")
        fixture=load_limits(LOADS,rate,z["fixture"])
        for suffix in (".clock",".txt",".csv.gz"):
            if sha(folder/(key+suffix))!=z["files"][key+suffix]:
                raise ValueError("Changed trace")
        t=clock(folder/(key+".clock"),(30+3*span)*rate,width)
        if stats(t,rate,span)!=z["summary"]:
            raise ValueError("Timing summary does not match trace")
        c=audit_clock(t[:,0],t[:,2],t[:,1],rate,width,z["summary"],fixture)
        del t
        with gzip.open(folder/(key+".csv.gz"),"rb") as stream:
            wire=observe(stream.read(),width,rate,span)
        wire["resets"]=[list(r) for r in wire["resets"]]
        if wire!=z["wire"] or len(wire["copies"])!=1+span//10:
            raise ValueError("Changed events or copies")
        m=z["processMemory"]
        memory=None
        if m:
            memory=dict(n=len(m),peakWS=max(e["peak"] for e in m),maxPrivate=max(e["private"] for e in m),
                        delta=m[-1]["private"]-m[0]["private"],peakCommit=max(e["peakCommit"] for e in m))
        out[key]=dict(rate=rate,width=width,arm=z["arm"],duration=z["seconds"],memory=memory,
                processCores=z["processSeconds"]/z["seconds"] if z["processSeconds"] is not None else None,
                setup=z["setupChecked"],latency=z["declaredLatency"],clock=c,summary=z["summary"],wire=wire)
    return out


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("inputs",nargs="+")
    args=ap.parse_args()
    if (not re.fullmatch("[A-Za-z0-9]+",args.name) or len(set(args.inputs))!=len(args.inputs)
            or any(not re.fullmatch("p6-[A-Za-z0-9-]+",v) for v in args.inputs)):
        ap.error("Select unique cost runs")
    out=WORK/args.name
    out.mkdir()
    report=dict(source=sha(Path(__file__)),runs={})
    for name in args.inputs:
        folder=OUT/name
        meta=read(folder/"run.json")
        if meta["settings"]["name"]!=name or not meta.get("end"):
            raise ValueError("Unfinished or renamed run")
        rows=(common if "schedule" in meta else callback)(folder,meta)
        audited=[r for r in rows.values() if "clock" in r]
        report["runs"][name]=dict(origin=sha(folder/"run.json"),rows=rows)
        print(name,len(rows),"runs,",len(audited),"logged.",
              sum(r["summary"]["steady"]["blocks"] for r in audited),"steady callbacks.",
              sum(r["summary"]["steady"]["over"] for r in audited),"over.",
              sum(r["summary"]["steady"].get("slip",r["summary"]["steady"].get("slips")) for r in audited),
              "with wake latency.",flush=True)
    write(out/"report.json",report)


if __name__=="__main__":
    main()
