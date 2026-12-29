"""Prepare a private blind listening session on *existing development takes*.

The external synth receives only the already captured, scheduled first pass.
No tracker replay, target notes, generated music or holdback data. Each short
excerpt is a crop of a whole performance. The mapped event audit, blind key,
gains and renders stay outside Git. Never distribute this directory.
"""
import argparse
import json
import random
import re
import struct
import subprocess
import wave
from pathlib import Path

import numpy as np

from phase6_capture import WORK, RATE, artifacts, digest, read, sha, write
from phase6_score import captured, decode, until
from phase6_surge import SURGE
from session_b import load_card

HOST = WORK/"listen-dual.exe"
ARMS = {"v01": "Controls/2v01", "mg3": "Controls/1mg3", "p6": "Built/1p6"}
# Boundaries in seconds on the original development source. Keep the lead-in.
EXCERPTS = [
    ("P05", 3.60, 22.30, "Long hold", "Listen for a second attack, drifting pitch or silence before the mute."),
    ("P02", 21.25, 29.35, "Rolled chord", "Check the low note and the order of the four voices."),
    ("P02", 36.15, 49.20, "Common attacks", "Listen for missing chord tones, new partials and the stops."),
    ("P01", 37.65, 45.15, "Fast ascent", "Check the first attack and whether each new pitch speaks separately."),
    ("P03", 9.34, 25.46, "String skipping", "Track the repeating higher pitch across changes in the lower part."),
    ("P04", 5.72, 17.08, "Riff and rest", "Check the timing of short notes, unwanted doubles and the quiet gap.")
]
SEED = 402624
PAD_SEED = SEED+355  # Different repeated arm and positions on every excerpt.
WIDTH = 64
LETTERS = "ABCD"
SURGE_HASH = "49794ad99d899a869b97416024283d74baf2c517bac15db0fde511bc99624e20"


def order(seed=SEED):
    """Every tracker occupies each position twice, duplicated twice overall."""
    rng = random.Random(seed)
    # Five different pairs of duplicate positions over the six passages.
    sequence = [(0,0,1,2),(0,0,2,1),(1,2,0,1),(2,1,1,0),(1,2,0,2),(2,1,2,0)]
    cols = list(range(4))
    arms = list(ARMS)
    for a in (sequence,cols,arms):
        rng.shuffle(a)
    return [[arms[a[j]] for j in cols] for a in sequence]


def trials(dual):
    """Use each passage once before repeating any with the other envelope."""
    short, pad=order(), order(PAD_SEED)
    plan=[(i,"short",a) for i,a in enumerate(short)]
    if dual:
        alt=[(i,"pad",a) for i,a in enumerate(pad)]
        for i in range(1,len(plan),2):
            plan[i],alt[i]=alt[i],plan[i]
        plan.extend(alt)
    return plan


def setup():
    # Same serial RPN path as receiver.cpp with a common eight-member zone.
    items=[]
    for ch,number,value in [(1,6,8)]+[(i,0,2 if i==1 else 48) for i in range(1,10)]:
        commands=[(101,0),(100,number),(6,value)]
        if number==0:
            commands.append((38,0))
        commands.extend([(101,127),(100,127)])
        for ctl,v in commands:
            items.append((ch,ctl,v))
    if len(items)!=59:
        raise ValueError("Wrong zone setup")
    return [((i-len(items))*WIDTH,3,ch,ctl,v,-1) for i,(ch,ctl,v) in enumerate(items)]


def schedule(card, arm, audio):
    folder=WORK/ARMS[arm]
    run=read(folder/"run.json")
    ref=read(WORK/"ref/development"/(card+".json"))
    if (ref["split"]!="development" or any(run[k]!=v for k,v in artifacts(arm).items())
            or run["cards"][card]["input"]!=digest(audio.astype("<f4").tobytes())):
        raise ValueError("Changed development performance")
    events=list(captured(folder,card,ref))
    voices,issues,ranges=decode(events)
    if arm=="mg3" and (ranges.get("(1, 0, 6)")!=8 or ranges.get("(2, 0, 0)")!=48):
        raise ValueError("Expected the measured eight-member receiver range")
    rows=setup()
    initial=min(z[1] for z in events if z[2]==0)
    omitted=0
    for _,at,kind,ch,key,arg,ident,fine in events:
        if kind==3 and key!=128:
            if at>=initial or key not in (120,121,100,101,6):
                raise ValueError("Unexpected controller after initialization")
            omitted+=1
            continue
        if fine or at%WIDTH or not 2<=ch<=9:
            raise ValueError("Unexpected sounding pitch representation or clock")
        rows.append((at,kind,ch,key,arg,ident))
    # A plugin can deliver after EOF. Retain the actual event time. The score
    # still censors releases at source EOF. No additional On, Off or bend.
    frames=max(len(audio),rows[-1][0]+WIDTH)
    raw=struct.pack("<3i",frames,59*WIDTH,len(rows))+np.asarray(rows,dtype="<i4").tobytes()
    counts=[sum(r[1]==k for r in rows) for k in range(4)]
    return raw,dict(events=run["cards"][card]["events"],source=ref["source"],frames=frames,
                    deliveries=digest(raw),counts=counts,initializationReplaced=omitted,
                    issues=issues,open=sum(until(v)>=1<<60 for v in voices))


def render(folder, card, arm, audio, patch="short"):
    raw,info=schedule(card,arm,audio)
    path=folder/f"{patch}-{arm}-{card}.f32"
    cmd=[str(HOST),str(SURGE),str(path)]
    if patch=="pad":
        cmd.append("--pad")
    elif patch!="short":
        raise ValueError("Unknown envelope")
    result=subprocess.run(cmd,input=raw,capture_output=True,timeout=180)
    if result.returncode:
        raise RuntimeError(f"{arm}/{card} render failed "+result.stderr.decode(errors="replace")[-500:])
    m=list(map(int,result.stdout.decode("ascii").strip().splitlines()[-1].split()))
    if len(m)!=6 or m[:3]!=info["counts"][:3] or m[3]!=59 or sum(m[3:])!=info["counts"][3]:
        raise ValueError("Synth host lost events")
    y=np.fromfile(path,"<f4")
    if len(y)!=info["frames"] or not np.isfinite(y).all() or np.max(abs(y))<.001:
        raise ValueError("Incomplete or silent synth track")
    info.update(pressureMapped=m[-2],pressureUnsupported=m[-1],audio=sha(path),
                controls=[line for line in result.stderr.decode(errors="replace").splitlines()
                          if line.startswith("envelope ")],
                peak=float(abs(y).max()))
    if patch=="pad" and len(info["controls"])!=2:
        raise ValueError("Missing envelope controls")
    print(patch,card,arm,m,info["open"],"open at EOF",flush=True)
    return y,info


def levels(clips):
    """One constant per arm across all passages. Retain dynamics and rests."""
    def level(x):
        n=RATE//25
        z=x[:len(x)//n*n].astype(float).reshape(-1,n)
        rms=np.mean(z*z,axis=1)**.5
        return float(np.percentile(rms[rms>=10**(-50/20)],75))
    table={}
    for key in clips[0]:
        x=np.concatenate([c[key] for c in clips])
        table[key]=dict(rawLevel=level(x),peak=float(np.max(abs(x))))
    aim=min([10**(-23/20)]+[v["rawLevel"]*.24/v["peak"] for v in table.values()])
    for v in table.values():
        v["gain"]=aim/v["rawLevel"]
        v["outputLevel"]=aim
    return table


def save_wav(path, x, gain):
    a=x.astype(float)*gain
    if abs(a).max()>.24001 or len(a)<RATE:
        raise ValueError("Bad listening level or duration")
    # Identical brief boundary fades on all crops, including the DI reference.
    fade=.5-.5*np.cos(np.linspace(0,np.pi,144))
    a[:144]*=fade
    a[-144:]*=fade[::-1]
    pcm=np.rint(a*32767).astype("<i2")
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,RATE,len(a),"NONE","not compressed"))
        f.writeframes(pcm.tobytes())
    with wave.open(str(path),"rb") as f:
        if f.getnframes()!=len(x) or f.readframes(len(x))!=pcm.tobytes():
            raise ValueError("Listening file not reproducible")
    return sha(path)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="p6-listening")
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--two-patches", action="store_true",help="Interleave the six trials with a sustained envelope")
    args=ap.parse_args()
    if not re.fullmatch(r"p6-[A-Za-z0-9-]+",args.name):
        ap.error("Choose an unused p6- folder")
    if sha(SURGE)!=SURGE_HASH or any("end" not in read(WORK/d/"run.json") for d in ARMS.values()):
        raise ValueError("Expected the verified receiver and completed development passes")
    inputs={c:load_card(c) for c in dict.fromkeys(e[0] for e in EXCERPTS)}
    if args.audit_only:
        for c,x in inputs.items():
            for arm in ARMS:
                print(c,arm,schedule(c,arm,x)[1]["counts"])
        return
    root=WORK.parent/args.name
    private=root/"audit"
    root.mkdir()
    private.mkdir()
    template=Path(__file__).with_name("phase6-listen.html")
    fixed={p.name:sha(p) for p in (Path(__file__),Path("native/phase6-listen.cpp"),template,HOST,SURGE)}
    ledger=dict(files=fixed,seed=SEED,wire={},levels={},trials=[])
    if args.two_patches:
        ledger["padSeed"]=PAD_SEED
    material={}
    for c,x in inputs.items():
        material[c]={"di":x}
        for arm in ARMS:
            short,trace=render(private,c,arm,x)
            material[c]["short-"+arm]=short
            ledger["wire"][c+"-short-"+arm]=trace
            if args.two_patches:
                pad,other=render(private,c,arm,x,"pad")
                if (other["deliveries"]!=trace["deliveries"] or other["audio"]==trace["audio"]
                        or other["pressureMapped"]!=trace["pressureMapped"]):
                    raise ValueError("Need identical deliveries with a different receiver envelope")
                material[c]["pad-"+arm]=pad
                ledger["wire"][c+"-pad-"+arm]=other
            write(private/"audit.json",ledger)
    clips=[]
    for c,a,b,*_ in EXCERPTS:
        left,right=round(a*RATE),round(b*RATE)
        if not 0<=left<right<=len(inputs[c]):
            raise ValueError("Crop outside the source")
        clips.append({k:v[left:right] for k,v in material[c].items()})
    gains=ledger["levels"]=levels(clips)
    for i,(index,patch,choice) in enumerate(trials(args.two_patches),1):
        row,source=EXCERPTS[index],clips[index]
        hashes={}
        for key,kind in zip("R"+LETTERS,["di"]+[patch+"-"+a for a in choice],strict=True):
            hashes[key]=save_wav(root/f"{i}-{key}.wav",source[kind],gains[kind]["gain"])
        if len(set(hashes.values()))!=4:
            raise ValueError("Expected guitar, three tracker tracks and one identical repeat")
        c,a,b,label,question=row
        ledger["trials"].append(dict(card=c,start=a,end=b,title=label,hint=question,patch=patch,
                                    hashes=hashes,key=dict(zip(LETTERS,choice,strict=True))))
    if any(sha(p)!=fixed[p.name] for p in (Path(__file__),Path("native/phase6-listen.cpp"),template,HOST,SURGE)):
        raise ValueError("Listening build changed")
    data=json.dumps([{k:t[k] for k in ("card","start","end","title","hint","patch","key")}
                     for t in ledger["trials"]],ensure_ascii=True,allow_nan=False)
    html=template.read_text(encoding="utf8").replace("<!--LISTEN_JSON-->",data.replace("<",r"\u003c"))
    dest=root/"index.html"
    with dest.open("x",encoding="utf8",newline="\n") as f:
        f.write(html)
    ledger["index"]=sha(dest)
    write(private/"audit.json",ledger)
    print("Verified",len(ledger["trials"]),"blind comparisons",dest.resolve())


if __name__=="__main__":
    main()
