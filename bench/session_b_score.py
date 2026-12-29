"""Provisional development screens. Never use tracker events to label the DI."""
import argparse
import csv
import hashlib
import json
import numpy as np
from session_b import ROOT, RATE, load_card, sha
from session_b_run import solos


def notes(events,frames):
    active,voices,bend={},[],{}
    for time,kind,ch,key,val,ident in events:
        if not 0<=time<=frames:
            raise ValueError("Out of range")
        addr=(ch,key,ident)
        if kind==0:
            if addr in active:
                raise ValueError("Unresolvable overlapping ID")
            voice=dict(on=time,key=key,ch=ch,id=ident,off=frames,
                       pitch=key+val/100+bend.get(ch,0),changes=[])
            voices.append(voice)
            active[addr]=voice
        elif kind==1:
            active.pop(addr)["off"]=time
        elif kind==2:
            bend[ch]=(key-8192)*48/8192
            for a,v in active.items():
                if a[0]==ch:
                    v["changes"].append((time,v["key"]+bend[ch]))
        elif kind==3:
            for a in list(active):
                if a[0]==ch:
                    active.pop(a)["off"]=time
    return voices


def vst(path,frames):
    with path.open(newline="") as f:
        for row in csv.reader(f):
            offset,t,bus,kind,ch,k,v,i=map(int,row[:8])
            extra=float(row[8])
            if not 0<=offset<t<=frames or bus:
                raise ValueError("Unexpected VST3 sample or bus")
            if kind in [0,1]:
                yield t,kind,ch,k,extra,i
            if kind==65535 and k==129:
                yield t,2,ch,v+128*int(extra),0,i
            if kind==65535 and k in [120,123]:
                yield t,3,ch,k,0,i


def attacks(marks,voices,mapping,crossing="sample"):
    results=[]
    for m in marks:
        card=m["card"]
        source=min(mapping[card]["attacks"],key=lambda a: abs(a["sample"]-m["originalStart"]-.35*RATE))
        if source["key"]!=m["key"] or abs(source["sample"]-m["originalStart"]-.35*RATE)>RATE*.1:
            raise ValueError("Wrong excerpt")
        ref=m["start"]+source[crossing]-m["originalStart"]
        candidates=[v for v in voices if ref<=v["on"]<=ref+.080*RATE]
        def delay(which):
            return round(1000*(min(which)-ref)/RATE,3) if which else None
        correct=[v for v in candidates if abs(v["pitch"]-m["key"])<=.5]
        results.append(dict(card=card,key=m["key"],sourceSample=source[crossing],montageSample=ref,
            ms=delay([v["on"] for v in correct]),
            keyMs=delay([v["on"] for v in candidates if v["key"]==m["key"]]),
            heldMs=delay([v["on"] for v in correct if v["off"]-v["on"]>=.04*RATE])))
    return results


def timing(rows,col="ms"):
    x=[r[col] for r in rows if r[col] is not None]
    return dict(by30=sum(t<=30 for t in x),by50=sum(t<=50 for t in x),by80=len(x),n=len(rows),
                quantiles=np.round(np.percentile(x,[50,95]),2).tolist() if x else [])


def coverage(vs,a,b):
    # Per member. One row every 10 ms, evaluated at the left edge.
    t=np.arange(a,b,480)
    pitch=np.full((len(vs),len(t)),np.nan)
    for i,v in enumerate(vs):
        first,last=np.searchsorted(t,[v["on"],v["off"]])
        if first==last:
            continue
        line=[(v["on"],v["pitch"])]+v["changes"]
        ix=np.searchsorted([u for u,p in line],t[first:last],side="right")-1
        pitch[i,first:last]=np.array([p for u,p in line])[ix]
    return pitch


def pmetrics(card,vs,mapping):
    if card=="P05":
        out=[]
        for c in mapping[card]["cores"]:
            a,b=c["start"],c["end"]
            grid=coverage(vs,a,b)
            out.append(dict(key=c["key"],seconds=(b-a)/RATE,
                longest=round(max([0]+[min(v["off"],b)-max(v["on"],a) for v in vs])/RATE,3),
                sounding=round(float(np.isfinite(grid).any(axis=0).mean()),4),
                inTune=round(float((abs(grid-c["key"])<=.5).any(axis=0).mean()),4)))
        return out
    spans=mapping[card]["regions"]
    if card=="P02":
        out=[]
        for a,b in spans:
            grid=coverage(vs,a,b)
            live=np.isfinite(grid)
            pcs=np.round(grid)%12
            chord=np.stack([(pcs==p).any(axis=0) for p in [0,4,7,11]]).sum(axis=0)
            out.append(dict(peak=int(live.sum(axis=0).max()),
                threeSeconds=round(float(np.sum(chord>=3))/100,2),
                fourSeconds=round(float(np.sum(chord==4))/100,2)))
        return out
    if card=="Z01":
        return [sum(a*RATE<=v["on"]<b*RATE for v in vs) for a,b in [(0,22),(45,68),(91,118)]]
    if card in ("N01","N02","N06"):
        report=[]
        for r in mapping[card]["attacks"]:
            a=r["sample"]
            matched=[v for v in vs if a<=v["on"]<=a+.08*RATE and abs(v["pitch"]-r["key"])<=.5]
            report.append(dict(sample=a,key=r["key"],hold=round((matched[0]["off"]-a)/RATE,3) if matched else 0))
        return report
    return [sum(a<=v["on"]<b for v in vs) for a,b in spans]


def process(groups,gate,solo_only=False):
    mapping=json.loads((ROOT/"map.json").read_text())
    output={}
    paths=[ROOT/g for g in groups]
    manifests=[json.loads((p/"run.json").read_text()) for p in paths]
    if len({(m["rate"],m["width"],m["host"],m["pace"]) for m in manifests})!=1:
        raise ValueError("Mismatched host, sample rate, width or replay mode")
    if not all(m["rate"]==RATE and m["pace"] for m in manifests):
        raise ValueError("Expected paced 48 kHz captures")
    for card in (["solos"] if solo_only else ["solos","P05","P02","P01","P03","P04"]):
        x,marks=solos() if card=="solos" else (load_card(card),[])
        digest=hashlib.sha256(x.astype("<f4",copy=False).tobytes()).hexdigest()
        for path,m in zip(paths,manifests):
            c=m["cards"][card]
            file=path/(card+".csv")
            if c["events"]!=sha(file) or c["input"]!=digest or c["marks"]!=marks or c["frames"]!=len(x):
                raise ValueError("Changed events, input or cue sheet")
            vs=notes(vst(file,len(x)),len(x))
            if len(vs)!=c["starts"]:
                raise ValueError("Dropped event")
            data=dict(starts=len(vs),eof=sum(v["off"]==len(x) for v in vs))
            if card=="solos":
                for crossing in ("sample","lower","upper"):
                    rows=attacks(marks,vs,mapping,crossing)
                    data[crossing]=timing(rows)
                    if crossing=="sample":
                        data["keyOnly"]=timing(rows,"keyMs")
                        data["held40"]=timing(rows,"heldMs")
                        data["detail"]=rows
                        print(path.name,card,len(vs),timing(rows),data["keyOnly"],data["held40"])
            else:
                data["screen"]=pmetrics(card,vs,mapping)
                print(path.name,card,len(vs),data["screen"])
            output.setdefault(path.name,{})[card]=data
    if solo_only:
        return output
    for file in sorted((ROOT/gate).glob("*.json")):
        d=json.loads(file.read_text())
        card=d["card"]
        if d["source"]!=mapping[card]["sha256"]:
            raise ValueError("Mismatched gate input")
        vs=notes(((u+1,kind,ch,k,0,i) for u,kind,ch,k,v,i in d["events"]),d["frames"])
        metrics=pmetrics(card,vs,mapping)
        output.setdefault(gate,{})[file.stem]=dict(starts=len(vs),screen=metrics)
        if card in ("N01","N02","N06"):
            metrics=[sum(r["hold"]>=n for r in metrics) for n in [.001,1,2,3,5]]
        if card in ("N01","N02","N06","Z01","P05"):
            print(file.stem,len(vs),metrics)
    return output


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--groups",nargs="+",default=["jointTimed","mgTimed"])
    parser.add_argument("--gate",default="gate")
    parser.add_argument("--solos-only",action="store_true")
    args=parser.parse_args()
    if not all(s.isalnum() for s in [*args.groups,args.gate]):
        parser.error("Use alphanumeric folder names")
    report=process(args.groups,args.gate,args.solos_only)
    suffix="solos" if args.solos_only else args.gate
    (ROOT/("-".join([*args.groups,suffix])+".json")).write_text(json.dumps(report,indent=2))
