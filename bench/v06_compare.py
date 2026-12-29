"""Paired runs of the installed Clarity and the saved MIDI Guitar 3 patch.

Run from the repository root. All saved material stays under ignored bench-out.
Only the nine reviewed development files are admissible. No reserve reader.
"""
import argparse
from pathlib import Path
import platform
import shutil
import sys
import numpy as np

import phase6_capture as c
from phase6_report import analyze
from v05_eval import source, OUT as CLARITY

OUT = Path("bench-out/v06")
PAIR = OUT / "comparison"
BINARY = "80d134526d122fc43b4c72d74ad53b10eb135957979ab517c7065f2925949ee7"
HOST = "c3678e64946647a8f6854cf31740168962dcfb918d3bddbc8b0d778ffb104d96"
PIN = "a469875fd87a0017d219e48ce0e28099ccc9a7fbcc6e232f81b136bf6807b66a"
NAME = "PitchtoMidiEngine v0.5.vst3"
INSTALLED = Path.home() / "AppData/Local/Programs/Common/VST3" / NAME / "Contents/x86_64-win" / NAME
ORDER = ("clarity", "mg3", "mg3", "clarity")
SCRIPTS = ("v06_compare", "phase6_capture", "phase6_score", "phase6_report", "v03_eval", "session_b")
REF = c.WORK / "ref/development"


def need(check, message):
    if not check:
        raise ValueError(message)


def frozen():
    need(c.sha(CLARITY / "candidate.json") == PIN and c.sha(INSTALLED) == BINARY
         and c.sha(c.HOST) == HOST, "Changed Clarity or host")
    c.ENGINES["clarity"] = INSTALLED
    controls = {arm:c.artifacts(arm) for arm in sorted(set(ORDER))}
    papers = {key:c.sha(Path("bench") / (key + ".py")) for key in SCRIPTS}
    refs = {card:c.sha(REF / (card + ".json")) for card in c.DEV}
    return dict(order=list(ORDER), controls=controls, references=refs, scripts=papers,
                width=64, rate=c.RATE, python=sys.version, numpy=np.__version__, os=platform.platform())


def verify(root, arm, record):
    info = c.read(root / "run.json")
    need("end" in info and tuple(info["cards"]) == c.DEV, "Incomplete trial")
    need(all(info[k] == v for k,v in record["controls"][arm].items()), "State or binary changed")
    for card,row in info["cards"].items():
        for suffix,key in [("clock","timing"), ("txt","log"), ("csv","events")]:
            need(c.sha(root / (card+"."+suffix)) == row[key], "Corrupt " + card)
        need(row["input"] == c.read(c.WORK / "Built/1p6/run.json")["cards"][card]["input"],
             "Different input " + card)


def trial():
    record = frozen()
    folders = []
    for i,arm in enumerate(ORDER,1):
        name = str(i) + arm
        path = PAIR / name
        if not path.exists():
            need(shutil.disk_usage(".").free > 1200_000_000, "Low disk space")
            need(record == frozen(), "Controls changed")
            c.capture(path, arm, c.DEV, lambda k:source(k)[1], record["controls"][arm])
        verify(path, arm, record)
        folders.append(path)
    need(record == frozen(), "Changed analysis")
    analyze(folders, REF, c.DEV, PAIR / "scores")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("start", "finish", "verify"))
    args = ap.parse_args()
    record = frozen()
    if args.action == "start":
        PAIR.mkdir(parents=True)
        c.write(PAIR/"plan.json", record)
    need(c.read(PAIR/"plan.json") == record, "Changed comparison plan")
    if args.action == "verify":
        for i,arm in enumerate(ORDER,1):
            verify(PAIR/(str(i)+arm), arm, record)
    else:
        trial()
    print("Checked", PAIR)


if __name__=="__main__":
    main()
