"""Paired, post-selection low-string checks. No fresh human performance.

The only inputs are N01, N02 and P05 from the development collection.
No selection or adjustment on the results. Store private traces locally.
"""
from pathlib import Path
import struct

from v04_initial import replay_batch
from v05_held import shifted
from v06_eval import BUILD, PREVIOUS, folder
from v06_sustain import (BUILD as PRIOR, DYNAMICS, MS, RATE, START, combine, compress,
                         convert, data, digest, grade, mixture, need, np, read, sha, stamp,
                         validate, write)

ROOTS=(1,4,7,8,9,11,13,14)
ALTERNATIVES={"short":(31,.15),"intermediate":(137,.035),"long":(377,.08)}
ENGINES={"Clarity":PRIOR/"replay-native.exe","Focus":BUILD/"replay-native.exe"}


def changes(group):
    for i,j in enumerate(ROOTS):
        for d,mode in enumerate(ALTERNATIVES):
            skew=((31*i+47*d)%201-91)*MS+13*i+1
            for h in range(2,7 if group=="solo" else 4):
                for family in (False,True):
                    if group=="solo":
                        yield j,h,family,mode,None,0,"solo",skew
                    elif group=="pairs":
                        upper=("N02",8+2*((i+d+int(family))%2)+h-2)
                        for level in (-6,-15):
                            for timing in ("bass-first","upper-first"):
                                yield j,h,family,mode,upper,level,timing,skew
                    else:
                        raise ValueError(group)


def slower():
    """Half-speed replay shifts C3 down one octave. The attack slows too."""
    ref,x,_=data("P05")
    n=ref["notes"][0]
    need(n["key"]==48 and n["style"]=="sustainer","Wrong source note")
    start=n["on"]-START//2
    stop=2*(n["offLo"]-start-24*MS)
    t=start+.5*np.arange(stop)
    audio=np.zeros(stop+500*MS,dtype="<f4")
    audio[:stop]=shifted(x,t)
    audio[:8*MS]*=np.linspace(0,1,8*MS)
    audio[stop-8*MS:stop]*=np.linspace(1,0,8*MS)
    note=dict(id=n["id"],key=36,initial=n["initial"]-12,
              **{k:2*(n[k]-start) for k in ("lo","on","hi")},
              off=stop,offLo=stop-8*MS,offHi=stop,endType="gate",confidence="imposed",
              style="half-speed",excerpt=[start,start+stop//2],
              curve=[[2*(i-start),p-12 if p is not None else None]
                     for i,p in n["curve"] if n["on"]<=i<start+stop//2])
    derived=dict(card="P05",rate=RATE,frames=len(audio),notes=[note],split="development-derivative")
    validate(derived)
    return audio,derived


def packets(group):
    if group=="slower":
        audio,r=slower()
        for level in (0,-9,-18):
            for rate in (48000,44100):
                yield (group,level),r,rate,convert(audio*np.float32(10**(level/20)),rate)
    else:
        for args in changes(group):
            x,r=mixture(*args)
            for rate in (48000,44100):
                yield args,r,rate,convert(x,rate)


def main():
    from v06_freeze import verify
    verify()
    DYNAMICS.update(ALTERNATIVES)
    out=folder("Challenge")
    identity={arm:sha(exe) for arm,exe in ENGINES.items()}
    need(identity["Clarity"]==read(PREVIOUS/"PlayerTakes/run.json")["binary"],"Wrong control")
    run=dict(start=stamp(),engines=identity,script=sha(Path(__file__)),
             parents={k:data(k)[2] for k in ("N01","N02","P05")},groups={})
    for group in ("solo","pairs","slower"):
        rows=[]
        run["groups"][group]=dict(rows=rows,traces={})
        def flush(bundle):
            index=len(rows)
            binary=b"".join(struct.pack("<4i",rate,len(x),13,64)+x.astype("<f8").tobytes()
                            for _,r,rate,x in bundle)
            traces=[]
            for key,r,rate,x in bundle:
                need(np.isfinite(x).all() and abs(x).max()<1,"Overload")
                rows.append(dict(rate=rate,key=key,pcm=digest(x.astype("<f4").tobytes())))
                traces.append(dict(reference=r))
            for arm,exe in ENGINES.items():
                outputs=replay_batch(exe,binary,None)
                for i,((_,r,rate,x),events) in enumerate(zip(bundle,outputs,strict=True)):
                    summary,details=grade(r,events,rate,len(x))
                    rows[index+i][arm]=summary
                    traces[i][arm]=dict(events=events,result=details)
                need(sha(exe)==identity[arm],"Changed replay")
            path=out/f"{group}-{index}.json.gz"
            compress(path,traces)
            run["groups"][group]["traces"][path.name]=sha(path)
            print(stamp(),group,len(rows),flush=True)
        block=[]
        for case in packets(group):
            block.append(case)
            if len(block)==(1 if group=="slower" else 16):
                flush(block)
                block.clear()
        if block:
            flush(block)
        need(len(rows)=={"solo":480,"pairs":768,"slower":6}[group],"Wrong count")
        summary={arm:combine([entry[arm] for entry in rows]) for arm in ENGINES}
        run["groups"][group]["summary"]=summary
        print(group,summary,flush=True)
        write(out/"run.json",run)
    verify()
    run["end"]=stamp()
    write(out/"run.json",run)


if __name__=="__main__":
    main()
