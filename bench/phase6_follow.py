"""Secondary diagnostics on completed event reports only.

No reading audio, matching, replay or tuning. An ID's Off is exclusive. Test
lifetime here and use the original pitch-grid reports separately for tuning.
Use only the first pass of each arm, including every missing intended attack.
"""
import argparse
from collections import Counter
from pathlib import Path
import re
from statistics import median

from phase6_capture import WORK, sha, write
from phase6_score import MS, DEADLINES, quantiles
from phase6_view import ARMS, data


def active(event, t):
    return ("d" in event and event["d"] <= t and
            ("actualOff" not in event or event["actualOff"] > t))


def entered(n, arm, ms):
    event=n[arm]
    return ("d" in event and event["d"] < n["offHi"] and event["d"] <= n["on"]+ms*MS)


def deliveries(ns, arm):
    events=[n[arm] for n in ns]
    errors=[e["release"] for e in events if "release" in e]
    return dict(n=len(ns), by=[sum(entered(n,arm,t) for n in ns) for t in DEADLINES],
                clean=[sum(entered(n,arm,t) and not n[arm].get("wrong") for n in ns) for t in DEADLINES],
                merged=sum(bool(e.get("merged")) for e in events),
                delay=quantiles([max(0,(n[arm]["d"]-n["on"])/MS) for n in ns if "d" in n[arm]]),
                releases=len(errors), error=quantiles(errors),
                early=sum(bool(e.get("early")) for e in events),
                late=sum(bool(e.get("late")) for e in events),
                hanging=sum(bool(e.get("hanging")) for e in events))


def neighbours(notes, arm, when, held, after=30):
    """At each change, did the other original ID survive the next 30 ms?"""
    pairs=[]
    for new in notes:
        if not when(new):
            continue
        t=new["on"]
        for old in notes:
            if not (held(old,new) and old["on"] < t < t+after*MS < old["off"]):
                continue
            v=old[arm]
            prior=active(v,t-1)
            kept=prior and active(v,t+after*MS)
            timely=entered(new,arm,after)
            separate=kept and timely and new[arm]["ch"]!=v["ch"]
            pairs.append(dict(new=new["id"],old=old["id"],prior=prior,kept=kept,
                              timely=timely,separate=separate))
    return dict(pairs=len(pairs), **{k:sum(p[k] for p in pairs) for k in
        ("prior","kept","timely","separate")}, changes=pairs)


def longest_silence(a,b,spans):
    """Longest silent subinterval of [a,b) counting all reported notes."""
    cursor=a
    longest=0
    for start,end in sorted(spans):
        if start>=b:
            break
        if end<=cursor or end<=start:
            continue
        longest=max(longest,start-cursor)
        cursor=max(cursor,end)
    return max(longest,b-cursor)


def rests(take, arm):
    notes=take["notes"]
    spans=[(n[arm]["d"],n[arm].get("actualOff",1<<60)) for n in notes if "d" in n[arm]]
    spans.extend((e["on"],e.get("off",1<<60)) for e in take["extra"][arm])
    inside=[]
    between=[]
    for x,y in zip(notes,notes[1:]):
        a,b=x["off"],y["on"]
        if b<=a:
            continue
        row=dict(after=x["id"],ms=(b-a)/MS,silence=longest_silence(a,b,spans)/MS)
        (inside if x["style"]==y["style"] else between).append(row)
    bigger=[r["silence"] for r in inside if r["ms"]>=60]
    return dict(gaps=len(inside),medianMs=median(r["ms"] for r in inside),
                filled=sum(r["silence"]==0 for r in inside),silence=median(r["silence"] for r in inside),
                wider=len(bigger),widerSilence=median(bigger) if bigger else None,
                between=between,within=inside)


def mutes(ns,arm):
    """First deliberate mute, including both orderings in the same view."""
    pairs=[]
    for cut in ns:
        if cut["endType"]!="mute" or cut["style"] not in ("mute-bass","mute-upper"):
            continue
        v=cut[arm]
        t=cut["off"]
        for other in ns:
            if other["role"]==cut["role"] or not other["on"]<t<t+100*MS<other["off"]:
                continue
            h=other[arm]
            prior=active(h,t-1)
            kept=prior and active(h,t+100*MS)
            off=v.get("actualOff")
            ontime=off is not None and cut["offLo"]-20*MS<=off<=cut["offHi"]+50*MS
            pairs.append(dict(cut=cut["id"],order=cut["style"],other=other["id"],
                              prior=prior,kept=kept,mute=ontime,both=kept and ontime))
    def tally(items):
        return dict(n=len(items),**{k:sum(x[k] for x in items) for k in ("prior","kept","mute","both")})
    return dict(examples=pairs,**{mode:tally([x for x in pairs if x["order"]==mode])
                                   for mode in ("mute-upper","mute-bass")})


def analyze(cards,arm):
    out={}
    for card,take in cards.items():
        ns=take["notes"]
        info=out[card]=dict(byRole={},extraTags=dict(Counter(t for e in take["extra"][arm] for t in e.get("tags",[]))))
        roles=sorted({(n.get("role","all"),n.get("pick",0)) for n in ns})
        for role,pick in roles:
            rows=[n for n in ns if n.get("role","all")==role and n.get("pick",0)==pick]
            info["byRole"][f"{role}-{pick}"]=deliveries(rows,arm)
        if card=="P03":
            info["changes"]=neighbours(ns,arm,lambda n:True,lambda a,b:a["role"]!=b["role"])
        if card=="P04":
            info["rests"]=rests(take,arm)
        if card in ("N03","N04","R01"):
            info["mutes"]=mutes(ns,arm)
        if card=="R01":
            info["changes"]=neighbours(ns,arm,lambda n:n.get("pick")==2 and n["role"]=="bass",
                                       lambda a,b:a["role"]=="upper" and a["pick"]==1)
        if card=="N07":
            info["changes"]=neighbours(ns,arm,lambda n:n["role"]=="upper",lambda a,b:a["role"]=="bass")
            info["allUpper"]=deliveries([n for n in ns if n["role"]=="upper"],arm)
    return out


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--development-only",action="store_true")
    opts=ap.parse_args()
    if not re.fullmatch("[A-Za-z0-9]+",opts.name):
        ap.error("Choose a fresh alphanumeric output name")
    inputs=data(opts.development_only)
    result=dict(source=sha(Path(__file__)),deadlines=DEADLINES,groups={})
    for label,group in inputs["groups"].items():
        runs={arm:analyze(group["cards"],arm) for arm in ARMS}
        result["groups"][label]=dict(origin=group["digest"],runs=runs)
        for arm,cards in runs.items():
            for c,r in cards.items():
                if "changes" in r:
                    print(arm,c,{k:v for k,v in r["changes"].items() if k!="changes"})
                if "rests" in r:
                    print(arm,c,{k:v for k,v in r["rests"].items() if k!="within"})
                if "mutes" in r:
                    print(arm,c,{k:v for k,v in r["mutes"].items() if k!="examples"})
    dest=WORK/opts.name
    dest.mkdir()
    write(dest/"report.json",result)


if __name__=="__main__":
    main()
