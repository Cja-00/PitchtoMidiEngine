"""Sensitivity to a common input attenuation at the two installed defaults.

One paced pass per file and device. No peak normalization, plugin-parameter
changes, edits to the references or output gain changes. Keep nominal results
separate. These exploratory points do not count as new data.
"""
import argparse
import numpy as np
from pathlib import Path
from phase6_report import audit, take_stats, paired
from phase6_score import captured, decode, score
from v06_compare import c, OUT, REF, PAIR, need, frozen, source
from v06_awake import timed
from v06_report import totals


def summarize(folder,arm,inputs,dest):
    info=c.read(folder/"run.json")
    need("end" in info and tuple(info["cards"])==c.DEV, "Incomplete pass")
    results={}
    data={}
    for k in c.DEV:
        ref=c.read(REF/(k+".json"))
        need(info["cards"][k]["input"]==inputs[k], "Modified attenuation")
        decoded=decode(captured(folder,k,ref))
        check=audit(folder,k,ref,decoded,arm)
        need(check["setupChecked"] and not check["resets"], "Failure to restore the device")
        row=score(ref,decoded)
        take_stats(row,ref)
        need(row["starts"]==info["cards"][k]["starts"], "Lost event")
        data[k]=row
        results[k]=dict(score=totals({k:row}),check=check,issues=row["issues"])
        c.write(dest/(arm+"-"+k+".json"),row)
    active=sum(x["activeFrames"] for x in data.values())/c.RATE/60
    all_notes=totals(data)
    report=dict(all=all_notes,activePerMin=all_notes["activeFP"]/active,cards=results,
                fast=totals({k:v for k,v in data.items() if k in ("P01","P03","P04")}))
    print(arm,all_notes["by"],all_notes["clean"],all_notes["fp"],
          report["activePerMin"],all_notes["velocity127"],flush=True)
    return data,report


def run(db):
    controls=frozen()
    need(controls==c.read(PAIR/"plan.json"), "Different original benchmark")
    root=OUT/("level"+str(-db))
    root.mkdir()
    order=["mg3","clarity"] if db==-12 else ["clarity","mg3"]
    gain=np.float32(10**(db/20))
    def scaled(card):
        x=source(card)[1].astype("<f4",copy=False)
        return (x*gain).astype("<f4",copy=False)
    inputs={k:c.digest(scaled(k).tobytes()) for k in c.DEV}
    profile=dict(plan=controls,order=order,dB=db,scale=float(gain),inputs=inputs,
                 start=c.stamp(),script=c.sha(Path(__file__)))
    c.write(root/"plan.json",profile)
    outputs={}
    results={}
    for arm in order:
        with timed():
            need(frozen()==controls,"Changed benchmark")
            c.capture(root/arm,arm,c.DEV,scaled,controls["controls"][arm])
        outputs[arm],results[arm]=summarize(root/arm,arm,inputs,root)
    need(frozen()==controls and c.sha(Path(__file__))==profile["script"],"Changed setup")
    c.write(root/"summary.json",dict(done=c.stamp(),report=results,
                                    paired=paired(outputs["clarity"],outputs["mg3"])))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("attenuation",choices=(-12,-24),type=int)
    run(ap.parse_args().attenuation)
