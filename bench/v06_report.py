"""Audit the installed pair, preserving first passes including standby.
Run 'supplement' after v06_compare to repeat any file in either arm
with >=100 ms of measured wake lateness (plus the neighbouring P04).
No substitutions into the primary totals are made.
"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from phase6_report import paired, analyze, compare_repeats
from phase6_score import summary, captured, decode, quantiles
from v06_compare import PAIR, REF, ORDER, OUT, frozen, c, need, source, verify
from v06_awake import timed


def verify_plan():
    plan=frozen()
    need(plan==c.read(PAIR/"plan.json"), "Changed analysis inputs")
    for i,arm in enumerate(ORDER,1):
        verify(PAIR/(str(i)+arm),arm,plan)
    return plan


def supplement():
    plan=verify_plan()
    trials=[c.read(PAIR/(str(i)+arm)/"run.json") for i,arm in enumerate(ORDER,1)]
    which=[k for k in c.DEV if k in ("P03","P04") or
           max(x["cards"][k]["costs"]["lateUs"][-1] for x in trials)>=100_000]
    dest=OUT/"repeat"
    dest.mkdir()
    c.write(dest/"selection.json",dict(plan=plan,utc=c.stamp(),cards=which,script=c.sha(Path(__file__))))
    logs=[]
    for i,arm in enumerate(ORDER,1):
        path=dest/(str(i)+arm)
        need(frozen()==plan,"Unexpected build or host")
        logs.append(path)
        for j,card in enumerate(which):
            # Refresh the power request at file boundaries. Completed files are
            # merged only in the manifest, with the original timing rows intact.
            with timed():
                if j==0:
                    c.capture(path,arm,[card],lambda k:source(k)[1],plan["controls"][arm])
                else:
                    piece=path/card
                    c.capture(piece,arm,[card],lambda k:source(k)[1],plan["controls"][arm])
                    manifest=c.read(path/"run.json")
                    extra=c.read(piece/"run.json")
                    for suffix in ("clock","txt","csv"):
                        file=card+"."+suffix
                        with (path/file).open("xb") as f:
                            f.write((piece/file).read_bytes())
                    manifest["cards"].update(extra["cards"])
                    manifest["end"]=extra["end"]
                    c.write(path/"run.json",manifest)
            need(c.read(path/"run.json")["cards"][card]["input"]==trials[i-1]["cards"][card]["input"],
                 "Different audio")
        c.write(path/"repeat.json", compare_repeats(PAIR/path.name,path,which))
    analyze(logs,REF,which,dest/"scores")


def totals(takes):
    notes=[n for s in takes.values() for n in s["matched"]]
    extras=[e for s in takes.values() for e in s["extras"]]
    piece=summary(notes,extras)
    piece["velocity127"]=sum(m["hit"] and m["velocity"]==127 for m in notes)
    piece["initialCents"]=quantiles([abs(m["initialError"]) for m in notes if m["hit"]])
    piece["pitches"]=dict(Counter(round(e["pitch"]) for e in extras))
    low=[m for m in notes if m["key"]==36]
    if low:
        piece["C2"]=summary(low)
        piece["C2"]["within40"]=sum(m["hit"] and m["beforeOff"] and m["ms"]<=40 for m in low)
    return piece


def inspect(dest):
    scores=dest/"scores"
    report=c.read(scores/"report.json")
    output=dict(source=c.sha(scores/"report.json"),script=c.sha(Path(__file__)),runs={},paired={})
    for mode in ("scheduled","block"):
        arms={}
        for name,entry in report["runs"].items():
            label=entry["plugin"]
            study={card:c.read(scores/(name+"-"+mode)/(card+".json")) for card in report["cards"]}
            arms.setdefault(label,study)
            all_rows=totals(study)
            for key in ("by","clean","tp","fn","fp","attacks","correct","early","late","hanging"):
                need(all_rows[key]==entry[mode][key], "Inconsistent count "+key)
            fast={k:v for k,v in study.items() if k in ("P01","P03","P04")}
            detail=dict(all=all_rows,fast=totals(fast),cards={},audit={})
            for k,v in study.items():
                events=list(captured(dest/name,k,c.read(REF/(k+".json")),mode))
                notes,issues,setup=decode(events)
                info=entry["audit"][k]
                need(info["setupChecked"] and not info["resets"] and not info["noStarts"], str(info))
                cost=c.read(dest/name/"run.json")["cards"][k]["costs"]
                detail["audit"][k]=dict(log=info,issues=dict(issues),setup=setup,
                       delayedStarts=sum(kind==0 and d>(u//64+2)*64 for u,d,kind,*_ in events),
                       over=cost["over"],slips=cost["slip"],maximumLateUs=cost["lateUs"][-1])
                need(len(notes)==v["starts"],"Changed event stream")
                detail["cards"][k]=totals({k:v})
            output["runs"].setdefault(name,{})[mode]=detail
            print(dest.name,mode,name,"30/80/clean30/extra",all_rows["by"][4],all_rows["by"][-1],
                  all_rows["clean"][4],all_rows["fp"],"fast",detail["fast"]["by"][4:],detail["fast"]["fp"])
        output["paired"][mode]=paired(arms["clarity"],arms["mg3"])
    with (dest/"audit.json").open("x",encoding="utf8") as f:
        import json
        json.dump(output,f,indent=2,allow_nan=False)


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("action",choices=("supplement","comparison","repeat"))
    args=ap.parse_args()
    if args.action=="supplement":
        supplement()
    else:
        verify_plan()
        inspect(OUT/args.action)
