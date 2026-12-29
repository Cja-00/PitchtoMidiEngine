"""Tabulate every tested development sensitivity under the same block-end model."""
import argparse
import gzip
from phase6_capture import DEV, WORK, sha, read, write, digest
from phase6_score import RATE, div, summary


def calibration(names):
    rows, pairs, front = [], [], {}
    for run in names:
        folder = WORK/run
        config = read(folder/"config.json")
        if set(config["cards"])!=set(DEV) or config["rate"]!=RATE or config["width"]!=64:
            raise ValueError("All development cards and the original sample clock are required")
        if len(set(config["offsets"]))!=len(config["offsets"]):
            raise ValueError("Duplicate operating point")
        for mode in config["modes"]:
            algorithm = f"{run}-{mode}"
            values = []
            for gain in config["offsets"]:
                location = folder/f"{mode}_{gain}"
                takes = []
                for c in DEV:
                    s = read(location/(c+".json"))
                    ref = WORK/"ref/development"/(c+".json")
                    if (s["reference"] != sha(ref) or s["source"] != read(ref)["source"]
                            or s["binary"] != config["binary"] or s["sensitivity"] != gain or s["mode"] != mode):
                        raise ValueError("Changed input, labels or operating point")
                    with gzip.open(location/(c+".json.gz")) as f:
                        if digest(f.read()) != s["eventHash"]:
                            raise ValueError("Unexpected event stream")
                    takes.append(s)
                a = [n for t in takes for n in t["matched"]]
                e = [n for t in takes for n in t["extras"]]
                s = summary(a,e)
                us = sum(t["cost"]["us"] for t in takes)
                n = sum(t["cost"]["blocks"] for t in takes)
                active = sum(t["activeFrames"] for t in takes)/(RATE*60)
                duration = sum(t["frames"] for t in takes)/(RATE*60)
                row = dict(study=algorithm,gain=gain,**s,activeRate=div(s["activeFP"],active),
                           minutes=duration,activeMinutes=active,rate=div(s["fp"],duration),
                           meanUs=div(us,n),missedBlocks=sum(t["cost"]["misses"] for t in takes),
                           takes={t["card"]:[t["by"][4],t["clean"][4],t["tp"],t["fp"],t["early"],t["late"]]
                                  for t in takes})
                rows.append(row)
                values.append(row)
                print(algorithm,gain,s["attacks"],s["by"][4],s["clean"][4],s["tp"],s["fn"],s["fp"],
                      round(row["activeRate"],3),s["early"],s["late"],round(100*s["correct"],1),
                      round(row["meanUs"],2),row["missedBlocks"])
            front[algorithm] = [a["gain"] for a in values if not any(
                b["activeRate"] <= a["activeRate"] and b["clean"][4] >= a["clean"][4] and
                (b["activeRate"] < a["activeRate"] or b["clean"][4] > a["clean"][4]) for b in values)]
    for i,a in enumerate(rows):
        for b in rows[i+1:]:
            if a["study"]!=b["study"] and abs(a["activeRate"]-b["activeRate"]) <= .25:
                pairs.append([[r["study"],r["gain"],r["activeRate"],r["clean"][4],r["meanUs"]] for r in (a,b)])
    return dict(rows=rows,frontier=front,closeActiveRates=pairs,
                under={str(c):[[r["study"],r["gain"]] for r in rows if r["activeRate"]<=c]
                       for c in (.5,1,2)})


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("dest")
    p.add_argument("runs",nargs="+")
    args=p.parse_args()
    if not args.dest.isalnum() or not all(n.isalnum() for n in args.runs):
        p.error("Use alphanumeric names")
    dest=WORK/args.dest
    result=calibration(args.runs)
    dest.mkdir()
    write(dest/"calibration.json",result)
