"""Reconcile Live's active MIDI clip with the P6 sender on the same timeline.

Uses only the five P development takes, in their original order. No parameter
search. The leading silence changes attack alignment relative to the running
analysis grid. The host below is unpaced and used only for event identities.
"""
import argparse
import csv
import os
from pathlib import Path
import re
import subprocess
from collections import Counter

import numpy as np

from phase6_capture import WORK, HOST, MODULE, read, write, sha, digest, stamp
from phase6_live_midi import START, RATE, PROJECT, arrangement, probe
from phase6_score import decode, score
from session_b import load_card

WIDTH=128
TIMELINE=279
ROWS=26666                 # P6 sender panel, end of the Live recording
PREFIXES=(0,64,256)        # two observations of the same phase 4 ms apart


def known():
    """Check version, controller and data integrity before offline work."""
    expected=read(WORK/"Built/1p6/run.json")
    if (sha(HOST)!=expected["host"] or sha(MODULE)!=expected["binary"] or
            expected["binary"]!=Path("bench-out/p6-package/validated-module.sha256").read_text().lower().strip()
            or expected["plugin"]!="p6" or expected["rate"]!=RATE):
        raise ValueError("Unexpected P6 or sender build")
    return expected


def source(card,versions):
    if card not in START:
        raise ValueError("Only recorded P development takes")
    audio=load_card(card).astype("<f4",copy=False)
    if digest(audio.tobytes())!=versions["cards"][card]["input"]:
        raise ValueError("Changed PCM")
    return audio


def render(samples):
    """No synthesis. Preserve all VST3 event messages on the requested clock."""
    if samples.dtype!=np.dtype("<f4") or samples.ndim!=1 or not 0<len(samples)<=300*RATE:
        raise ValueError("Expected bounded mono Float32")
    env=dict(os.environ)
    for v in ("PME_PACED","PME_TIMING"):
        env.pop(v,None)
    p=subprocess.run([str(HOST),str(MODULE.resolve()),str(RATE),str(WIDTH)],
                     input=samples.tobytes(),env=env,capture_output=True,check=True,timeout=180)
    verify(p.stderr,len(samples))
    return p.stdout,p.stderr


def verify(stderr,size):
    log=stderr.decode(errors="replace").splitlines()
    if f"processed={size}" not in log or not any(s.startswith("paced=0 ") for s in log):
        raise ValueError("Wrong duration or clock")


def unpack(payload,prefix,size):
    """Undo only the known leading silence. No shift of measured event times."""
    for item in csv.reader(payload.decode("ascii").splitlines()):
        t,end,bus,k,ch,key,arg,ident,q=map(int,item)
        if (end!=min((1+t//WIDTH)*WIDTH,size) or bus or not prefix<=t<size
                or ch not in range(2,8)):
            raise ValueError("Unexpected bus, member or sample")
        if k==65535 and key==129 and 0<=arg<=127 and 0<=q<=127:
            k,key,arg=2,arg+128*q,0
        elif k not in (0,1) or q:
            raise ValueError("Unknown message or tuning")
        yield t-prefix,t-prefix,k,ch,key,arg,ident,0.


def wire(payload,prefix,size,*,require_closed=True):
    events=list(unpack(payload,prefix,size))
    voices,issues,setup=decode(events)
    if issues or setup or (require_closed and any(v["off"] is None for v in voices)):
        raise ValueError("Unexpected sender lifecycle")
    return events,voices


def match(notes,voices):
    """Use the clip's absolute rounded sample, key and nothing else as lookup."""
    def at(t):
        pos=t*RATE/1000
        if abs(pos-round(pos))>.04:
            raise ValueError("Live timing cannot be rounded safely")
        return round(pos)
    d={(at(n["on"]),n["key"]):n for n in notes}
    if len(d)!=len(notes):
        raise ValueError("Two recorded notes share the same pitch and start")
    compared=[]
    for v in voices:
        r=d.pop((v["on"],v["key"]),None)
        if r is None:
            continue
        bend=round((v["initial"]-v["key"])*8192/48)
        pitches=r["cc"].get("-2",[])
        initial=bool(pitches and pitches[0][0]==0 and pitches[0][1]==bend)
        compared.append(dict(live=r["note"],sender=v["id"],member=v["ch"],key=v["key"],
                             on=v["on"],off=v["off"],velocity=v["velocity"],bend=bend,
                             pitch=initial,release=at(r["off"])==v["off"],strike=r["velocity"]==v["velocity"]))
    return dict(sender=len(voices),recorded=len(notes),sameKeyStart=len(compared),
                sameRelease=sum(e["release"] for e in compared),sameVelocity=sum(e["strike"] for e in compared),
                samePitch=sum(e["pitch"] for e in compared),
                exact=sum(e["pitch"] and e["strike"] and e["release"] for e in compared),
                recordedPoints=sum(len(n["cc"].get("-2",[])) for n in notes),
                senderPoints=sum(len(v["points"]) for v in voices),pairs=compared)


def parts(events):
    """Split only after the continuous replay for local fault attribution."""
    results={}
    used=0
    for card,t in START.items():
        data=read(WORK/"ref/development"/(card+".json"))
        start=t*RATE
        section=[(u-start,d-start,*rest) for u,d,*rest in events if start<=d<start+data["frames"]]
        used+=len(section)
        result=score(data,decode(section))
        if result["issues"] or result["open"]:
            raise ValueError("Unexpected inter-clip state")
        results[card]=result
    if used!=len(events):
        raise ValueError("Output in a gap")
    return results


def observations():
    path=WORK/"LiveMIDI/report.json"
    initial=read(path)
    recalled=arrangement("P6 Route Paired")
    results=probe(recalled)
    if not all(n["passed"] for n in results):
        raise ValueError("Recall changed a calibration target")
    orig=initial["recorded"]
    current=arrangement("P6 DI Paired")
    if current["hash"]!=orig["hash"] or current["sources"]!=START:
        raise ValueError("Changed DI test")
    for name,session in [("LiveProbe",recalled),("LiveDI",current)]:
        snd=read(WORK/name/"render.json")
        audio=PROJECT/session["take"]
        if audio.name!=snd["track"] or sha(audio)!=snd["hash"] or snd["metadata"]["rate"]!=RATE:
            raise ValueError("Recorded audio changed")
    return dict(live=sha(path),afterRecall=recalled["hash"],checks=results,
                onResidues=dict(Counter(round(n["on"]*48)%96 for n in orig["notes"])),
                offResidues=dict(Counter(round(n["off"]*48)%192 for n in orig["notes"]))),orig["notes"]


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--use-original",action="store_true",help="Only read the existing private clock-host output")
    args=ap.parse_args()
    if not re.fullmatch("[a-zA-Z0-9]+",args.name):
        ap.error("Choose a fresh alphanumeric name")
    versions=known()
    observed,notes=observations()
    timeline=np.zeros(TIMELINE*RATE,dtype="<f4")
    for c,t in START.items():
        take=source(c,versions)
        timeline[t*RATE:t*RATE+len(take)]=take
    dest=WORK/args.name
    dest.mkdir()
    report=dict(start=stamp(),versions={k:versions[k] for k in ("host","binary")},
                code=sha(Path(__file__)),pcm=digest(timeline.tobytes()),sampleRate=RATE,width=WIDTH,
                live=observed,control=ROWS,results={})
    for prefix in PREFIXES:
        size=prefix+len(timeline)
        if args.use_original:
            base=WORK/"LiveReconstruction"
            raw=(base/f"{prefix}.csv").read_bytes()
            log=(base/f"{prefix}.txt").read_bytes()
            verify(log,size)
        else:
            raw,log=render(np.pad(timeline,(prefix,0)))
        (dest/f"{prefix}.csv").write_bytes(raw)
        (dest/f"{prefix}.txt").write_bytes(log)
        events,voices=wire(raw,prefix,size)
        corr=match(notes,voices)
        states=parts(events)
        print(prefix,"events",len(events),"matches",{k:v for k,v in corr.items() if k!="pairs"})
        for c,v in states.items():
            print(c,v["starts"],v["by"][-3:],"extras",v["fp"],"early",v["early"])
        write(dest/f"{prefix}.json",dict(matches=corr,takes=states))
        report["results"][prefix]=dict(events=len(events),matches=corr["exact"],
                data=digest(raw),log=digest(log),file=sha(dest/f"{prefix}.json"),
                rows=digest(str(events).encode()))
    if known()!=versions:
        raise ValueError("Build changed while running")
    report["end"]=stamp()
    write(dest/"report.json",report)


if __name__=="__main__":
    main()
