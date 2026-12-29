"""Acoustic navigation and tentative marks, independent of all MIDI output."""
import json
import numpy as np
from session_b import RATE, ROOT, TUNING, db, sha, wav
from session_b_run import SOLOS


def energy(x, n):
    return db(np.sqrt(np.mean(x[:len(x)//n*n].reshape(-1,n)**2,axis=1)))


def regions(x):
    frames=np.flatnonzero(energy(x,480)>-45)
    groups=np.split(frames,np.flatnonzero(np.diff(frames)>55)+1)
    return [(int(g[0])*480,(int(g[-1])+1)*480) for g in groups if len(g)>=5]


def frequency(x,key):
    size=262144
    power=abs(np.fft.rfft(x*np.hanning(len(x)),size))
    target=440*2**((key-69)/12)
    lo,hi=[int(target*2**(n/1200)*size/RATE) for n in (-80,80)]
    peak=int(power[lo:hi].argmax())+lo
    if peak in (lo,hi-1):
        raise ValueError("Tone outside search band")
    f=peak*RATE/size
    return dict(key=key,hz=round(f,3),cents=round(float(1200*np.log2(f/target)),1))


def marker(x,t,key):
    # A waveform crossing in a manually localized 200 ms search area.
    start=round((t-.1)*RATE)
    rms=energy(x[start:start+RATE//5],48)
    def crossing(floor):
        candidates=np.flatnonzero(rms>floor)
        if not len(candidates):
            raise ValueError("No clear onset")
        return start+int(candidates[0])*48
    at=crossing(-40)
    tone=frequency(x[at+4800:at+52800],key)
    return dict(sample=at,lower=crossing(-43),upper=crossing(-37),**tone)


def main():
    out={}
    for row in json.loads((ROOT/"audit.json").read_text())["files"]:
        card=row["card"]
        path=ROOT/"mono"/(card+".wav")
        if sha(path)!=row["sha256"]:
            raise ValueError("Source changed")
        x=wav(path)
        spans=regions(x)
        record=dict(sha256=row["sha256"],regions=spans)
        if card in TUNING:
            if len(spans)!=6:
                raise ValueError("Check strings")
            record["open"]=[frequency(x[a+4800:a+52800],key)
                            for (a,b),key in zip(spans,[36,43,50,57,64,67])]
            print(card,record["open"])
        if card in SOLOS:
            record["attacks"]=[marker(x,t,k) for t,k in zip(*SOLOS[card],strict=True)]
            if card=="P05":
                wait=RATE//4
                data=[]
                for (a,b),m in zip(spans,record["attacks"],strict=True):
                    if abs(m["sample"]-a)>RATE//10:
                        raise ValueError("Review P05")
                    rms=energy(x[a+wait:b-wait],384)
                    data.append(dict(key=m["key"],start=a+wait,end=b-wait,
                        minDb=float(min(rms)),medianDb=float(np.median(rms)),
                        belowNominal=int(np.sum(rms<db(.002))),frames=len(rms)))
                record["cores"]=data
                print("P05",data)
        print(card,len(spans)," ".join(f"{a/RATE:.2f}-{b/RATE:.2f}" for a,b in spans))
        out[card]=record
    (ROOT/"map.json").write_text(json.dumps(out,indent=2))


if __name__=="__main__":
    main()
