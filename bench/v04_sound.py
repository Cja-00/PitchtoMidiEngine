"""Private fast-playing receiver check. No audio or MIDI ports.

Load the local Surge XT state directly from each new player Set. Send the
same recorded development DI through the built sender, verify the receiver's
complete mapped event stream against a direct run, then examine the audio.
"""
import argparse
from pathlib import Path
import re
import struct
import subprocess
import sys

import numpy as np

from phase6_score import decode, quantiles
from phase6_surge import SURGE, convert, route, sound
from v04_eval import FAST, RATE, annotate, folder, replay, sha, source, stamp, write, digest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native.v04 import live
from native.v04.stage import MODULE, OUT

ARMS={"Rapid":("B",live.PLAYER), "Articulate":("A",live.PLAYER), "Original":("A",live.COMPARE)}


def longest(y, threshold):
    quiet=np.abs(y)<threshold
    flips=np.flatnonzero(np.diff(quiet.astype("i1"),prepend=0,append=0))
    return int(max(flips[1::2]-flips[::2],default=0))


def rests(y,ref,score,rate):
    if ref["card"] not in ("P01","P04"):
        return {}
    result=[]
    for block in score["gaps"]:
        a,b=[round(block[k]*rate/RATE) for k in ("start","end")]
        quiet=1000.*longest(y[a:b],.001)/rate
        result.append(dict(id=block["id"],length=block["ms"],quiet=quiet,
                           midi=block["quiet"],uncut=block["uncut"],certain=block["certain"]))
    return dict(gaps=len(result),quiet3=sum(n["quiet"]>=3 for n in result),
                quiet10=sum(n["quiet"]>=10 for n in result),
                uncut3=sum(n["quiet"]>=3 and n["uncut"] for n in result),
                uncut10=sum(n["quiet"]>=10 and n["uncut"] for n in result),
                points=result)


def dominant(y,ref,score,rate):
    """Audio evidence at 20–50 ms from each nominal attack in a scale/riff.

    A dominant peak near the intended fundamental is not itself a new
    onset. Also require a distinct matched Note On by 30 ms. Keep prior
    ringing, late starts and near-zero output in the denominator.
    """
    if ref["card"] not in ("P01","P04"):
        return {}
    result=[]
    size=16384
    for n,m in zip(ref["notes"],score["matched"],strict=True):
        t=n["on"]/RATE
        a,b=round(rate*(t+.020)),round(rate*(t+.050))
        signal=y[a:b].astype(float)
        window=np.hanning(len(signal))
        spectrum=abs(np.fft.rfft(window*signal,size))*2/window.sum()
        k=int(np.argmax(spectrum[1:-1]))+1
        l,c,r=np.log(np.maximum(1.e-12,spectrum[k-1:k+2]))
        shift=np.clip(.5*(l-r)/min(-1.e-9,l-2*c+r),-.5,.5)
        hz=(k+shift)*rate/size
        cents=float(100*(69+12*np.log2(hz/440)-n["initial"]))
        level=float(20*np.log10(max(1.e-10,spectrum[k])))
        sender=m["hit"] and m["beforeOff"] and not m["wrong"] and m["ms"]<=30
        ok=sender and abs(cents)<=50 and level>-60
        result.append(dict(id=n["id"],cents=cents,db=level,clean30=sender,ok=ok))
    return dict(eligible=len(result),passed=sum(v["ok"] for v in result),
                clean30=sum(v["clean30"] for v in result),points=result)


def render(dest,module,host,x,patch,which,tag,rate,width,expected,ref):
    raw=dest/(tag+".f32")
    path=dest/(tag+".csv")
    payload=(struct.pack("<i",len(patch))+patch+struct.pack("<i",len(x))+x.astype("<f4").tobytes())
    args=[str(host),str(module.resolve()),str(SURGE),str(rate),str(width),"5",str(raw),str(path),which]
    run=subprocess.run(args,input=payload,capture_output=True,timeout=180)
    log=run.stdout.decode(errors="replace")+"\n"+run.stderr.decode(errors="replace")
    (dest/(tag+".txt")).write_text(log,encoding="utf8")
    if run.returncode:
        raise RuntimeError(log[-600:])
    voices,mapped=route(path,expected,width)
    y=np.fromfile(raw,dtype="<f4")
    if len(y)!=len(x)+2*rate:
        raise ValueError("Truncated audio")
    report=sound(ref["card"],rate,y,voices,ref)
    if report["tail"]>=.0001:
        raise ValueError("Persistent receiver audio")
    def to_source(t):
        return (t*RATE+rate-1)//rate
    # These are actual sample offsets at the receiver in this synchronous
    # host. No wall clock, conversion charge or physical interface.
    decoded=decode((to_source(t),to_source(t),*rest,0.) for t,*rest in expected)
    s=annotate(ref,decoded)
    gaps=rests(y,ref,s,rate)
    hits=dominant(y,ref,s,rate)
    row=dict(key=tag,frames=len(x),voices=len(voices),mapped=mapped,wire=sha(path),
             output=sha(raw),state=digest(patch),fp=s["fp"],by=s["by"],clean=s["clean"],
             gaps=gaps,dominant=hits,**report)
    print(tag,len(voices),"on/off, stable",report["passed"],report["checks"],
          "clean30+peak",hits.get("passed"),"uncut10",gaps.get("uncut10"),
          "tail ms",round(report["lastAboveMs"],2),flush=True)
    return row


def checked_build(name):
    if not re.fullmatch("v04-[a-zA-Z0-9-]+",name):
        raise ValueError("Expected a private build")
    return OUT/name


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--build",default="v04-articulate")
    ap.add_argument("--install",action="store_true")
    ap.add_argument("--cards",nargs="+",choices=FAST+("P02","P05"),default=list(FAST)+["P05","P02"])
    ap.add_argument("--rates",type=int,nargs="+",choices=(48000,44100),default=[48000,44100])
    ap.add_argument("--widths",type=int,nargs="+",choices=(32,64,128,256),default=[64])
    ap.add_argument("--arms",nargs="+",choices=list(ARMS),default=list(ARMS))
    ap.add_argument("--repeat",type=int,choices=(1,2,3),default=1)
    args=ap.parse_args()
    root=checked_build(args.build)
    module=(Path.home()/"AppData/Local/Programs/Common/VST3" if args.install else root)/MODULE
    host=root/"receiver-test.exe"
    engine=root/"replay-native.exe"
    if args.install and sha(module)!=sha(root/MODULE):
        raise ValueError("Installed binary differs from the build")
    templates,_=live.sets()
    if args.install:
        for name,body in templates.items():
            if (live.PROJECT/name).read_bytes()!=body:
                raise ValueError("Unexpected project changes")
    patches={k:live.processor(data) for k,data in templates.items()}
    files=[host,engine,module,SURGE,Path(__file__),Path(live.__file__)]
    def hashes():
        return {f.name:sha(f) for f in files}
    manifest=dict(begin=stamp(),config=vars(args),files=hashes(),rows=[])
    dest=folder(args.name)
    for rate in args.rates:
        for card in args.cards:
            ref,audio,_=source(card)
            x=convert(audio,rate)
            pcm=digest(x.tobytes())
            if abs(x).max()>1:
                raise ValueError("Clipping on conversion")
            wires={}
            for arm in args.arms:
                which,name=ARMS[arm]
                if which not in wires:
                    packet,_=replay(engine,np.pad(x,(0,2*rate)),127 if which=="B" else None,rate=rate)
                    wires[which]=[[t+1,k,c,n,v,0 if k==2 else ident] for t,k,c,n,v,ident in packet["events"]
                                  if t+1<len(x)+2*rate]
                for width in args.widths:
                    for trial in range(1,args.repeat+1):
                        tag=f"{rate}-{width}-{card}-{arm}-{trial}"
                        row=render(dest,module,host,x,patches[name],which,tag,rate,width,wires[which],ref)
                        manifest["rows"].append(dict(arm=arm,rate=rate,width=width,card=card,
                                                     trial=trial,input=pcm,**row))
                        write(dest/"report.json",manifest)
    if manifest["files"]!=hashes():
        raise ValueError("Tool or receiver changed")
    manifest["end"]=stamp()
    write(dest/"report.json",manifest)


if __name__=="__main__":
    main()
