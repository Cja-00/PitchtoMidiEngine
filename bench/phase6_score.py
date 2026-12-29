"""Whole-file event scoring for reviewed, possibly censored, Session B references."""
import argparse
import csv
import math
from collections import Counter, defaultdict, deque
from pathlib import Path
from statistics import median
import numpy as np
from phase6_capture import WORK, DEV, clock, read, sha, write
from session_b import RATE
from phase6_reference import MS

DEADLINES = (5, 10, 15, 20, 30, 50, 80)
STEP = 5*MS


def div(n, d):
    return float(n/d) if d else None


def quantiles(values):
    if not len(values):
        return [None, None]
    s = sorted(values)
    return [float(median(s)), float(s[math.ceil(.95*len(s))-1])]


def boundary(t, width):
    """Raw clock rows -> first available boundary at or after measured readiness."""
    if width <= 0 or t.ndim != 2 or t.shape[1] != 3 or np.any(t < 0):
        raise ValueError("Bad clock")
    ready = t[:, 0]+((t[:, 1]+t[:, 2])*RATE+999999999)//1000000000
    if np.any(np.diff(ready) < 0):
        raise ValueError("Nonmonotonic completion")
    return ((ready+width-1)//width)*width


def captured(folder, card, ref, mode="scheduled"):
    m = read(folder/"run.json")
    if m["rate"] != RATE or m["width"] != 64 or not m["pace"]:
        raise ValueError("Unexpected capture condition")
    rec = m["cards"][card]
    if ref["card"] != card or rec["frames"] != ref["frames"]:
        raise ValueError("Frame mismatch")
    for suffix, key in [(".clock","timing"), (".csv","events"), (".txt","log")]:
        if sha(folder/(card+suffix)) != rec[key]:
            raise ValueError("Changed capture")
    t = clock(folder/(card+".clock"), rec["frames"])
    scheduled = boundary(t, 64)
    if mode not in ("scheduled", "block", "requested"):
        raise ValueError(mode)
    with (folder/(card+".csv")).open(newline="") as f:
        for row in csv.reader(f):
            if len(row) != 9:
                raise ValueError("Wrong event column count")
            sample, b, bus, kind, ch, val, arg, ident = map(int, row[:8])
            extra = float(row[8])
            i = sample//64
            if sample < 0 or bus or not (sample < b <= rec["frames"]) or t[i, 0] != b:
                raise ValueError("Inconsistent event clock or bus")
            d = int(scheduled[i]) if mode == "scheduled" else sample if mode == "requested" else b
            if kind == 65535 and val == 129:
                if not (0 <= arg <= 127 and extra.is_integer() and 0 <= extra <= 127):
                    raise ValueError("Bad bend data bytes")
                kind, val, arg = 2, arg+128*int(extra), 0
            elif kind == 65535:
                kind = 3
            elif kind not in (0, 1):
                raise ValueError(f"Unsupported VST event {kind}")
            yield sample, d, kind, ch, val, arg, ident, extra if kind == 0 else 0.


def replayed(rows, frames, width=64, scheduled=False):
    for u, kind, ch, key, vel, ident in rows:
        # Wrapper requests the first sample after the inclusive observation,
        # including a one-sample carry when the decision lands on the edge.
        if u+1 >= frames:
            continue
        b = min(frames, ((u+1)//width+1)*width)
        yield u+1, b+width*int(scheduled), kind, ch, key, vel, ident, 0.


def decode(rows):
    """Decode member trajectories in wire order. EOF is never converted to an Off."""
    active, voices = {}, []
    bend = defaultdict(float)
    issues = Counter()
    released_bent = set()
    setup = {}
    rpn = defaultdict(lambda: [None, None])
    last = -1
    for seq, (offset, d, kind, ch, key, val, ident, tuning) in enumerate(rows):
        if not (1 <= ch <= 16 and 0 <= offset <= d and last <= d and math.isfinite(tuning)):
            raise ValueError("Bad member, event order or backdating")
        last = d
        if kind == 3:
            if key in (100, 101):
                rpn[ch][101-key] = val
            if key == 6:
                setup[str((ch, *rpn[ch]))] = val
            if key in (120, 123):
                if active.get(ch):
                    issues["forcedCleanup"] += 1
                    active.pop(ch)["cleanup"] = d
                if offset > 256:
                    issues["laterReset"] += 1
            if key != 121:
                continue
            kind, key = 2, 8192
        if kind == 2:
            if not 0 <= key < 16384:
                raise ValueError("Bad pitch word")
            if key in (0, 16383):
                issues["bendRail"] += 1
            released_bent.discard(ch)
            bend[ch] = (key-8192)*48/8192
            if ch in active:
                v = active[ch]
                v["points"].append([d, v["key"]+v["tuning"]+bend[ch]])
            continue
        if kind == 1:
            if ch not in active or active[ch]["key"] != key or active[ch]["id"] != ident:
                issues["orphanOff"] += 1
            else:
                active.pop(ch)["off"] = d
                if bend[ch]:
                    released_bent.add(ch)
        elif kind == 0:
            if ch in active:
                active.pop(ch)["cleanup"] = d
                issues["occupiedMember"] += 1
            if ident >= 0 and any(z["id"] == ident for z in active.values()):
                issues["memberChange"] += 1
            if not 0 <= key <= 127 or not 0 <= val <= 127:
                raise ValueError("Bad attack")
            if ch in released_bent:
                issues["inheritedBend"] += 1
                released_bent.remove(ch)
            # Native VST3 events carry separate On and Off types. The host
            # rounds a floating velocity for logging. Never erase a logged On.
            if not val:
                issues["roundedZero"] += 1
            pitch = float(key+tuning/100+bend[ch])
            v = dict(on=d, off=None, key=key, ch=ch, id=ident, seq=seq, initial=pitch,
                     tuning=tuning/100, velocity=val, offset=offset, points=[[d, pitch]])
            voices.append(v)
            active[ch] = v
        else:
            raise ValueError("Unknown message")
    if released_bent:
        issues["releasedBentAtEnd"] = len(released_bent)
    return voices, dict(issues), setup


def until(v):
    return v["off"] if v["off"] is not None else v.get("cleanup", 1 << 60)


def assign(notes, voices, window, tol):
    """Sparse successive shortest augmenting paths with lexicographic cost.

    Maximise cardinality, then minimise total absolute delay, then pitch error.
    Negative reverse edges allow earlier choices to be undone.
    """
    a = len(notes)
    start = a+len(voices)
    end = start+1
    graph = [[] for _ in range(end+1)]
    def edge(i, j, cost=(0, 0)):
        f = [j, cost, True, len(graph[j])]
        graph[i].append(f)
        graph[j].append([i, (-cost[0], -cost[1]), False, len(graph[i])-1])
        return f
    choices = []
    for i, n in enumerate(notes):
        edge(start, i)
        following = next((m["lo"] for m in notes[i+1:] if n["key"] == m["key"]), 1 << 60)
        for j, v in enumerate(voices):
            if not n["lo"] <= v["on"] <= n["on"]+window*MS or v["on"] >= following:
                continue
            err = abs(n["initial"]-v["initial"])
            if err*100 > tol+1e-8:
                continue
            cost = (abs(n["on"]-v["on"]), round(err*1e6))
            choices.append((i, j, edge(i, a+j, cost)))
    for j in range(len(voices)):
        edge(a+j, end)
    while True:
        dist = {start:(0, 0)}
        prev = {}
        queue = deque([start])
        waiting = {start}
        while queue:
            i = queue.popleft()
            waiting.remove(i)
            if i == end:
                continue
            for e in graph[i]:
                j, w, free, _ = e
                if not free:
                    continue
                score = (dist[i][0]+w[0], dist[i][1]+w[1])
                if j in dist and score >= dist[j]:
                    continue
                dist[j] = score
                prev[j] = i, e
                if j not in waiting:
                    queue.append(j)
                    waiting.add(j)
        if end not in prev:
            break
        k = end
        while k != start:
            p, e = prev[k]
            e[2] = False
            graph[k][e[3]][2] = True
            k = p
    return {i:j for i, j, e in choices if not e[2]}


def pitch_at(points, times):
    a = np.asarray(points, dtype=float)
    ix = np.searchsorted(a[:, 0], times, side="right")-1
    return np.where(ix >= 0, a[ix, 1], np.nan)


def intended(n, times):
    if n.get("curve"):
        return pitch_at(n["curve"], times)
    return np.full_like(times, n["initial"], dtype=float)


def at(v, t):
    return float(pitch_at(v["points"], [t])[0])


def exposure(notes):
    spans = []
    for n in sorted(notes, key=lambda n:n["on"]):
        if spans and spans[-1][1] >= n["on"]:
            spans[-1][1] = max(n["off"], spans[-1][1])
        else:
            spans.append([n["on"], n["off"]])
    return sum(b-a for a, b in spans)


def grids(ref, vs, matches):
    # Identity-bound accuracy and a distinct, unbound pitch-presence screen.
    t = np.arange(0, ref["frames"], STEP)
    pitch = np.full((17, len(t)), np.nan)
    for v in vs:
        i, j = np.searchsorted(t, [v["on"], until(v)])
        if i < j:
            pitch[v["ch"], i:j] = pitch_at(v["points"], t[i:j])
    details, errors, observations = [], [], []
    for k, n in enumerate(ref["notes"]):
        i, j = np.searchsorted(t, [n["on"], n["off"]])
        wanted = intended(n, t[i:j])
        valid = np.isfinite(wanted)
        any_voice = (np.abs(pitch[:, i:j]-wanted) <= .5).any(axis=0)
        observed = np.full(j-i, np.nan)
        if k in matches:
            v = vs[matches[k]]
            live = (t[i:j] >= v["on"]) & (t[i:j] < until(v))
            observed[live] = pitch[v["ch"], i:j][live]
        mask = valid & np.isfinite(observed)
        err = (observed[mask]-wanted[mask])*100
        e = np.abs(err)
        def gap_ms(gap):
            edges = np.flatnonzero(np.diff(np.r_[False, gap & valid, False]))
            return int(max(edges[1::2]-edges[::2], default=0))*5
        errors.extend(e.tolist())
        n0 = max(1, math.ceil(len(err)/5))
        row = dict(valid=int(valid.sum()), bound=int(mask.sum()), inTune=int((e <= 50).sum()),
                   presence=int(any_voice.sum()), absCents=quantiles(e),
                   lostMs=gap_ms(~np.isfinite(observed)), absentMs=gap_ms(~any_voice),
                   outMs=gap_ms(~np.isfinite(observed) | (np.abs(observed-wanted) > .5)),
                   drift=float(np.median(err[-n0:])-np.median(err[:n0])) if len(err) else None,
                   excursion=float(np.max(abs(observed[mask]-n["initial"]))*100) if len(err) else None)
        if n.get("role") == "bend" and len(err):
            ids = np.flatnonzero(valid)
            peak = int(ids[np.argmax(abs(wanted[valid]-n["initial"]))])
            half = .5*(wanted[peak]-n["initial"])
            def crosses(data):
                ok = ids[(data[valid]-n["initial"])*np.sign(half) >= abs(half)]
                return int(ok[0]) if len(ok) else None
            x, y = crosses(observed), crosses(wanted)
            final = ids[-max(1,len(ids)//5):]
            returning = final[mask[final]]
            row.update(bendRms=float(np.sqrt(np.mean(err**2))),
                       peakError=float(100*(observed[peak]-wanted[peak])) if mask[peak] else None,
                       halfLag=None if x is None or y is None else (x-y)*5,
                       returnBias=float(np.median(100*(observed[returning]-wanted[returning]))) if len(returning) else None)
        observations.append((i, j, wanted, observed))
        details.append(row)
    swaps = 0
    for k, (i, j, x, a) in enumerate(observations):
        for l, r, y, b in observations[k+1:]:
            if l >= j:
                break
            n = min(j, r)-l
            s = slice(l-i, l-i+n)
            swap = ((abs(x[s]-y[:n]) >= .5) & (abs(a[s]-y[:n]) < abs(a[s]-x[s])) &
                    (abs(b[:n]-x[s]) < abs(b[:n]-y[:n])))
            edges = np.flatnonzero(np.diff(np.r_[False, swap, False]))
            swaps += int(np.sum(edges[1::2]-edges[::2] >= 3))
    return details, errors, swaps


def groups(notes, voices, pairs, extras):
    out = []
    for group in sorted({n["group"] for n in notes if n.get("group")}):
        ids = [i for i, n in enumerate(notes) if n.get("group") == group]
        first = min(notes[i]["on"] for i in ids)
        last = max(notes[i]["on"] for i in ids)
        row = dict(group=group, hits=sum(i in pairs for i in ids), total=len(ids),
                   complete=all(i in pairs and voices[pairs[i]]["on"] < notes[i]["offHi"] for i in ids))
        for ms in (30, 50, 80):
            t = last+ms*MS
            held = [i for i, n in enumerate(notes) if n["on"] <= t < n["off"]]
            if not all(i in held for i in ids):
                row[str(ms)] = None
                continue
            due = all(i in pairs and voices[pairs[i]]["on"] <= notes[i]["on"]+ms*MS for i in ids)
            exact = sum(v["on"] <= t < until(v) for v in voices) == len(held)
            for i in held:
                if i not in pairs:
                    exact = False
                    break
                v = voices[pairs[i]]
                target = intended(notes[i],np.array([t]))[0]
                if not math.isfinite(target):
                    target = notes[i]["initial"]
                exact &= v["on"] <= t < until(v) and abs(at(v,t)-target) <= .5
            row[str(ms)] = bool(due and exact and not any(first <= v["on"] <= t for v in extras))
        out.append(row)
    return out


def validate(ref):
    ns = ref["notes"]
    if ref["rate"] != RATE or ref["frames"] <= 0 or [n["on"] for n in ns] != sorted(n["on"] for n in ns):
        raise ValueError("Expected ordered native Session B labels")
    if len({n["id"] for n in ns}) != len(ns):
        raise ValueError("Duplicate reference ID")
    for n in ns:
        times = [n[k] for k in ("lo", "on", "hi", "offLo", "off", "offHi")]
        if (times != sorted(times) or not all(type(t) is int and 0 <= t <= ref["frames"] for t in times)
                or n["on"] >= n["off"] or not 0 <= n["key"] <= 127 or not math.isfinite(n["initial"])):
            raise ValueError("Invalid intended note")
        if (n["off"] == ref["frames"]) != (n["endType"] == "file-cut"):
            raise ValueError("Inconsistent EOF censoring")
        prev = n["on"]-1
        for t, p in n.get("curve", []):
            if not prev < t < n["off"] or (p is not None and not math.isfinite(p)):
                raise ValueError("Invalid reference contour")
            prev = t


def score(ref, decoded, *, window=80, tol=50, collect_errors=None):
    vs, issues, setup = decoded
    validate(ref)
    ns = ref["notes"]
    pairs = assign(ns, vs, window, tol)
    taken = set(pairs.values())
    extra = [v for i, v in enumerate(vs) if i not in taken]
    details, errors, swaps = grids(ref, vs, pairs)
    if collect_errors is not None:
        collect_errors.extend(errors)
    matched, extras = [], []
    for v in extra:
        p, t = v["initial"], v["on"]
        active = [n for n in ns if n["on"] <= t < n["off"]]
        tags = []
        eligible = [n for n in ns if n["lo"] <= t <= n["on"]+window*MS]
        if any(abs(abs(n["key"]-p)-12) <= .5 for n in active+eligible):
            tags.append("octave")
        if any(abs(p-n["key"]-19.02) <= .5 for n in active+eligible):
            tags.append("third")
        if any(abs(n["key"]-p) <= .5 for n in active):
            tags.append("same")
        if any(abs(n["initial"]-p) <= tol/100 for n in eligible):
            tags.append("duplicate")
        possible = [n for j,n in enumerate(ns) if j not in pairs and abs(n["initial"]-p) <= tol/100]
        if sum(n["on"]+window*MS < t < n["offHi"] for n in possible) == 1:
            tags.append("late")
        if any(n["lo"]-window*MS <= t < n["lo"] for n in possible):
            tags.append("early")
        extras.append(dict(on=t, pitch=p, seq=v["seq"], off=v["off"], active=bool(active), tags=tags))
    for i, n in enumerate(ns):
        r = dict(id=n["id"], key=n["key"], style=n["style"], role=n.get("role"), on=n["on"],
                 off=n["off"], kind=n["endType"], confidence=n.get("confidence"), hit=i in pairs,
                 early=False, late=False, hanging=False, release=None, wrong=False,
                 merged=False, ms=None, **details[i])
        if i in pairs:
            v = vs[pairs[i]]
            dt = v["on"]-n["on"]
            wrong = any(n["lo"] <= e["on"] <= n["on"]+window*MS and
                        (e["on"], e["seq"]) < (v["on"], v["seq"]) for e in extra)
            r.update(seq=v["seq"], ch=v["ch"], voice=v["id"], velocity=v["velocity"],
                     initial=v["initial"], d=v["on"], actualOff=v["off"], wrong=wrong,
                     ms=dt/MS, bounds=[(v["on"]-n[j])/MS for j in ("hi", "lo")],
                     beforeOff=v["on"] < n["offHi"], rawKey=v["key"],
                     initialError=(v["initial"]-n["initial"])*100,
                     requested=v["offset"], endObserved=until(v) < 1 << 60,
                     censoredMs=max(0, min(until(v),ref["frames"])-n["off"])/MS if v["off"] is None else None)
            if n["endType"] == "file-cut":
                r["early"] = until(v) < n["offLo"]-20*MS
            elif v["off"] is not None:
                r["release"] = (v["off"]-n["off"])/MS
                r["early"] = v["off"] < n["offLo"]-20*MS
                r["late"] = v["off"] > n["offHi"]+50*MS
                r["hanging"] = v["off"] > n["offHi"]+200*MS
            else:
                r["hanging"] = True
        else:
            r["merged"] = any(v["on"] < n["lo"] and until(v) > n["on"]+20*MS and
                              abs(at(v, n["on"])-n["initial"]) <= .5 for v in vs)
        matched.append(r)
    joint = []
    for i, n in enumerate(ns):
        if n["key"] not in (48, 55):
            continue
        for k, b in enumerate(ns):
            if b["key"] != 36 or b["on"] >= n["off"] or b["off"] <= n["on"]:
                continue
            a, z = max(n["on"], b["on"]), min(n["off"], b["off"])
            # Only a single upper birth counts. A later bass re-pick does
            # not supply another chance to detect that upper.
            bass_ok = k in pairs
            if bass_ok:
                x = vs[pairs[k]]
                # Check from the intended overlap, even if the upper is late
                # or missing. Give a later bass its own association window.
                start = max(x["on"], a)
                bass_ok = (start < z <= until(x) and abs(at(x,start)-b["initial"]) <= .5 and
                           all(abs(p-b["initial"]) <= .5 for t, p in x["points"] if start <= t < z) and
                           not any(a <= v["on"] < z and abs(v["initial"]-b["initial"]) <= .5 for v in extra))
            ok = False
            spacing = None
            if k in pairs and i in pairs:
                x, y = vs[pairs[k]], vs[pairs[i]]
                spacing = ((y["on"]-x["on"])-(n["on"]-b["on"]))/MS
                ok = (bass_ok and max(x["on"], y["on"], a) < z <= until(y) and x["ch"] != y["ch"] and
                      not any(a <= v["on"] < z and abs(v["initial"]-n["initial"]) <= .5 for v in extra))
            joint.append(dict(id=n["id"], key=n["key"], order=n.get("order"), level=n.get("level"),
                              bassStable=bool(bass_ok), spacingError=spacing,
                              bass=b["id"], bassHit=k in pairs,
                              bass30=bool(k in pairs and matched[k]["ms"] <= 30 and matched[k]["beforeOff"]),
                              laterBassLate=b["on"]>n["on"] and (k not in pairs or matched[k]["ms"]>30),
                              upper30=bool(i in pairs and matched[i]["ms"] <= 30 and matched[i]["beforeOff"]),
                              uninterrupted=bool(ok), success=bool(ok and matched[i]["ms"] <= 30)))
            break
    return dict(card=ref["card"], frames=ref["frames"], activeFrames=exposure(ns),
                matched=matched, extras=extras, n=len(ns), starts=len(vs), open=sum(until(v) >= 1 << 60 for v in vs),
                issues=issues, setup=setup, absCents=quantiles(errors), swaps=swaps, joint=joint,
                groups=groups(ns, vs, pairs, extra), **summary(matched, extras))


def summary(rows, extras=()):
    tp = sum(r["hit"] for r in rows)
    valid = sum(r["valid"] for r in rows)
    def curve(clean):
        return [sum(r["hit"] and r["beforeOff"] and r["ms"] <= ms and not (clean and r["wrong"])
                    for r in rows) for ms in DEADLINES]
    return dict(attacks=len(rows), tp=tp, fp=len(extras), fn=len(rows)-tp, by=curve(False), clean=curve(True),
                wrong=sum(r["wrong"] for r in rows),
                delay=quantiles([max(0., r["ms"]) for r in rows if r["hit"]]),
                release=quantiles([r["release"] for r in rows if r["release"] is not None]),
                early=sum(r["early"] for r in rows), late=sum(r["late"] for r in rows),
                hanging=sum(r["hanging"] for r in rows), merged=sum(r["merged"] for r in rows),
                valid=valid, presence=div(sum(r["presence"] for r in rows), valid),
                coverage=div(sum(r["bound"] for r in rows), valid), correct=div(sum(r["inTune"] for r in rows), valid),
                activeFP=sum(e["active"] for e in extras))


def show(name, s):
    def num(x):
        return "-" if x is None else f"{x:.1f}"
    print(name, s["card"], s["attacks"], "by30/50/80", *s["by"][-3:], "clean", *s["clean"][-3:],
          "extra", s["fp"], "off", s["early"], s["late"], "open", s["open"],
          "presence/bound%", num(100*(s["presence"] or 0)), num(100*(s["correct"] or 0)),
          "ms", *map(num, s["delay"]), flush=True)


def evaluate(folder, refdir, card, mode="scheduled"):
    ref = read(refdir/(card+".json"))
    data = decode(captured(folder, card, ref, mode))
    report = score(ref, data)
    if report["starts"] != read(folder/"run.json")["cards"][card]["starts"]:
        raise ValueError("Dropped attacks")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--cards", nargs="+", choices=DEV, default=DEV)
    parser.add_argument("--mode", choices=["block", "scheduled"], default="scheduled")
    args = parser.parse_args()
    dest = args.folder/("dev-"+args.mode)
    dest.mkdir()
    for card in args.cards:
        report = evaluate(args.folder, WORK/"ref/development", card, args.mode)
        write(dest/(card+".json"), report)
        show(args.folder.name, report)
