"""Prepare one private P02 failure example from existing synchronized recordings.
Does not run a detector, synthesizer or player. No reserve material.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import numpy as np

from phase6_capture import WORK, digest, read, sha, write
from phase6_live_sound import wav, PROJECT, START
from phase6_score import decode
from phase6_listen import save_wav
from session_b import load_card, RATE

START_SAMPLE=21720*48
END_SAMPLE=28800*48
TEMPLATE=Path(__file__).with_name("phase6-chord.html")


def select(rows):
    """Keep all overlaps, including overhang and false starts."""
    result=[]
    for v in rows:
        if v["off"] is None:
            raise ValueError("Need explicit releases")
        if v["on"]>=END_SAMPLE or v["off"]<=START_SAMPLE:
            continue
        result.append({k:v[k] for k in ("on","off","key","velocity","ch") if k in v})
    return sorted(result,key=lambda n:n["on"])


def direct():
    root=WORK/"SurgeDI"
    report=read(root/"report.json")
    entry,=[r for r in report["rows"] if r["card"]=="P02" and r["rate"]==RATE and r["width"]==64]
    audio,wire=root/"48000-64-P02.f32",root/"48000-64-P02.csv"
    if sha(audio)!=entry["output"] or sha(wire)!=entry["wire"]:
        raise ValueError("Direct fixture changed")
    with wire.open(newline="") as f:
        data=[(int(r["sample"]),r["kind"],int(r["member"]),int(r["keyOrWord"]),
              int(r["velocity"]),int(r["id"])) for r in csv.DictReader(f)]
    vs,issues,_=decode((t,t,["on","off","bend"].index(k),c,key,v,i,0.)
                       for t,k,c,key,v,i in data[47:])
    if issues or len(vs)!=entry["notes"]:
        raise ValueError("Unexpected mapped notes")
    return np.fromfile(audio,"<f4"),select(vs),entry


def recorded():
    info=read(WORK/"LiveDI/render.json")
    clip=read(WORK/"LiveMIDI/report.json")["recorded"]
    audio=PROJECT/clip["take"]
    if info["track"]!=audio.name or info["hash"]!=sha(audio) or info["origin"]!=0:
        raise ValueError("Post-mixer take changed")
    x,metadata=wav(audio)
    if info["metadata"]!=metadata or metadata["rate"]!=RATE:
        raise ValueError("Live audio changed")
    start=START["P02"]*RATE
    notes=[dict(key=n["key"],on=round(n["on"]*48)-start,
                off=round(n["off"]*48)-start,velocity=int(n["velocity"])) for n in clip["notes"]]
    return x[start:],select(notes),info


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("name",nargs="?",default="p6-chord")
    args=parser.parse_args()
    if not re.fullmatch("p6-[a-zA-Z0-9-]+",args.name):
        parser.error("Use a fresh p6- name")
    ref=read(WORK/"ref/development/P02.json")
    audio={"di":load_card("P02").astype("<f4")}
    notes={"di":select(ref["notes"])}
    audio["direct"],notes["direct"],meta=direct()
    audio["live"],notes["live"],record=recorded()
    if (digest(audio["di"].tobytes())!=meta["input"] or meta["source"]!=ref["source"]
            or ref["split"]!="development" or ref["rate"]!=RATE
            or [n["key"] for n in notes["di"]]!=[48,55,64,71]):
        raise ValueError("Unexpected reference or source")
    points=record["result"]["P02"]["points"]
    group=[p for p in points if p["id"] in {f"P02-{i:03}" for i in range(9,13)}]
    probe=max(n["on"] for n in notes["di"])+RATE*2//5
    if (len(group)!=4 or not all(p["sample"]==probe and p["passed"] for p in group)
            or [v["key"] for v in notes["live"] if v["on"]<=probe<v["off"]]!=[36,71]
            or [v["key"] for v in notes["direct"] if v["on"]<=probe<v["off"]]!=[48,55,64,71]):
        raise ValueError("Evidence differs from documented example")
    excerpts={k:a[START_SAMPLE:END_SAMPLE] for k,a in audio.items()}
    peak=float(max(abs(a).max() for a in excerpts.values()))
    if peak==0 or any(len(a)!=END_SAMPLE-START_SAMPLE or not np.isfinite(a).all()
                     for a in excerpts.values()):
        raise ValueError("Unusable excerpt")
    gain=min(1.,.24/peak)
    dest=WORK.parent/args.name
    dest.mkdir()
    waves={k:save_wav(dest/(k+".wav"),v,gain) for k,v in excerpts.items()}
    if len(set(waves.values()))!=3:
        raise ValueError("Need three distinct tracks")
    view=dict(notes=notes,start=START_SAMPLE,end=END_SAMPLE,rate=RATE,
              probe=probe,peaks=[round(v["estimate"],2) for v in group])
    blob=json.dumps(view,separators=(",",":"),allow_nan=False)
    slot="<!--P02_DATA-->"
    html=TEMPLATE.read_text(encoding="utf8")
    if html.count(slot)!=1:
        raise ValueError("Expected one data field")
    page=dest/"index.html"
    page.write_text(html.replace(slot,blob.replace("<",r"\u003c")),encoding="utf8",newline="\n")
    write(dest/"audit.json",dict(**view,gain=gain,outputs=waves,di=ref["source"],direct=meta["output"],
               live=record["hash"],template=sha(TEMPLATE),code=sha(Path(__file__)),page=sha(page)))
    print(page.resolve(),gain,view)


if __name__=="__main__":
    main()
