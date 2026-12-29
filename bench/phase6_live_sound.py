"""Local analysis of a post-mixer Live test render. Never uses a microphone."""
import argparse
from pathlib import Path
import struct
import numpy as np
from phase6_capture import WORK, read, write, sha
from phase6_surge import stable_peak

PROJECT=Path.home()/"Music"/"PitchtoMidiEngine P6 Project"
OLD=Path.home()/"Music"/"PitchtoMidiEngine v0.1 Project"
START={"P05":2,"P02":70,"P01":126,"P03":178,"P04":232}
PROBE=((100,60),(300,60,64),(700,60,66),(1100,59,66),(1300,59,69),(1700,60,69),(1900,69))
FLOOR=10**(-65/20)


def wav(path):
    """PCM16/24/32 and IEEE float. Parse chunk lengths, including any Live metadata."""
    with path.open("rb") as f:
        header=f.read(12)
        if header[:4]!=b"RIFF" or header[8:]!=b"WAVE":
            raise ValueError("Expected RIFF WAVE")
        parts={}
        while b:=f.read(8):
            chunk,length=struct.unpack("<4sI",b)
            parts[chunk]=(f.tell(),length)
            f.seek(length+length%2,1)
        f.seek(parts[b"fmt "][0])
        kind,channels,rate,_,step,bits=struct.unpack("<HHIIHH",f.read(16))
        if kind==65534:
            f.read(8)
            kind=struct.unpack("<H",f.read(2))[0]
        off,length=parts[b"data"]
        if not (rate in (44100,48000) and channels in (1,2) and bits in (16,24,32)
                and step==channels*bits//8 and length%step==0 and length<=step*rate*1800):
            raise ValueError("Unsupported or incomplete render")
        f.seek(off)
        raw=f.read(length)
        if len(raw)!=length:
            raise ValueError("Short read")
    if (kind,bits)==(3,32):
        a=np.frombuffer(raw,"<f4")
    elif kind==1 and bits==24:
        z=np.frombuffer(raw,"u1").reshape(-1,3)
        a=((z[:,2].view("i1").astype("i4")<<16)|(z[:,1].astype("i4")<<8)|z[:,0]).astype("<f4")/8388608
    elif kind==1 and bits in (16,32):
        a=np.frombuffer(raw,f"<i{bits//8}").astype("<f4")/2**(bits-1)
    else:
        raise ValueError("Unsupported PCM")
    if not len(a) or not np.isfinite(a).all():
        raise ValueError("No finite audio")
    stats=dict(rate=rate,channels=channels,bits=bits,kind=kind,frames=len(a)//channels,
               peak=float(abs(a).max()),rail=int((abs(a)>=1).sum()))
    return a.reshape(-1,channels).mean(axis=1),stats


def region(x,rate):
    ids=np.flatnonzero(abs(x)>FLOOR)
    if not len(ids):
        return dict(first=None,last=None,peak=float(abs(x).max()))
    return dict(first=int(ids[0]),last=int(ids[-1]),peak=float(abs(x).max()),
                tail=float(abs(x[-rate//4:]).max()),spanMs=float(1000*(ids[-1]-ids[0])/rate))


def probe(x,rate):
    measures=region(x,rate)
    i=measures["first"]
    if i is None or i+int(2.2*rate)>len(x):
        raise ValueError("No complete probe on this track")
    points=[]
    for t,*keys in PROBE:
        for k in keys:
            p=stable_peak(x,rate,i+round(t*rate/1000),k)
            points.append(dict(relativeMs=t,passed=p["levelDb"]>-65 and abs(p["cents"])<=5,**p))
    return dict(**measures,points=points,passed=sum(v["passed"] for v in points),
                worstCents=max(abs(p["cents"]) for p in points))


def envelope(x,rate):
    """Nonoverlapping 5 ms energies for a separate timing diagnostic."""
    bins=np.arange(int(len(x)*200/rate)+1)*rate//200
    c=np.r_[0.,np.cumsum(np.square(x),dtype=np.float64)]
    return np.maximum(-70,10*np.log10(np.maximum(1e-12,np.diff(c[bins])/np.diff(bins))))


def recorded(x,rate,origin):
    base=WORK/"SurgeDI"
    direct=read(base/"report.json")
    fragments={}
    for r in direct["rows"]:
        if r["rate"]!=rate or r["width"]!=64:
            continue
        c=r["card"]
        start=round(rate*(START[c]-origin))
        path=base/f"{rate}-64-{c}.f32"
        if sha(path)!=r["output"]:
            raise ValueError("Changed direct render")
        ref=np.fromfile(path,"<f4")
        if start<0 or start+len(ref)>len(x):
            continue
        v=x[start:start+len(ref)]
        a,b=region(ref,rate),region(v,rate)
        if b["first"] is None:
            fragments[c]=dict(measured=b)
            continue
        ea,eb=envelope(ref,rate),envelope(v,rate)
        def corr(lag):
            return float(np.corrcoef(ea[100:-100],eb[100+lag:len(eb)-100+lag])[0,1])
        matches=max(((corr(lag),lag) for lag in range(-20,21)))
        points=[]
        for z in r["points"]:
            if "expected" not in z:
                continue
            p=stable_peak(v,rate,z["sample"],z["expected"])
            ok=p["levelDb"]>-65 and abs(p["cents"])<=(15 if c=="P05" else 20)
            points.append(dict(sample=z["sample"],id=z["id"],passed=ok,**p))
        fragments[c]=dict(start=start,expected=a,measured=b,input=r["input"],
                          firstDifferenceMs=(b["first"]-a["first"])*1000/rate,
                          lastDifferenceMs=(b["last"]-a["last"])*1000/rate,
                          envelopeCorrelation=corr(0),bestCorrelation=matches[0],lagMs=matches[1]*5,
                          points=points,passed=sum(p["passed"] for p in points),
                          checks=r["checks"])
    return fragments


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("mode",choices=("probe","recorded","legacy"))
    ap.add_argument("file",type=Path)
    ap.add_argument("name")
    ap.add_argument("--origin",type=float,default=0.,help="Actual clip start in Set seconds")
    args=ap.parse_args()
    file=args.file.resolve()
    parent=OLD if args.mode=="legacy" else PROJECT
    if not args.name.isalnum() or file.suffix.lower()!=".wav" or not file.is_relative_to(parent/"Samples/Recorded"):
        ap.error("Specify the private synth track in the local test project")
    x,meta=wav(file)
    print("Track",meta)
    if args.mode=="recorded":
        result=recorded(x,meta["rate"],args.origin)
        for c,k in result.items():
            print(c,{n:round(v,4) for n,v in k.items() if isinstance(v,(int,float))})
        if not result:
            raise ValueError("No complete test regions")
    else:
        result=probe(x,meta["rate"])
        print({k:v for k,v in result.items() if k!="points"})
        print([round(p["estimate"],2) for p in result["points"]])
    dest=WORK/args.name
    dest.mkdir()
    write(dest/"render.json",dict(mode=args.mode,track=file.name,hash=sha(file),metadata=meta,
          origin=args.origin,result=result,test=sha(Path(__file__))))


if __name__=="__main__":
    main()
