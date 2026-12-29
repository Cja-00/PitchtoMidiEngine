"""Explain the P02 roll-1 failure using the frozen build's offline diagnostics.

Requires the completed P02 alignment run. Never passes the reference, file name
or any auxiliary signal into the native executable. All diagnostic timings are
unpaced. Reject the explanation unless every event matches the measured VST3.
"""
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import struct
import subprocess

import numpy as np

from phase6_capture import WORK, MODULE, sha, read, write, digest
from phase6_diagnostics import ACTIONS
from phase6_live_replay import source, known, wire, PREFIXES, RATE, WIDTH
from phase6_parity import canonical, same
from phase6_score import MS, replayed

EXE=MODULE.parents[3]/"replay-native.exe"
CARD="P02"
GROUP="chord-3"
PITCH=36


def reasons(raw,prefix,first,last):
    actions=[]
    low=[]
    proposals=[]
    for line in raw.splitlines():
        fields=line.split(b",")
        mask=fields[0]==b"p"
        at=int(fields[int(mask)])+1-prefix
        if not first<=at<last:
            continue
        if mask:
            if len(fields)!=7:
                raise ValueError("Bad proposal")
            bit=1<<(PITCH-35)
            sources=[n for n,v in zip(("period","waveform","partials","cluster","eligible"),fields[2:])
                     if int(v,16)&bit]
            if sources:
                proposals.append(dict(at=at,sources=sources))
        elif len(fields)==20:
            actions.append(dict(at=at,action=ACTIONS[int(fields[1])],voice=int(fields[2]),
                                channel=int(fields[3]),key=int(fields[4]),pitch=float(fields[7]),
                                level=float(fields[8]),error=float(fields[11]),energy=float(fields[13]),
                                novelty=float(fields[15])))
        elif len(fields)==18 and int(fields[1])==PITCH:
            if float(fields[3]) or int(fields[7]):
                low.append(dict(at=at,pitch=float(fields[2]),level=float(fields[3]),fit=float(fields[5]),
                               lines=int(fields[7]),newLines=int(fields[8]),votes=int(fields[9]),
                               voice=int(fields[10]),reason=int(fields[11]),lagKey=float(fields[12]),
                               lagError=float(fields[13]),fraction=float(fields[14])))
        else:
            raise ValueError("Unknown diagnostic record")
    return dict(actions=actions,c2Partials=low,c2Proposals=proposals)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("alignment")
    ap.add_argument("name")
    args=ap.parse_args()
    if not all(re.fullmatch("[a-zA-Z0-9]+",n) for n in (args.alignment,args.name)):
        ap.error("Use alphanumeric names")
    folder=WORK/args.alignment
    meta=read(folder/"run.json")
    versions=known()
    run=folder/CARD/"results.json"
    refs=WORK/"ref/development"/(CARD+".json")
    if (not meta.get("end") or meta["versions"]!={k:versions[k] for k in ("host","binary")}
            or sha(run)!=meta["summary"][CARD]["file"] or meta["width"]!=WIDTH or meta["rate"]!=RATE):
        raise ValueError("Incomplete or changed alignment study")
    score=read(run)
    x=source(CARD,versions)
    if score["reference"]!=sha(refs) or score["input"]!=digest(x.tobytes()):
        raise ValueError("Wrong P02 or labels")
    dest=WORK/args.name
    dest.mkdir()
    report=dict(replay=sha(EXE),source=sha(Path(__file__)),alignment=sha(run),results={})
    for prefix in PREFIXES:
        record,=[m for m in score["records"] if m["prefix"]==prefix]
        path=folder/CARD/f"{prefix}.csv.gz"
        if sha(path)!=record["wire"]:
            raise ValueError("Changed sender stream")
        audio=np.pad(x,(prefix,0)).astype("<f8")
        raw=struct.pack("<4i",RATE,len(audio),13,WIDTH)+audio.tobytes()
        result=subprocess.run([str(EXE)],input=raw,capture_output=True,check=True,timeout=120,
                              env=dict(os.environ,PITCH_PROPOSALS="1",PITCH_DECISIONS="1",PITCH_INSPECT=str(PITCH)))
        events=json.loads(result.stdout)["events"]
        original,_=wire(gzip.decompress(path.read_bytes()),prefix,len(audio),require_closed=False)
        direct=canonical(replayed(events,len(audio),width=WIDTH))
        for e in direct:
            e[0]-=prefix
        same(canonical(original),direct,str(prefix))
        notes=[n for n in read(refs)["notes"] if n.get("group")==GROUP]
        if [n["key"] for n in notes]!=[48,55,64,71]:
            raise ValueError("Unexpected chord")
        first,last=notes[0]["lo"]-20*MS,notes[-1]["on"]+350*MS
        details=reasons(result.stderr,prefix,first,last)
        output=dest/f"{prefix}.log.gz"
        output.write_bytes(gzip.compress(result.stderr,compresslevel=3,mtime=0))
        report["results"][prefix]=dict(log=sha(output),events=len(direct),**details)
        print(prefix,len(direct),"matched events",
              [(a["at"]/MS,a["action"],a["key"]) for a in details["actions"]],flush=True)
    if report["replay"]!=sha(EXE):
        raise ValueError("Executable changed")
    write(dest/"report.json",report)


if __name__=="__main__":
    main()
