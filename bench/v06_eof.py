"""What do the two instruments do if the host continues past a cut?

This probe never changes any score. Keep the exact preceding performance,
then send two seconds of zeros in the same clock. Compare full callbacks in
the common prefix and inspect actual Note Offs, without inserting any reset.
"""
from pathlib import Path
import numpy as np
from v06_report import verify_plan
from v06_awake import timed
from v06_compare import c, OUT, PAIR, REF, source, need
from phase6_report import audit
from phase6_score import captured, decode, until


def summarize(root,arm,prior,k):
    ref=c.read(REF/(k+".json"))
    n=ref["frames"]
    padded=dict(ref,frames=n+2*c.RATE)
    original=list(captured(prior,k,ref,"block"))
    events=list(captured(root,k,padded,"block"))
    def prefix(x):
        return [e for e in x if e[0]<(n//64)*64]
    data=decode(events)
    log=audit(root,k,padded,data,arm)
    need(log["setupChecked"] and not log["resets"],"Changed settings")
    held=[v for v in data[0] if v["on"]<=n and until(v)>n]
    times=[None if v["off"] is None else (v["off"]-n)*1000./c.RATE for v in held]
    return dict(completePrefix=prefix(original)==prefix(events),openBefore=len(held),
                stillOn=[v["key"] for v in data[0] if v["off"] is None],
                after=[v["key"] for v in data[0] if v["on"]>n],offMs=times,
                cleanups=data[1].get("forcedCleanup",0),audit=log)


def main():
    plan=verify_plan()
    report=c.read(PAIR/"scores/report.json")
    which=[k for k in c.DEV if any(v["audit"][k]["open"] for v in report["runs"].values())]
    need(which,"Nothing censored")
    root=OUT/"cuts"
    root.mkdir()
    run=dict(start=c.stamp(),plan=plan,selection=which,script=c.sha(Path(__file__)),results={})
    c.write(root/"plan.json",run)
    def audio(k):
        return np.pad(source(k)[1],(0,2*c.RATE))
    for i,arm in enumerate(("clarity","mg3"),1):
        dest=root/arm
        with timed():
            c.capture(dest,arm,which,audio,plan["controls"][arm])
        prev=PAIR/(str(i)+arm)
        run["results"][arm]={}
        for card in which:
            a=audio(card)
            primary=c.read(prev/"run.json")["cards"][card]
            row=c.read(dest/"run.json")["cards"][card]
            need(c.digest(a.astype("<f4").tobytes())==row["input"] and
                 c.digest(a[:-2*c.RATE].astype("<f4").tobytes())==primary["input"],"Input drift")
            result=summarize(dest,arm,prev,card)
            run["results"][arm][card]=result
            print(arm,card,{k:v for k,v in result.items() if k!="audit"},flush=True)
    need(verify_plan()==plan,"Comparison drift")
    run["end"]=c.stamp()
    c.write(root/"run.json",run)


if __name__=="__main__":
    main()
