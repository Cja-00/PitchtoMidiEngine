"""Collect reasons, nominal candidate availability and first divergences.

Only mixed, unmodified development PCM enters replay. Join with annotations
after replay and compare the entire raw trace to the uninstrumented pass.
"""
import argparse
import gzip
import json
import os
from pathlib import Path
import struct
import subprocess
import numpy as np
from phase6_capture import WORK, DEV, read, sha, write, digest
from phase6_score import DEADLINES, MS
from session_b import load_card, RATE

ACTIONS = ("period", "partials", "restrike", "waveform", "damping", "pairEnd", "replaced", "cluster")
SOURCES = ("period","waveform","partials","cluster","eligible","any")


def instrument(exe, study, card, dest):
    control = read(study/(card+".json"))
    if control["binary"]!=sha(exe) or control["sensitivity"] or control["mode"]!=13:
        raise ValueError("Expected the same default build as the fixed development control")
    x = load_card(card)
    result = subprocess.run([str(exe)], input=struct.pack("<4i",RATE,len(x),13,64)+x.astype("<f8").tobytes(),
            env=dict(os.environ,PITCH_PROPOSALS="1",PITCH_DECISIONS="1"),capture_output=True,check=True)
    output = json.loads(result.stdout)
    h = digest(json.dumps(output["events"],separators=(",",":")).encode())
    if h!=control["eventHash"]:
        raise ValueError("Instrumentation changed the output")
    with gzip.open(dest/(card+".log.gz"),"xb",compresslevel=2) as f:
        f.write(result.stderr)
    time = []
    masks = []
    actions = {}
    for row in result.stderr.splitlines():
        tag, *fields = row.split(b",")
        if tag==b"p":
            time.append(int(fields[0]))
            bits = [int(v,16) for v in fields[1:]]
            masks.append(bits+[bits[0]|bits[1]|bits[2]|bits[3]])
        else:
            kind, ident = int(fields[0]),int(fields[1])
            action = ACTIONS[kind]
            key = (ident,kind in (0,1,2,3,7))
            if key in actions:
                raise ValueError("Repeated decision for a voice")
            actions[key] = dict(action=action,u=int(tag),key=int(fields[3]),member=int(fields[2]),
                                level=float(fields[7]),periodError=float(fields[10]),pick=float(fields[17]))
    if sum(k[1] for k in actions)!=sum(r[1]==0 for r in output["events"]):
        raise ValueError("Missing reason")
    at = np.array(time,dtype="<i8")+1
    if not np.array_equal(at,np.arange(96,len(x)+1,96)):
        raise ValueError("Incomplete hop history")
    mask = np.array(masks,dtype="<u8")
    path=WORK/"ref/development"/(card+".json")
    if sha(path)!=control["reference"]:
        raise ValueError("Changed reference")
    ref=read(path)
    details = []
    for target,match in zip(ref["notes"],control["matched"],strict=True):
        if target["id"]!=match["id"]:
            raise ValueError("Reference mismatch")
        start,end = np.searchsorted(at,[target["lo"],min(target["offHi"],target["on"]+80*MS+1)])
        bit = 1<<(target["key"]-35)
        seen = (mask[start:end]&bit)!=0
        first = {}
        for j,name in enumerate(SOURCES):
            rows = np.flatnonzero(seen[:,j])
            first[name]=(int(at[start+rows[0]])-target["on"])/MS if len(rows) else None
        voice = match.get("voice")
        birth = actions.get((voice,True))
        off = actions.get((voice,False))
        if match["hit"] and (not birth or birth["u"]+1!=match["requested"]):
            raise ValueError("Unexplained matched delivery")
        details.append(dict(id=target["id"],nominal=first,hit=match["hit"],on=birth,off=off,ms=match["ms"]))
    def count(source):
        return [sum(n["nominal"][source] is not None and n["nominal"][source]<=ms for n in details)
                for ms in DEADLINES]
    extra = []
    for e in control["extras"]:
        i = output["events"][e["seq"]][5]
        extra.append(dict(event=e,on=actions[i,True],off=actions.get((i,False))))
    out = dict(card=card,trace=h,details=details,extras=extra,by={k:count(k) for k in SOURCES},
               deadlines=DEADLINES,costWithDiagnostics=output["us"],costWithout=control["cost"]["us"])
    write(dest/(card+".json"),out)
    print(card,len(details),out["by"]["any"],"eligible spectral",out["by"]["eligible"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("study")
    parser.add_argument("exe",type=Path)
    args=parser.parse_args()
    if not args.study.isalnum():
        parser.error("Use an alphanumeric study path")
    source = WORK/args.study
    folder = source/"diagnostics"
    folder.mkdir()
    for card in read(source/"config.json")["cards"]:
        if card not in DEV:
            raise ValueError("Development only")
        instrument(args.exe,source/"13_0",card,folder)
