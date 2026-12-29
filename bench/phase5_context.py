"""Offline only. The engine sees a single stream and one admission multiplier."""
import argparse
import base64
import copy
import gzip
import json
from pathlib import Path
import struct
import subprocess
import numpy as np
from phase6_capture import WORK, read, write, sha, digest
from phase6_score import at, decode, replayed, score, show, summary, until, quantiles
from phase6_study import run as direct
from session_b import RATE, ROOT, load_card

MS = RATE//1000
# Whole phrases between reviewed rests. No selected detector output.
# +1 fast-line preset, -1 texture, 0 explicitly mixed/unsure.
PHRASES = [
    ("P01", 0, 24, 1), ("P02", 0, 4, -1), ("P04", 0, 30, 1),
    ("P05", 0, 1, -1), ("P01", 24, 71, 1), ("P02", 4, 8, -1),
    ("P03", 0, 182, 0), ("P02", 8, 12, -1), ("P04", 30, 60, 1),
    ("P05", 1, 2, -1), ("P01", 71, 95, 1), ("P02", 12, 24, -1),
    ("P04", 60, 90, 1), ("P05", 2, 3, -1)
]


def shifted(note, offset):
    n = copy.deepcopy(note)
    for f in ("lo", "hi", "on", "off", "offLo", "offHi", "transient", "stableProbe"):
        if n.get(f) is not None:
            n[f] += offset
    if n.get("curve"):
        n["curve"] = [[t+offset, p] for t, p in n["curve"]]
    return n


def mix(reverse):
    pieces, ns, targets, pos = [], [], [], 0
    cards = {}
    for card, a, b, state in PHRASES[::(-1 if reverse else 1)]:
        if card not in cards:
            r = read(WORK/"ref/development"/(card+".json"))
            if r["source"] != sha(ROOT/"mono"/(card+".wav")):
                raise ValueError("Source changed")
            cards[card] = r["notes"], load_card(card)
        labels, raw = cards[card]
        span = labels[a:b]
        start = span[0]["on"]-90*MS
        end = max(n["offHi"] for n in span)+55*MS
        if (start < 0 or end > len(raw) or max([n["offHi"] for n in labels[:a]]+[0]) > start
                or (b < len(labels) and end > labels[b]["lo"])):
            raise ValueError("Cut includes an adjacent note")
        x = raw[start:end].copy()
        w = np.linspace(0., 1., 5*MS)
        x[:len(w)] *= w
        x[-len(w):] *= w[::-1]
        ns.extend(shifted(n, pos-start) for n in span)
        targets.append((pos, state))
        pieces.append(x)
        pos += len(x)
    if sorted(n["id"] for n in ns) != sorted(n["id"] for labels, _ in cards.values() for n in labels):
        raise ValueError("Omitted or repeated phrase")
    name = "reverse" if reverse else "forward"
    return dict(card=name, frames=pos, rate=RATE, notes=ns), np.concatenate(pieces).astype("<f4"), targets


def bend_controls():
    js = """
        import {strings} from './bench/string-cases.mjs';
        for(const c of strings(48000)){
          if(!['upperBend','lowerBend'].includes(c.slice)) continue;
          console.log(JSON.stringify([c.ref, Buffer.from(new Float32Array(c.audio).buffer).toString('base64')]));
        }
    """
    rows = subprocess.check_output(["node", "--input-type=module", "-e", js])
    x, ns, pos, triggers = [], [], 0, []
    for line in rows.splitlines():
        ref, raw = json.loads(line)
        x.append(np.frombuffer(base64.b64decode(raw), "<f4"))
        for n in ref["notes"]:
            n.update(style=ref["slice"], role="bend" if n.get("curve") else "held",
                     id=ref["id"]+"-"+n["id"], initial=n["key"], key=round(n["key"]),
                     lo=n["on"], hi=n["on"], offLo=n["off"], offHi=n["off"], endType="mute")
            ns.append(shifted(n, pos))
        triggers.extend((pos+m*MS, s) for m,s in [(180, 1), (345, -1), (505, 0)])
        pos += ref["frames"]
    if len(ns) != 96:
        raise ValueError("Changed bend bank")
    return dict(card="bends", frames=pos, rate=RATE, notes=ns), np.concatenate(x), triggers


def replay(exe, x, initial=0, changes=(), *, perturbed=False, width=64, rate=RATE):
    data = (struct.pack("<5i", rate, len(x), initial, len(changes), width)
            +np.asarray(changes, dtype="<i4").tobytes()+x.astype("<f4", copy=False).tobytes())
    cmd = [str(exe)]+(["--false-candidates"] if perturbed else [])
    raw = subprocess.run(cmd, input=data, capture_output=True, check=True)
    return json.loads(raw.stdout)


def selection(frames, targets, switches):
    missed, delays, wrong, opp = 0, [], 0, 0
    for (a, goal), (b, _) in zip(targets, targets[1:]+[(frames,None)]):
        first = None
        for (t, actual), (u, _) in zip(switches, switches[1:]+[[frames, None]]):
            lo, hi = max(a, t), min(b, u)
            if lo >= hi:
                continue
            if actual != goal:
                wrong += hi-lo
                if actual*goal < 0:
                    opp += hi-lo
            elif first is None:
                first = lo
        if first is None:
            missed += 1
        else:
            delays.append((first-a)/MS)
    return dict(unreached=missed, firstMs=quantiles(delays), wrongTime=wrong/frames, oppositeTime=opp/frames,
                perMinute=(len(switches)-1)*60*RATE/frames)


def held(switches, baseline, current):
    # Compare each actually active identity with itself over the boundary.
    # A prior extra can renumber all subsequent voices. Compare matched
    # reference IDs across arms, raw ID and member within each arm.
    rows, steps, diff = [], [], []
    for t, _ in switches[1:]:
        for ident, v in current.items():
            if v["on"] > t-20*MS or until(v) <= t:
                continue
            b = baseline.get(ident)
            if not b or b["on"] > t-20*MS or until(b) <= t+40*MS:
                continue
            stopped = until(v) <= t+40*MS
            row = dict(at=t, id=ident, voice=v["id"], channel=v["ch"], cut=stopped)
            if not stopped:
                times = range(t-5*MS, t+40*MS+1, 5*MS)
                pv = [at(v, u) for u in times]
                pb = [at(b, u) for u in times]
                steps.append(float(np.max(np.abs(np.diff(pv))))*100)
                diff.append(float(np.max(np.abs(np.subtract(pv,pb))))*100)
            rows.append(row)
    return dict(crossings=len(rows), cut=sum(r["cut"] for r in rows),
                stepCents=quantiles(steps), maxStep=max(steps,default=None),
                deltaCents=quantiles(diff), maxDelta=max(diff,default=None), audit=rows)


def evaluate(dest, name, ref, result, targets, baseline):
    events = result.pop("events")
    trace = json.dumps(events,separators=(",", ":")).encode()
    with gzip.open(dest/(name+".json.gz"),"xb",compresslevel=2) as f:
        f.write(trace)
    d = decode(replayed(events,ref["frames"]))
    report = score(ref,d)
    lookup = {v["seq"]:v for v in d[0]}
    mapped = {r["id"]:lookup[r["seq"]] for r in report["matched"] if r["hit"]}
    if report["issues"]:
        raise ValueError(report["issues"])
    controls = result["switches"]
    def split(changes, near):
        def close(t):
            return any(abs(t-z) <= 250*MS for z, _ in changes[1:]) == near
        rows = [r for r in report["matched"] if close(r["on"])]
        extras = [e for e in report["extras"] if close(e["on"])]
        return dict(**summary(rows, extras), doubles=sum("duplicate" in e["tags"] for e in extras))
    report.update(eventHash=digest(trace), cost=result, selection=selection(ref["frames"], targets, controls),
                  held=held(controls, baseline if baseline is not None else mapped, mapped),
                  near=split(targets, True), rest=split(targets, False), atSwitch=split(controls, True),
                  doubles=sum("duplicate" in e["tags"] for e in report["extras"]))
    write(dest/(name+".json"), report)
    show(name, report)
    return mapped, report


def compare(dest, exe, study, reverse):
    ref, x, targets = mix(reverse)
    folder = dest/ref["card"]
    folder.mkdir()
    write(folder/"inputs.json", dict(audio=digest(x.tobytes()),targets=targets,reference=ref))
    forced = [(i+250*MS,s) for i,s in targets[1:]]
    arms = [("fixed",0,[]), ("lead",1,[]), ("texture",-1,[]),
            ("label",targets[0][1],targets[1:]), ("reaction",targets[0][1],forced), ("causal",2,[])]
    base = None
    for arm, state, changes in arms:
        data = replay(exe,x,state,changes)
        if arm == "fixed" and data["events"] != direct(study,x,13)["events"]:
            raise ValueError("Fixed differs from the frozen comparator")
        if arm == "causal":
            other = replay(exe,x,2,perturbed=True)
            if other["switches"] != data["switches"]:
                raise ValueError("Candidate feedback")
            end = 5*RATE+137
            suffix = x[:end+RATE].copy()
            suffix[end:] *= -.19
            p = replay(exe,suffix,2,width=127)
            for k in ("switches","events"):
                if [z for z in p[k] if z[0]<end] != [z for z in data[k] if z[0]<end]:
                    raise ValueError("Future affected "+k)
        mapped, _ = evaluate(folder,arm,ref,data,targets,base)
        if arm == "fixed":
            base = mapped


def stress(dest, exe, ref, x, changes):
    folder = dest/ref["card"]
    folder.mkdir()
    targets = [(0,0)]+changes
    write(folder/"inputs.json", dict(audio=digest(x.astype("<f4").tobytes()),targets=targets,reference=ref))
    base, a = evaluate(folder,"fixed",ref,replay(exe,x),targets,None)
    _, b = evaluate(folder,"forced",ref,replay(exe,x,0,changes),targets,base)
    print(ref["card"],len(b["cost"]["switches"])-1,"changes",b["held"]["crossings"],"held",
          b["held"]["cut"],"induced cuts, identical events",a["eventHash"]==b["eventHash"],flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--exe",type=Path,default=WORK/"context.exe")
    ap.add_argument("--study",type=Path,default=WORK/"candidate.exe")
    args = ap.parse_args()
    if not args.name.isalnum():
        ap.error("Fresh alphanumeric name required")
    dest = WORK/args.name
    dest.mkdir()
    write(dest/"run.json",dict(exe=sha(args.exe),study=sha(args.study),phrases=PHRASES,rate=RATE,
                               wrapper="end of 64 sample block",reactionMs=250))
    stress(dest,args.exe,*bend_controls())
    r = read(WORK/"ref/development/P05.json")
    changes = [(t,s) for n in r["notes"] for t,s in zip(range(n["on"]+400*MS,n["off"]-300*MS,180*MS),
                                                        [1,-1,0]*100)]
    stress(dest,args.exe,r,load_card("P05"),changes)
    for reverse in (False,True):
        compare(dest,args.exe,args.study,reverse)


if __name__ == "__main__":
    main()
