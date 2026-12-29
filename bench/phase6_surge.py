"""Recorded DI through P6 and installed Surge XT, in process, without a MIDI or audio port."""
import argparse
import csv
import os
from pathlib import Path
import struct
import subprocess
import numpy as np
from phase6_capture import MODULE, WORK, ROOT, RATE, sha, read, write, digest
from phase6_score import decode, until, at, quantiles
from phase6_reference import hz
from phase6_study import run
from session_b import load_card

HOST=MODULE.parents[3]/"receiver-test.exe"
REPLAY=HOST.parent/"replay-native.exe"
SURGE=Path(os.environ.get("CommonProgramFiles","C:/Program Files/Common Files"))/"VST3/Surge Synth Team/Surge XT.vst3/Contents/x86_64-win/Surge XT.vst3"


def convert(x,rate):
    if rate==RATE:
        return x.astype("<f4",copy=False)
    if rate!=44100:
        raise ValueError("Unsupported rate")
    # Symmetric 97-point Hann-windowed sinc at the output timestamp.
    # 147 fractional phases. Zero extension and nearest integer length.
    n=(147*len(x)+80)//160
    y=np.empty(n,dtype="<f4")
    data=np.pad(x.astype(float),(48,49))
    offset=np.arange(-48,49)
    views=np.lib.stride_tricks.sliding_window_view(data,97)
    cut=.90*147/160
    for k in range(147):
        start,phase=divmod(160*k,147)
        dx=offset-phase/147.
        w=cut*np.sinc(dx*cut)*np.where(abs(dx)<=48,.5+.5*np.cos(np.pi*dx/48),0)
        y[k::147]=views[start::160][:len(y[k::147])]@(w/w.sum())
    return y


def route(path, expected, width):
    with path.open(newline="") as f:
        rows=[(int(t),kind,int(c),int(k),int(v),int(ident),int(pid))
              for t,kind,c,k,v,ident,pid in list(csv.reader(f))[1:]]
    rpn,setup={},{}
    for j,(t,kind,c,k,v,ident,pid) in enumerate(rows[:47]):
        if kind!="cc" or t!=(j-47)*width or pid<0:
            raise ValueError("Invalid RPN setup clock or mapping")
        if k in (100,101):
            rpn.setdefault(c,[None,None])[101-k]=v
        if k==6:
            setup[(c,*rpn[c])]=v
    if setup!={(1,0,6):6,(1,0,0):2,**{(c,0,0):48 for c in range(2,8)}}:
        raise ValueError("Range setup mismatch")
    result=[]
    assigned={}
    for t,kind,c,k,v,ident,pid in rows[47:]:
        if kind=="bend" and (pid<0 or assigned.setdefault(c,pid)!=pid):
            raise ValueError("Inconsistent pitch mapping")
        result.append([t,["on","off","bend"].index(kind),c,k,v,ident])
    if len(set(assigned.values()))!=len(assigned):
        raise ValueError("Members share a bend queue")
    if result!=expected:
        raise ValueError("Differences between direct engine and receiver input")
    voices,issues,_=decode((t,t,kind,c,k,v,ident,0.) for t,kind,c,k,v,ident in result)
    if issues or any(v["off"] is None for v in voices):
        raise ValueError("Member cleanup failed "+str(issues))
    return voices,assigned


def stable_peak(y,rate,i,key):
    w=round(.085*rate)
    x=y[i-w:i+w]
    window=np.hanning(len(x))
    size=65536
    spectrum=abs(np.fft.rfft(window*x,size))*2/window.sum()
    f=hz(key)
    # Include enough bins to observe an out-of-tolerance / unbent result.
    a,b=[round(f*2**(delta/12)*size/rate) for delta in (-1.2,1.2)]
    k=int(a+np.argmax(spectrum[a:b+1]))
    l,c,r=np.log(np.maximum(1.e-12,spectrum[k-1:k+2]))
    shift=np.clip(.5*(l-r)/min(-1.e-9,l-2*c+r),-.5,.5)
    freq=float((k+shift)*rate/size)
    return dict(estimate=freq,expected=key,cents=float(1200*np.log2(freq/f)),
                levelDb=float(20*np.log10(max(1.e-9,spectrum[k]))))


def sound(card,rate,y,voices,ref):
    if not np.isfinite(y).all() or not voices:
        raise ValueError("Invalid render")
    peak=float(abs(y).max())
    tail=float(abs(y[-rate//4:]).max())
    edges=np.flatnonzero(abs(y)>10**(-65/20))
    if peak<.001 or not len(edges):
        raise ValueError("Silent render")
    points=[]
    if card=="P05":
        for n in ref["notes"]:
            for t in np.arange(n["on"]/RATE+.6,n["off"]/RATE-.35,1.):
                i=round(t*rate)
                live=[v for v in voices if v["on"]<=i<until(v)]
                if len(live)!=1:
                    points.append(dict(id=n["id"],sample=i,ok=False,voices=len(live)))
                    continue
                v=live[0]
                p=stable_peak(y,rate,i,at(v,i))
                good=bool(abs(p["cents"])<15 and p["levelDb"]>-65 and v["key"]==n["key"])
                points.append(dict(id=n["id"],sample=i,ok=good,ch=v["ch"],**p))
    if card=="P02":
        for group in sorted(set(n["group"] for n in ref["notes"])):
            ns=[n for n in ref["notes"] if n["group"]==group]
            i=round((max(n["on"] for n in ns)/RATE+.4)*rate)
            for n in ns:
                live=[v for v in voices if v["on"]<=i<until(v) and v["key"]==n["key"]]
                if len(live)!=1 or i*RATE>=n["off"]*rate:
                    points.append(dict(id=n["id"],sample=i,ok=False,voices=len(live)))
                    continue
                v=live[0]
                p=stable_peak(y,rate,i,at(v,i))
                good=bool(abs(p["cents"])<20 and p["levelDb"]>-65)
                points.append(dict(id=n["id"],sample=i,ok=good,ch=v["ch"],**p))
    return dict(attackAfterSenderMs=float(1000*(edges[0]-voices[0]["on"])/rate),
                lastAboveMs=float(1000*(edges[-1]-max(v["off"] for v in voices))/rate),
                peak=peak,tail=tail,passed=sum(p["ok"] for p in points),checks=len(points),
                error=quantiles([abs(p["cents"]) for p in points if "cents" in p]),points=points)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--short",action="store_true")
    args=ap.parse_args()
    if not args.name.isalnum():
        ap.error("Use a fresh alphanumeric name")
    dest=WORK/args.name
    dest.mkdir()
    files=[MODULE,REPLAY,HOST,SURGE,Path(__file__)]
    hashes=lambda: {f.name:sha(f) for f in files}
    manifest=dict(files=hashes(),rows=[],alignment={})
    verdict=True
    for rate in ([48000] if args.short else [48000,44100]):
        probe=np.zeros(RATE,dtype=np.float32)
        pos=17034
        probe[pos]=1
        peak=int(np.argmax(abs(convert(probe,rate))))
        if abs(peak-pos*rate/RATE)>.5:
            raise ValueError("Conversion shift")
        manifest["alignment"][rate]=dict(source=pos,target=peak,errorSamples=peak-pos*rate/RATE)
        for card in (["P05"] if args.short else ["P05","P02","P01","P03","P04"]):
            x=convert(load_card(card),rate)
            if abs(x).max()>1:
                raise ValueError("Clipped derived input")
            ref=read(WORK/"ref/development"/(card+".json"))
            expected=[[u+1,k,c,key,amount,0 if k==2 else ident] for u,k,c,key,amount,ident
                      in run(REPLAY,np.pad(x,(0,2*rate)),13,rate=rate)["events"] if u+1<len(x)+2*rate]
            data=x.tobytes()
            payload=struct.pack("<i",len(x))+data
            widths=[64] if args.short or card not in ("P05","P02") else [32,64,128,256]
            for width in widths:
                key=f"{rate}-{width}-{card}"
                raw,events=dest/(key+".f32"),dest/(key+".csv")
                cmd=[str(HOST),str(MODULE.resolve()),str(SURGE),str(rate),str(width),"5",str(raw),str(events)]
                p=subprocess.run(cmd,input=payload,capture_output=True,timeout=180)
                log=p.stdout.decode(errors="replace")+"\n"+p.stderr.decode(errors="replace")
                (dest/(key+".txt")).write_text(log,encoding="utf8")
                if p.returncode:
                    raise RuntimeError(str(p.returncode)+" "+log[-1000:])
                y=np.fromfile(raw,"<f4")
                if len(y)!=len(x)+2*rate:
                    raise ValueError("Wrong render length")
                voices,assigned=route(events,expected,width)
                metrics=sound(card,rate,y,voices,ref)
                row=dict(card=card,rate=rate,width=width,source=sha(ROOT/"mono"/(card+".wav")),
                         input=digest(data),frames=len(x),output=sha(raw),wire=sha(events),
                         notes=len(voices),mapped=assigned,**metrics)
                manifest["rows"].append(row)
                verdict&=row["tail"]<.0001
                print(key,"attacks",len(voices),"stable checks",metrics["passed"],metrics["checks"],
                      "peak/tail",round(metrics["peak"],5),round(metrics["tail"],7),flush=True)
                write(dest/"report.json",manifest)
    if hashes()!=manifest["files"] or not verdict:
        raise ValueError("Changed rig or persistent audio at end")


if __name__=="__main__":
    main()
