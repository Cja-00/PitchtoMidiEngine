"""Does a guard against returning partials hide a genuine new C2 pick?

Splice a second real attack onto the 48 kHz development control, then
convert the complete signal. The previous bass fades down into the new one.
No rendered backing, external oscillator or reference-only channel.
"""
import argparse
import struct

from v04_initial import replay_batch
from v06_sustain import (Path, MS, RATE, ROOTS, START, CUT, END, LENGTH, OUT, PRIOR,
    combine, compress, convert, data, grade, digest, bed, move, mixture, stamp,
    need, sha, validate, write, np)
from v06_eval import BUILD, folder


def passages(roots=ROOTS):
    for index,root in enumerate(roots):
        for order,group,profile in ((2,False,"plain"),(2,False,"quick"),(3,True,"slow"),
                                    (4,False,"bright"),(5,True,"swell")):
            x,ref=mixture(root,order,group,profile)
            first=ref["notes"][0]
            for target in (root,roots[(index+1)%len(roots)]):
                for db in (0,-12):
                    for gap in (0,36):
                        # The attack recording includes 18 ms of its own lead-in.
                        # The two DI tails overlap only during that lead-in.
                        rel=CUT-gap*MS
                        y=x.copy()
                        y[rel-8*MS:rel]*=np.linspace(1,0,8*MS)
                        y[rel:]=0
                        base=CUT-START
                        a,n=bed(data("N01"),target,False,END-base)
                        a[:182*MS]=0
                        a[182*MS:188*MS]*=np.linspace(0,1,6*MS)
                        y[base:END]+=a*np.float32(.55*10**(db/20))
                        need(max(abs(y))<1 and np.isfinite(y).all(),"Invalid pair")
                        labels=[move(first,0,rel,first["id"]),move(n,base,END,n["id"]+"-next")]
                        r=dict(ref,notes=labels)
                        validate(r)
                        yield (root,order,profile,target,db,gap),y,r


def run(a):
    dest=folder(a.name)
    exe=OUT.parent/a.build/"replay-native.exe"
    doc=dict(start=stamp(),binary=sha(exe),args=vars(a),script=sha(Path(__file__)),
             control=data("N01")[2],rows=[],traces={})
    samples=[]
    def batch():
        initial=len(doc["rows"])
        audio=b"".join(struct.pack("<4i",rate,len(x),13,64)+x.astype("<f8").tobytes()
                       for key,rate,x,r in samples)
        raw=[]
        for flag in a.flags:
            outputs=replay_batch(exe,audio,flag)
            for j,((key,rate,x,r),events) in enumerate(zip(samples,outputs,strict=True)):
                score,detail=grade(r,events,rate,len(x))
                record=dict(key=key,rate=rate,pcm=digest(x.astype("<f4").tobytes()),
                            flags=flag,score=score,second=detail["matched"][1]["ms"],
                            firstOff=detail["matched"][0].get("release"))
                doc["rows"].append(record)
                raw.append(dict(events=events,score=detail,ref=r))
        need(sha(exe)==doc["binary"],"Replay changed")
        path=dest/f"{initial}.json.gz"
        compress(path,raw)
        doc["traces"][path.name]=sha(path)
        write(dest/"run.json",doc)
        print(initial,len(doc["rows"]),flush=True)
        samples.clear()
    for key,x,r in passages():
        for rate in a.rates:
            samples.append((key,rate,convert(x,rate),r))
            if len(samples)==20:
                batch()
    if samples:
        batch()
    for f in a.flags:
        selected=[row["score"] for row in doc["rows"] if row["flags"]==f]
        print(f,combine(selected))
    doc["end"]=stamp()
    write(dest/"run.json",doc)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--build",default=BUILD.name)
    ap.add_argument("--rates",nargs="+",type=int,choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument("--flags",nargs="+",type=lambda x:None if x=="default" else int(x),
                    default=[PRIOR,None])
    args=ap.parse_args()
    need(args.build.startswith("v06-") and Path(args.build).name==args.build and
         all(f is None or 0<=f<=0xffffffff for f in args.flags),"Invalid build")
    run(args)
