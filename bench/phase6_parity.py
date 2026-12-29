"""Compare whole development takes at the core, wrapper and paced capture boundaries."""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess

from phase6_capture import WORK, DEV, MODULE, digest, artifacts, write, read, sha
from phase6_score import replayed, captured
from session_b import RATE, load_card

TIMING = MODULE.parents[3]/"host-test.exe"


def canonical(rows):
    result=[]
    for t,_,kind,ch,x,y,ident,tune in rows:
        if kind not in (0,1,2) or tune or (kind==2 and y!=0):
            raise ValueError("Unexpected wire format")
        # The channel-bend transport does not encode a note ID on pitch messages.
        result.append([t,kind,ch,x,y,-1 if kind==2 else ident])
    return result


def render(audio, mode, width):
    cmd=[str(TIMING),str(MODULE.resolve()),"--timing"]
    p=subprocess.run(cmd,input=struct.pack("<4i",RATE,len(audio)//4,mode,width)+audio,
                     capture_output=True,timeout=180)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-1000:])
    data=json.loads(p.stdout)
    if 4*data["samples"]!=len(audio):
        raise ValueError("Host lost frames")
    out=[]
    for t,kind,c,x,y,z in data.pop("events"):
        if kind==2:
            if x!=129:
                raise ValueError("Unknown CC")
            out.append([t,kind,c+1,y+128*z,0,-1])
        elif kind in (0,1):
            out.append([t,kind,c+1,x,y,z])
        else:
            raise ValueError("Unsupported type")
    return out,data


def same(a,b,label):
    if a!=b:
        i=next((j for j,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
        raise ValueError(f"{label} event {i} expected {a[i:i+1]} got {b[i:i+1]}")


def compare(engine,card,source,passes,do_render,check_version=True):
    ref=read(WORK/"ref/development"/(card+".json"))
    audio=load_card(card).astype("<f4",copy=False).tobytes()
    rec=read(source/(card+".json"))
    if rec["source"]!=ref["source"] or rec["reference"]!=sha(WORK/"ref/development"/(card+".json")):
        raise ValueError("Changed replay source or references")
    raw=gzip.decompress((source/(card+".json.gz")).read_bytes())
    if rec["eventHash"]!=digest(raw):
        raise ValueError("Changed replay")
    rows=canonical(replayed(json.loads(raw),ref["frames"]))
    h=digest(json.dumps(rows,separators=(",",":")).encode())
    result=dict(engine=engine,card=card,count=len(rows),wire=h,reports=[],renders=[])
    for p in passes:
        m=read(p/"run.json")
        if m["plugin"]!=engine or m["cards"][card]["input"]!=digest(audio):
            raise ValueError("Incorrect source or engine")
        if check_version and any(m[k]!=v for k,v in artifacts(engine).items()):
            raise ValueError("Build or host no longer matches")
        same(rows,canonical(captured(p,card,ref,"block")),str(p)+"/"+card)
        result["reports"].append([str(p),sha(p/"run.json"),m["cards"][card]["events"]])
    if do_render:
        # A sequenced pass toggles dry in place with capture on. The second pass
        # checks dry unity across regular changes of block size and the final tail.
        for width,bits in [(-1,4|8|16),(0,2)]:
            wire,cost=render(audio,bits|int(engine=="v01"),width)
            same(rows,wire,f"{engine}/{card}/{width}")
            result["renders"].append(dict(width=width,flags=bits,**cost))
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--timing",action="store_true",help="Also exercise dry and diagnostic capture on both models")
    ap.add_argument("--offline-only",action="store_true",help="Compare the core to test host before paced runs")
    args=ap.parse_args()
    if not args.name.isalnum() or args.offline_only and not args.timing:
        ap.error("Use a new alphanumeric name and at least one host")
    dest=WORK/args.name
    dest.mkdir()
    versions=lambda: {p.name:sha(p) for p in (TIMING,MODULE)}
    manifest=dict(versions=versions(),results=[])
    for key,path,pair in [("v01","oldGains/0_0",("Controls/2v01","Controls/3v01")),
                          ("p6","finalSettings/13_0",("Built/1p6","Built/2p6"))]:
        for card in DEV:
            passes=[] if args.offline_only else [WORK/p for p in pair]
            row=compare(key,card,WORK/path,passes,args.timing)
            manifest["results"].append(row)
            write(dest/"parity.json",manifest)
            print(key,card,row["count"],"events",len(row["reports"]),"paced",len(row["renders"]),"varied")
    if versions()!=manifest["versions"]:
        raise ValueError("Changed host or module")


if __name__=="__main__":
    main()
