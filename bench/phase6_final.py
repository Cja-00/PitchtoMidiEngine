"""Lock analysis and scoring, then seal DI-only references, then run one paired audit.

Run at repository root. There is deliberately no option to change the files,
order, settings or output folder. 'continue' may finish a disrupted evaluation
but it never replays a source/instance already claimed.
"""
import argparse
from itertools import combinations
import os
import platform
from pathlib import Path
import shutil
import sys
import numpy as np

import phase6_seal as gate
from phase6_capture import artifacts, capture, HOST, MODULE, WORK, read, write, sha
from phase6_score import validate, DEADLINES
from phase6_report import analyze, SEED
from session_b import ROOT, RATE

PACKAGE = Path("bench-out/p6-package")
SOURCES = (
    "bench/phase6_final.py", "bench/phase6_seal.py", "bench/phase6_score.py",
    "bench/phase6_report.py", "bench/phase6_capture.py", "bench/phase6_reference.py",
    "bench/session_b.py", "bench/session_b_run.py", "bench/probe.mjs", "bench/audio.mjs",
    "native/probe.mjs", "native/build-p6.ps1", "native/CMakeLists.txt",
    "native/plugin.cpp", "native/engine.cpp", "native/event-test.cpp",
    "native/p6_payload.py", "native/package-p6.ps1", "docs/02-benchmark.md"
)
ARMS = ("v01","mg3","p6")


def versions():
    manifest=read(PACKAGE/"payload.json")
    tested=(PACKAGE/"validated-module.sha256").read_text(encoding="ascii").strip().lower()
    binary=manifest["files"]["PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3"]
    if not (manifest["version"]=="0.2.0" and tested==binary==sha(MODULE)):
        raise ValueError("Expected the tested private module")
    versions={key:artifacts(key) for key in ARMS}
    if len({v["host"] for v in versions.values()})!=1 or versions["v01"]["host"]!=sha(HOST):
        raise ValueError("Capture host mismatch")
    return versions


def lock():
    files=[Path(k) for k in SOURCES]+sorted(Path("native").glob("*.hpp"))
    files.extend([PACKAGE/"payload.json",PACKAGE/"validated-module.sha256"])
    dev=sorted((WORK/"ref/development").glob("*.json"))
    files.extend(dev)
    cpu=platform.processor()
    if sys.platform=="win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu=winreg.QueryValueEx(key,"ProcessorNameString")[0]
    receipt=dict(utc=gate.now(),inventory=gate.inventory(),audit=sha(ROOT/"audit.json"),
                 cards=gate.CARDS,order=gate.ORDER,versions=versions(),
                 files={str(p):sha(p) for p in files},os=platform.platform(),python=sys.version,
                 cpu=cpu,logical=os.cpu_count(),numpy=np.__version__,
                 settings=dict(paced=True,width=64,rate=RATE,source="complete mono PCM24 to float32 dual mono",
                     v01="installed Joint at default",p6="Ensemble +0 dB 16 ms, pass, channel bends",
                     mg3="saved Expressive C2, DAW MIDI, MPE",memberRange=48,latencyAdjustment=0),
                 scoring=dict(deadlines=DEADLINES,primary="first pass, completion rounded up to next 64 samples",
                     sensitivity="unpriced block end, project u+1, 25 cents and 50 ms reassociation",
                     silentOutput="count completed empty outputs as all misses, flag setup",
                     windows=[80,50],tolerances=[50,25],bootstrapSeed=SEED,draws=10000,
                     unit="equal-take paired, descriptive only, repeat excluded",
                     primarySubset=["N03","N04","N05"],primaryMeasure="upper30 and uninterrupted bass",
                     gate="same session, one reviewer, matched active-FP and cost unresolved"),
                 dev={c.stem:sha(c) for c in dev})
    if len(receipt["dev"])!=9:
        raise ValueError("Missing development records")
    gate.TRIAL.mkdir()
    for path in (gate.REF,gate.TRIAL/"journal",gate.TRIAL/"claims",gate.TRIAL/"raw"):
        path.mkdir()
    gate.unique(gate.TRIAL/"lock.json",receipt)
    gate.record("locked")
    print("Locked before reference review",sha(gate.TRIAL/"lock.json"))


def references():
    lock=gate.locked()
    paths={p.stem:p for p in gate.REF.glob("*.json")}
    if set(paths)!=set(gate.CARDS):
        raise ValueError("Need six complete reference packets")
    read_cards={z["details"]["card"] for p in (gate.TRIAL/"journal").glob("*.json")
                if (z:=gate.load(p))["action"]=="read" and z["details"]["purpose"]=="annotation"}
    if read_cards!=set(gate.CARDS):
        raise ValueError("Missing DI-only review")
    for card,path in paths.items():
        ref=gate.load(path)
        entry=lock["inventory"][card]
        validate(ref)
        if (ref["card"]!=card or ref["split"]!="reserve" or ref["source"]!=entry["sha256"]
                or ref["frames"]!=entry["frames"] or not ref["notes"]):
            raise ValueError("Reference identity mismatch")
        if any(not n.get("confidence") or not n.get("endType") for n in ref["notes"]):
            raise ValueError("Missing uncertainty or endpoint")
        if card.startswith("N") and ref.get("decay")!="natural":
            raise ValueError("Natural decay required")
    return {key:sha(path) for key,path in paths.items()}


def seal():
    path=Path("bench/phase6_reserve_labels.py")
    receipt=dict(utc=gate.now(),lock=sha(gate.TRIAL/"lock.json"),references=references(),
                 labels={str(path):sha(path)},review="single DI review, natural N decay, censored file ends",
                 endOfReview=gate.verify_journal())
    gate.unique(gate.TRIAL/"seal.json",receipt)
    gate.record("sealed",hash=sha(gate.TRIAL/"seal.json"))
    print("Sealed references before paired comparison",sha(gate.TRIAL/"seal.json"))


def verified():
    sealed=gate.load(gate.TRIAL/"seal.json")
    if sealed["lock"]!=sha(gate.TRIAL/"lock.json") or references()!=sealed["references"]:
        raise ValueError("Labels changed")
    for path,expected in sealed["labels"].items():
        if sha(Path(path))!=expected:
            raise ValueError("Reference procedure changed")
    current=gate.locked()
    if current["versions"]!=versions():
        raise ValueError("Frozen artifacts differ")
    return current


def path_for(ix,card):
    return gate.TRIAL/"raw"/f"{ix}-{card}"


def collect(ix, runner, card, frozen):
    dest=path_for(ix,card)
    # Capture each official entry in a new host with separate immutable
    # records, so an interruption never invalidates a previous take.
    claim=gate.TRIAL/"claims"/f"{ix}-{card}.json"
    if claim.exists() or dest.exists():
        print("Skip existing attempt",ix,card,flush=True)
        return
    gate.record("begin",index=ix,plugin=runner,card=card)
    try:
        capture(dest,runner,[card],lambda c:gate.source(c,"comparison",ix),frozen)
    except Exception as exc:
        gate.record("interrupted",index=ix,plugin=runner,card=card,reason=str(exc)[-300:])
        print("Marked unavailable",ix,card,str(exc)[-200:],flush=True)
        # Setup failures may invalidate the comparison. Check the locked
        # inputs again before processing any remaining planned entries.
        verified()
        return
    gate.record("captured",index=ix,plugin=runner,card=card,run=sha(dest/"run.json"))


def included():
    ok={}
    seen=set()
    for p in sorted((gate.TRIAL/"journal").glob("*.json")):
        row=gate.load(p)
        if row["action"]=="read" and row["details"]["purpose"]=="comparison":
            z=row["details"]
            key=z["passIndex"],z["card"]
            if key in seen or not 1<=key[0]<=len(gate.ORDER) or key[1] not in gate.CARDS:
                raise ValueError("Duplicate or unidentified comparison read")
            claim=gate.load(gate.TRIAL/"claims"/f"{key[0]}-{key[1]}.json")
            if (claim["index"],claim["card"],claim["plugin"])!=(*key,gate.ORDER[key[0]-1]):
                raise ValueError("Comparison claim mismatch")
            seen.add(key)
        if row["action"]=="captured":
            z=row["details"]
            key=z["index"],z["card"]
            if (key not in seen or key in ok or z["plugin"]!=gate.ORDER[key[0]-1] or
                    sha(path_for(*key)/"run.json")!=z["run"]):
                raise ValueError("Duplicate or altered trial")
            ok[key]=z["run"]
    return ok


def assemble(dest,indices,cards,lock):
    folders=[]
    for ix in indices:
        runner=gate.ORDER[ix-1]
        folder=dest/(str(ix)+runner)
        folder.mkdir()
        manifest=dict(**lock["versions"][runner],rate=RATE,width=64,pace=True,cards={})
        for card in cards:
            raw=path_for(ix,card)
            one=read(raw/"run.json")
            if ("end" not in one or list(one["cards"])!=[card] or
                    any(one[k]!=v for k,v in manifest.items() if k not in ("start","end","cards"))):
                raise ValueError("Unverified capture")
            manifest.setdefault("start",one["start"])
            manifest["end"]=one["end"]
            row=one["cards"][card]
            for kind,suffix in [("timing",".clock"),("events",".csv"),("log",".txt")]:
                leaf=card+suffix
                if sha(raw/leaf)!=row[kind]:
                    raise ValueError("Changed output")
                shutil.copyfile(raw/leaf,folder/leaf)
            manifest["cards"][card]=row
        write(folder/"run.json",manifest)
        folders.append(folder)
    return folders


def compare():
    root=gate.TRIAL
    if (root/"completed.json").exists() or not (root/"all-attempted.json").exists():
        raise ValueError("Evaluation not open for reporting")
    lock=verified()
    recorded=included()
    full=tuple(range(1,len(gate.ORDER)+1))
    def shared(indices):
        return [c for c in gate.CARDS if all((i,c) in recorded for i in indices)]
    groups=[full]
    if len(shared(full))!=len(gate.CARDS):
        groups.extend(tuple(i for i in full if gate.ORDER[i-1] in members)
                      for members in combinations(ARMS,2) if "p6" in members)
    receipts={}
    for indices in groups:
        cards=shared(indices)
        if not cards:
            continue
        number=sum(1 for _ in root.glob("comparison-*"))
        dest=root/f"comparison-{number}"
        dest.mkdir()
        dirs=assemble(dest,indices,cards,lock)
        analyze(dirs,gate.REF,cards,dest/"report")
        receipts[dest.name]=dict(cards=cards,indices=indices,report=sha(dest/"report/report.json"),
            files={p.relative_to(dest).as_posix():sha(p) for p in sorted(dest.rglob("*")) if p.is_file()})
    missing=[(i,c) for i in full for c in gate.CARDS if (i,c) not in recorded]
    digest=gate.record("final",reports=receipts,missing=missing)
    gate.unique(root/"completed.json",dict(utc=gate.now(),seal=sha(root/"seal.json"),
                reports=receipts,journal=digest,missing=missing,completed=len(recorded)))
    print("Finished",len(recorded),"of",len(full)*len(gate.CARDS),"planned captures. Unavailable",missing)


def evaluate(resume=False):
    root=gate.TRIAL
    if (root/"completed.json").exists():
        raise ValueError("Single comparison already finished")
    lock=verified()
    digest=sha(root/"seal.json")
    if resume:
        if gate.load(root/"started.json")["seal"]!=digest:
            raise ValueError("Changed freeze")
    else:
        gate.unique(root/"started.json",dict(seal=digest,utc=gate.now()))
        gate.record("started",seal=digest)
    if not (root/"all-attempted.json").exists():
        for ix,runner in enumerate(gate.ORDER,1):
            for card in gate.CARDS:
                collect(ix,runner,card,lock["versions"][runner])
        gate.unique(root/"all-attempted.json",dict(utc=gate.now(),journal=gate.verify_journal()))
    compare()


def verify():
    verified()
    end=gate.load(gate.TRIAL/"completed.json")
    if (end["seal"]!=sha(gate.TRIAL/"seal.json") or end["journal"]!=gate.verify_journal()
            or end["completed"]!=len(included())):
        raise ValueError("Audit mismatch")
    last=gate.load(sorted((gate.TRIAL/"journal").glob("*.json"))[-1])
    if (last["action"]!="final" or last["details"]["reports"]!=end["reports"] or
            last["details"]["missing"]!=end["missing"]):
        raise ValueError("Completion receipt mismatch")
    for key,row in end["reports"].items():
        if sha(gate.TRIAL/key/"report/report.json")!=row["report"]:
            raise ValueError("Changed report")
        for name,h in row["files"].items():
            if sha(gate.TRIAL/key/name)!=h:
                raise ValueError("Changed comparison file "+name)
    for key in included():
        folder=path_for(*key)
        card=key[1]
        meta=read(folder/"run.json")["cards"][card]
        for k,s in [("timing",".clock"),("events",".csv"),("log",".txt")]:
            if sha(folder/(card+s))!=meta[k]:
                raise ValueError("Changed raw capture")
    print("Verified",end["completed"],"captures. Missing",end["missing"])


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    actions={"lock":lock,"seal":seal,"evaluate":evaluate,"continue":lambda:evaluate(True),"verify":verify}
    ap.add_argument("action",choices=actions)
    actions[ap.parse_args().action]()
