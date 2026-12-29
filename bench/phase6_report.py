"""Score paired, whole-file development or sealed final captures.

Only the first run of each plugin supplies the primary estimates. Keep all
repeat results, requested offsets, processing cost and real scheduling delay.
The CLI reads only the development cards. Reserve use requires the seal.
"""
import argparse
import csv
from collections import Counter, defaultdict
from statistics import mean
import numpy as np
from phase6_capture import DEV, WORK, ROOT, RATE, read, write, clock, measure, sha
from phase6_score import MS, DEADLINES, assign, decode, captured, score, summary, quantiles, div, until

SEED = 846612


def take_stats(s, ref):
    notes, m = ref["notes"], s["matched"]
    noise = [e for e in ref.get("observations", []) if "licks, scrape" in e["comment"]]
    for e in s["extras"]:
        e["noise"] = any(x["start"] <= e["on"] < x["end"] for x in noise)
    s["noiseFrames"] = sum(x["end"]-x["start"] for x in noise)
    s["noiseFP"] = sum(e["noise"] for e in s["extras"])
    s["idleFP"] = sum(not e["active"] and not e["noise"] for e in s["extras"])
    s["tags"] = dict(Counter(t for e in s["extras"] for t in e["tags"]))
    s["censored"] = sum(n["endType"] == "file-cut" for n in notes)
    s["unresolved"] = sum(e["hit"] and e["release"] is None and e["kind"] != "file-cut" for e in m)
    s["sameKey"] = sum(x["hit"] and x["key"] == x["rawKey"] for x in m)
    order, gaps = [], []
    last = {}
    for i, (n,x) in enumerate(zip(notes,m,strict=True)):
        prev = m[i-1] if i and notes[i-1]["hi"] < n["lo"] else None
        if prev and prev["hit"] and x["hit"]:
            order.append((prev["d"],prev["seq"]) >= (x["d"],x["seq"]))
        if n["key"] in last:
            y = last[n["key"]]
            if y["hit"] and x["hit"] and x["on"]-y["off"] <= 250*MS:
                gap = None if y["actualOff"] is None else (x["d"]-y["actualOff"])/MS
                gaps.append(dict(ids=[y["id"],x["id"]],ms=gap,actual=(x["on"]-y["off"])/MS))
        last[n["key"]] = x
        if x["hit"] and n.get("transient") is not None:
            x["transientMs"] = (x["d"]-n["transient"])/MS
        x["labels"] = dict(register="low" if x["key"] < 48 else "mid" if x["key"] < 67 else "upper",
                           style=x["style"], role=x.get("role") or "unspecified", order=str(n.get("order") or "unspecified"),
                           confidence=n.get("confidence") or "unrated", level=str(n.get("level") or "unrated"),
                           polyphony=str(sum(z["on"] <= n["on"] < z["off"] for z in notes)),
                           spacing="first" if not i else next((str(t) for t in (30,60,100,160,250,500)
                                                               if n["on"]-notes[i-1]["on"] <= t*MS),">500"),
                           transition="near" if any(abs(n["on"]-t) <= 250*MS for t in ref.get("changes",[]))
                                      else "steady" if ref.get("changes") else "unmarked")
    s.update(reversals=sum(order), ordered=len(order), repicks=gaps)
    s["slices"] = {style:summary([x for x in m if x["style"] == style]) for style in sorted({x["style"] for x in m})}


def primary_pairs(takes):
    """Count upper births once on the three designated source takes."""
    selected = {c:s for c,s in takes.items() if c in ("N03","N04","N05")}
    rows = []
    for c,s in selected.items():
        notes = {n["id"]:n for n in s["matched"]}
        rows.extend((c,j,notes[j["id"]]) for j in s["joint"])
    def summarize(items):
        out = dict(total=len(items))
        for key in ("upper30","bass30","bassHit","bassStable","success","laterBassLate","uninterrupted"):
            out[key] = sum(j[key] for _,j,_ in items)
        out["spacingMs"] = quantiles([abs(j["spacingError"]) for _,j,_ in items if j["spacingError"] is not None])
        out["spacings"] = sum(j["spacingError"] is not None for _,j,_ in items)
        out["upper"] = summary([n for _,_,n in items])
        for k in ("joint","cleanJoint"):
            out[k] = [sum(j["uninterrupted"] and n["ms"] <= deadline and (k=="joint" or not n["wrong"])
                          for _,j,n in items) for deadline in DEADLINES]
        if out["joint"][4] != out["success"]:
            raise ValueError("Inconsistent joint count")
        return out
    out=summarize(rows)
    out["byCard"] = {c:summarize([r for r in rows if r[0]==c]) for c in selected}
    for k in ("key","order","level"):
        out[k] = {v:summarize([r for r in rows if str(r[1][k])==v])
                  for v in sorted({str(j[k]) for _,j,_ in rows})}
    return out


def pool(takes, errors):
    ns = [x for s in takes for x in s["matched"]]
    es = [x for s in takes for x in s["extras"]]
    total = lambda key: sum(s[key] for s in takes)
    out = summary(ns,es)
    tp,fp,fn = out["tp"],out["fp"],out["fn"]
    mins = total("frames")/(60*RATE)
    active = total("activeFrames")/(60*RATE)
    noise = total("noiseFrames")/(60*RATE)
    idle = mins-active-noise
    out.update(minutes=mins, activeMinutes=active, noiseMinutes=noise, idleMinutes=idle,
               precision=div(tp,tp+fp),recall=div(tp,tp+fn),f1=div(2*tp,2*tp+fp+fn),
               extrasPerMin=div(fp,mins), activePerMin=div(out["activeFP"],active),
               noisePerMin=div(total("noiseFP"),noise),idlePerMin=div(total("idleFP"),idle),
               extrasPerAttack=div(fp,tp+fn), tags=dict(Counter(tag for e in es for tag in e["tags"])),
               absCents=quantiles(errors), signedDelay=quantiles([x["ms"] for x in ns if x["hit"]]),
               vel=quantiles([x["velocity"] for x in ns if x["hit"]]),
               setup={s["card"]:s["setup"] for s in takes}, takes=len(takes),
               issues=dict(sum((Counter(s["issues"]) for s in takes),Counter())))
    for key in ("open","swaps","ordered","reversals","noiseFP","idleFP","unresolved","censored","sameKey"):
        out[key] = total(key)
    for bound,name in enumerate(("optimistic","pessimistic")):
        out[name] = [sum(x["hit"] and x["beforeOff"] and x["bounds"][bound] <= ms for x in ns) for ms in DEADLINES]
    out["equalTake"] = {key:mean(float(metric(s)) for s in takes if metric(s) is not None)
                         for key,metric in METRICS.items() if any(metric(s) is not None for s in takes)}
    out["sensitivity"] = {key:sum(s["sensitivity"][key] for s in takes) for key in takes[0]["sensitivity"]}
    joint = [j for s in takes for j in s["joint"]]
    out["joint"] = dict(total=len(joint),**{k:sum(v[k] for v in joint) for k in
                         ("success","bassHit","bass30","bassStable","laterBassLate","uninterrupted","upper30")})
    out["jointByOrder"] = {}
    for order in sorted(set(str(j["order"]) for j in joint)):
        group = [j for j in joint if str(j["order"]) == order]
        out["jointByOrder"][order] = [sum(j["success"] for j in group),len(group)]
    gs = [g for s in takes for g in s["groups"]]
    out["groups"] = dict(total=len(gs),complete=sum(g["complete"] for g in gs))
    for k in ("30","50","80"):
        out["groups"][k] = [sum(bool(g[k]) for g in gs),sum(g[k] is not None for g in gs)]
    out["slices"] = {}
    for k in ns[0]["labels"] if ns else []:
        out["slices"][k] = {v:summary([n for n in ns if n["labels"][k] == v])
                            for v in sorted(set(n["labels"][k] for n in ns))}
    return out


METRICS = dict(by30=lambda s:div(s["by"][4],s["attacks"]),
               clean30=lambda s:div(s["clean"][4],s["attacks"]),
               by80=lambda s:div(s["by"][-1],s["attacks"]),
               fpMinute=lambda s:div(s["fp"]*RATE*60,s["frames"]),
               activeMinute=lambda s:div(s["activeFP"]*RATE*60,s["activeFrames"]),
               early=lambda s:div(s["early"],s["attacks"]),
               correct=lambda s:s["correct"])


def paired(primary, compare):
    """Paired bootstrap of equal-take means, within one session. Never pool repeats."""
    rng = np.random.default_rng(SEED)
    out = {}
    for name, f in METRICS.items():
        delta = {k:f(s)-f(compare[k]) for k,s in primary.items()
                 if f(s) is not None and f(compare[k]) is not None}
        if delta:
            a = np.array(list(delta.values()))
            b = rng.choice(a,(10000,len(a)),replace=True).mean(axis=1)
            out[name] = dict(mean=float(a.mean()),delta=delta,interval=np.percentile(b,[2.5,97.5]).tolist())
    return out


def audit(folder, card, ref, data, runner):
    vs, issues, setup = data
    log = (folder/(card+".txt")).read_text(errors="replace")
    lines = dict(l.split("=",1) for l in log.splitlines() if "=" in l)
    if not (lines["paced"].startswith("1 ") and int(lines["processed"]) == ref["frames"]):
        raise ValueError("Incomplete run")
    mg = runner == "mg3"
    good = (setup.get("(1, 0, 6)") == 8 and setup.get("(2, 0, 0)") == 48 and
            setup.get("(1, 0, 0)") == 2 and float(lines["power"]) == 0) if mg else not setup
    with (folder/(card+".csv")).open(newline="") as f:
        seq = [tuple(map(int,row[:8])) for row in csv.reader(f)]
    restarts = Counter(k for a,b,bus,t,ch,k,v,i in seq if t == 65535 and a > 256 and k in (120,121,123))
    # Inspect event gaps while there is a reference. A long interval is a
    # diagnostic flag only. It may be a tracking miss, silence or a held note.
    gaps = []
    t = np.array([s[0] for s in seq])
    for n in ref["notes"]:
        keep = t[(t >= n["on"]) & (t < n["off"])]
        d = np.diff(np.r_[n["on"],keep,n["off"]])
        if d.max() >= 2*RATE:
            gaps.append([n["id"],float(d.max()/RATE)])
    return dict(effect=lines["effect"], reportedLatency=int(lines["declaredLatency"]), power=float(lines["power"]),
                setupChecked=good, noStarts=not vs, resets=dict(restarts), gaps2s=gaps, eventCount=len(seq),
                lastSample=seq[-1][0] if seq else None,
                channels=sorted({v["ch"] for v in vs}), open=sum(until(v) >= 1<<60 for v in vs))


def compare_repeats(first, second, cards):
    out = {}
    for c in cards:
        def load(p):
            with (p/(c+".csv")).open(newline="") as f:
                seq = [tuple(r) for r in csv.reader(f)]
            return seq
        a,b = load(first),load(second)
        def stream(rows):
            return [r for r in rows if int(r[3]) in (0,1)]
        def onsets(rows):
            return [r[:6] for r in rows if int(r[3]) == 0]
        def bend(rows):
            return [r for r in rows if int(r[3]) == 65535 and int(r[5])==129]
        same_payload = len(a) == len(b) and all(x[2:] == y[2:] for x,y in zip(a,b))
        shifts = Counter(int(y[0])-int(x[0]) for x,y in zip(a,b) if x!=y) if same_payload else None
        out[c] = dict(all=a==b,noteEvents=stream(a)==stream(b),starts=onsets(a)==onsets(b),
                      bends=bend(a)==bend(b),changedRows=sum(x!=y for x,y in zip(a,b))+abs(len(a)-len(b)),
                      samePayload=same_payload, shiftSamples=shifts)
    return out


def failures(folder, refdir, manifest, take, ref):
    """Pointers to the actual immutable PCM, timing, label packet and event stream."""
    card = ref["card"]
    cases = {}
    def keep(tag, start, end, note, stage):
        cases.setdefault(tag,dict(reference=note,
            span=[max(0,start-RATE//5),min(ref["frames"],end+RATE//5)],firstSymptom=stage))
    for n in take["matched"]:
        for test,tag in [(not n["hit"],"miss"),(n["merged"],"merge"),(n["early"],"cut"),
                         (n["late"],"lateOff"),(n["hanging"],"hang"),(n["wrong"],"wrongFirst"),
                         (n["hit"] and n["ms"]>30,"late30"),(n["hit"] and n["outMs"]>100,"coverage")]:
            if test:
                keep(tag,n["on"],n["off"],n["id"],"delivered voice or timing, internal cause unassigned")
    for e in take["extras"]:
        for tag in ["extra",*e["tags"]]:
            keep(tag,e["on"],e["off"] or ref["frames"],e["seq"],"extra delivered On")
    for g in take["groups"]:
        if not g["complete"]:
            ns = [n for n in ref["notes"] if n.get("group")==g["group"]]
            keep("group",ns[0]["on"],max(n["off"] for n in ns),g["group"],"incomplete group")
    return dict(card=card,source=str(ROOT/"mono"/(card+".wav")),sourceHash=ref["source"],
                labels=str(refdir/(card+".json")),labelHash=sha(refdir/(card+".json")),
                capture=str(folder),captureHash=sha(folder/"run.json"),files=manifest["cards"][card],
                cases=cases)


def analyze(folders, refdir, cards, dest):
    dest.mkdir()
    references = {c:read(refdir/(c+".json")) for c in cards}
    out = dict(seed=SEED,draws=10000,deadlines=DEADLINES,cards=cards,runs={},repeats={},paired={})
    expected = {}
    by_plugin = defaultdict(list)
    main = {}
    for folder in folders:
        manifest = read(folder/"run.json")
        if "end" not in manifest or list(manifest["cards"]) != list(cards):
            raise ValueError("Incomplete capture or unexpected order")
        name = folder.name
        if name in out["runs"]:
            raise ValueError("Duplicate run name")
        runner = manifest["plugin"]
        by_plugin[runner].append(folder)
        meta = (manifest["binary"],manifest["preset"])
        if expected.setdefault(runner,meta) != meta or expected.setdefault("host",manifest["host"]) != manifest["host"]:
            raise ValueError("Comparison artifact changed")
        entry = out["runs"][name] = dict(plugin=runner,audit={},costs={})
        costs = []
        for c in cards:
            if expected.setdefault(c,manifest["cards"][c]["input"]) != manifest["cards"][c]["input"]:
                raise ValueError("Changed comparison PCM")
            costs.append(clock(folder/(c+".clock"),references[c]["frames"]))
        lengths = np.cumsum([0]+[t[-1,0] for t in costs[:-1]])
        for shift,t in zip(lengths,costs):
            t[:,0] += shift
        entry["costs"] = measure(np.concatenate(costs))
        del costs
        # Requested source offsets are u+1 for the two project builds. The
        # opaque comparator does not expose its evidence timestamp.
        for mode in (("scheduled","block") if runner=="mg3" else ("scheduled","block","requested")):
            takes, errors, bundles = {}, [], []
            root = dest/(name+"-"+mode)
            root.mkdir()
            for c, ref in references.items():
                data = decode(captured(folder,c,ref,mode))
                s = score(ref,data,collect_errors=errors)
                if s["starts"] != manifest["cards"][c]["starts"]:
                    raise ValueError("Dropped events")
                if mode=="scheduled":
                    entry["audit"][c] = audit(folder,c,ref,data,runner)
                    bundles.append(failures(folder,refdir,manifest,s,ref))
                s["sensitivity"] = {}
                for window,tol in [(50,50),(80,25)]:
                    # Reassociate from scratch to test matching sensitivity.
                    assignments = assign(ref["notes"],data[0],window,tol)
                    s["sensitivity"][f"tp{window}ms{tol}c"] = len(assignments)
                take_stats(s,ref)
                takes[c]=s
                write(root/(c+".json"),s)
            if mode == "scheduled":
                write(root/"failures.json",bundles)
            pooled = pool(list(takes.values()),errors)
            if any(c in takes for c in ("N03","N04","N05")):
                pooled["primaryPairs"] = primary_pairs(takes)
            entry[mode] = pooled
            if len(by_plugin[runner]) == 1 and mode=="scheduled":
                main[runner] = takes
            print(name,mode,pooled["attacks"],pooled["by"],pooled["clean"],"extra",pooled["fp"],
                  "active",pooled["activeFP"],"coverage",round(100*(pooled["correct"] or 0),1),flush=True)
    for name,runs in by_plugin.items():
        if len(runs)!=2:
            raise ValueError("Need exactly two passes per plugin")
        out["repeats"][name] = compare_repeats(*runs,cards)
    for name,v in main.items():
        if name != "p6" and "p6" in main:
            out["paired"]["p6-"+name] = paired(main["p6"],v)
            a,b = primary_pairs(main["p6"])["byCard"],primary_pairs(v)["byCard"]
            if a:
                for target in ("success","bassStable","upper30"):
                    delta={k:(s[target]-b[k][target])/s["total"] for k,s in a.items() if s["total"]}
                    if delta:
                        rng=np.random.default_rng(SEED)
                        values=np.asarray(list(delta.values()))
                        means=rng.choice(values,(10000,len(delta)),replace=True).mean(axis=1)
                        out["paired"]["p6-"+name]["primary-"+target]=dict(
                            mean=float(values.mean()),delta=delta,interval=np.percentile(means,[2.5,97.5]).tolist())
    write(dest/"report.json",out)
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("report")
    parser.add_argument("folders",nargs="+")
    args=parser.parse_args()
    if not args.report.isalnum():
        parser.error("Use a new alphanumeric run name")
    analyze([WORK/p for p in args.folders],WORK/"ref/development",DEV,WORK/args.report)
