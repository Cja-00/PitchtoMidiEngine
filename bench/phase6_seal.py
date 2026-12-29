"""One local holdback for Session B. The development loader remains closed to it.

The annotation entry point has no access to any plugin or engine in this
module. The comparison may read a take once for each predeclared repetition.
This is an audit trail for a local experiment, not a filesystem security wall.
"""
import datetime
import json
import os
from pathlib import Path

from session_b import ROOT, SEALED, RATE, sha, wav

CARDS = ("N03","N04","N05","N07","B01","R01")
ORDER = ("v01","mg3","p6","p6","mg3","v01")
TRIAL = ROOT/"paired-p6"
REF = TRIAL/"references"


def now():
    return datetime.datetime.now(datetime.UTC).isoformat()


def unique(path, doc):
    with path.open("x",encoding="utf8") as f:
        json.dump(doc,f,allow_nan=False,sort_keys=True,indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def inventory():
    audit=load(ROOT/"audit.json")
    selected=[a for a in audit["files"] if a["role"]=="reserve"]
    if (set(CARDS)!=SEALED or {a["card"] for a in selected}!=SEALED or len(selected)!=len(CARDS)
            or len({a["sha256"] for a in selected})!=len(CARDS)
            or any(a["rate"]!=RATE or a["frames"]<=0 for a in selected)):
        raise ValueError("Changed holdback partition")
    return {a["card"]:{k:a[k] for k in ("sha256","frames","rate","exportHash")} for a in selected}


def verify_journal():
    prior=sha(TRIAL/"lock.json")
    for ix,path in enumerate(sorted((TRIAL/"journal").glob("*.json"))):
        if path.name!=f"{ix:06}.json" or load(path)["previous"]!=prior:
            raise ValueError("Missing or modified journal record")
        prior=sha(path)
    return prior


def record(action, **details):
    previous=verify_journal()
    index=sum(1 for _ in (TRIAL/"journal").glob("*.json"))
    path=TRIAL/"journal"/f"{index:06}.json"
    unique(path,dict(previous=previous,action=action,utc=now(),details=details))
    return sha(path)


def locked():
    lock=load(TRIAL/"lock.json")
    if (lock["inventory"]!=inventory() or lock["audit"]!=sha(ROOT/"audit.json")
            or lock["cards"]!=list(CARDS) or lock["order"]!=list(ORDER)):
        raise ValueError("Changed schedule or intake")
    for path,expected in lock["files"].items():
        if sha(Path(path))!=expected:
            raise ValueError("Changed locked file "+path)
    verify_journal()
    return lock


def source(card, purpose, ix=None):
    if card not in CARDS:
        raise ValueError("Expected one of the six reserved files")
    lock=locked()
    if purpose=="annotation":
        if ix is not None or (TRIAL/"seal.json").exists() or (TRIAL/"started.json").exists():
            raise ValueError("Reference annotation is closed")
    elif purpose=="comparison":
        if type(ix) is not int or not 1<=ix<=len(ORDER):
            raise ValueError("Unexpected repetition")
        seal=load(TRIAL/"seal.json")
        if seal["lock"]!=sha(TRIAL/"lock.json") or load(TRIAL/"started.json")["seal"]!=sha(TRIAL/"seal.json"):
            raise ValueError("Changed freeze")
        if (TRIAL/"completed.json").exists():
            raise ValueError("Comparison closed")
        if sha(REF/(card+".json"))!=seal["references"][card]:
            raise ValueError("Changed reference")
        # A durable claim comes before the read. Never retry a file after
        # claiming it, even if a client dies between read and capture.
        unique(TRIAL/"claims"/f"{ix}-{card}.json",dict(utc=now(),index=ix,plugin=ORDER[ix-1],card=card))
    else:
        raise ValueError("Unknown read purpose")
    src=ROOT/"mono"/(card+".wav")
    entry=lock["inventory"][card]
    if sha(src)!=entry["sha256"]:
        raise ValueError("Source checksum changed")
    record("read",card=card,purpose=purpose,passIndex=ix,checksum=entry["sha256"])
    x=wav(src)
    if len(x)!=entry["frames"] or sha(src)!=entry["sha256"]:
        raise ValueError("Source changed during read")
    return x


def annotation(card):
    return source(card,"annotation")
