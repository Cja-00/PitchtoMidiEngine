"""Package the scored first passes for private, offline inspection.

Read only completed score packets and their reference labels. No audio, device
loading, new assignment or replay. The HTML is self-contained and stays in an
ignored output folder. The development and same-session reserve are separate.
"""
import argparse
import json
from pathlib import Path
import re

from phase6_capture import DEV, WORK, read, sha
from phase6_score import DEADLINES, summary, validate

ARMS = ("p6", "v01", "mg3")
LABELS = {
    "P05": "Sustainer", "P02": "Cmaj7", "P01": "Scale", "P03": "String skipping",
    "P04": "Whole-tone riff", "N01": "Low C", "N02": "Single uppers",
    "N06": "Harmonic and open string", "Z01": "Noise and stops",
    "N03": "C2 with C3", "N04": "C2 with G3", "N05": "Paired attacks",
    "N07": "Repeated G3 and closing lines", "B01": "Independent bends",
    "R01": "Bass re-picks"
}
TEMPLATE = Path(__file__).with_name("phase6-review.html")
REF_FIELDS = ("id", "key", "initial", "lo", "on", "hi", "transient", "offLo", "off", "offHi",
              "style", "role", "endType", "confidence", "comment", "order", "pick")
EVENT_FIELDS = ("d", "actualOff", "wrong", "merged", "early", "late", "hanging", "release", "ch",
                "velocity", "voice", "rawKey", "initial", "inTune", "bound", "presence", "outMs",
                "initialError", "bendRms", "halfLag", "returnBias", "peakError", "seq")
SCORES = ("attacks", "by", "clean", "fn", "fp", "activeFP", "early", "late", "hanging", "valid", "correct")


def keep(item, fields):
    return {k: item[k] for k in fields if item.get(k) is not None and item[k] is not False and item[k] != ""}


def row(ref, scores):
    validate(ref)
    notes = [keep(n, REF_FIELDS) for n in ref["notes"]]
    result = dict(label=LABELS[ref["card"]], notes=notes, extra={}, totals={})
    for arm in ARMS:
        score = scores[arm]
        if score["card"] != ref["card"] or score["frames"] != ref["frames"]:
            raise ValueError("Mismatched source")
        matched, extras = score["matched"], score["extras"]
        check = summary(matched, extras)
        if keep(check, SCORES) != keep(score, SCORES) or check["tp"]+check["fp"] != score["starts"]:
            raise ValueError("Wrong comparison totals")
        result["totals"][arm] = keep(check, SCORES)
        result["extra"][arm] = [{**keep(e, ("on", "off", "seq", "tags", "active", "noise")),
                                 "pitch": round(e["pitch"], 4)} for e in extras]
        for n, event in zip(notes, matched, strict=True):
            if any(n[k] != event[k] for k in ("id", "key", "on", "off")):
                raise ValueError("Bad note association")
            if event["hit"] != (event.get("d") is not None):
                raise ValueError("Missing delivery time")
            if "valid" in n and n["valid"] != event["valid"]:
                raise ValueError("Inconsistent pitch mask")
            n["valid"] = event["valid"]
            if event["hit"] and (event["ms"] != (event["d"]-n["on"])/48 or
                                 event["beforeOff"] != (event["d"] < n["offHi"])):
                raise ValueError("Wrong delivery clock")
            n[arm] = keep(event, EVENT_FIELDS)
    return result


def load_report(directory, refs, cards):
    report = read(directory/"report.json")
    if tuple(report["cards"]) != tuple(cards) or list(DEADLINES) != report["deadlines"]:
        raise ValueError("Unexpected comparison or deadline set")
    first = {}
    for name, run in report["runs"].items():
        first.setdefault(run["plugin"], name)
    if set(first) != set(ARMS):
        raise ValueError("Need a report containing all three arms")
    result = {}
    for card in cards:
        ref = read(refs/(card+".json"))
        if ref["card"] != card or (card in DEV) != (ref["split"] == "development"):
            raise ValueError("Wrong reference split")
        scores = {a: read(directory/(first[a]+"-scheduled")/(card+".json")) for a in ARMS}
        result[card] = row(ref, scores)
    for arm, name in first.items():
        expected = report["runs"][name]["scheduled"]
        totals = [r["totals"][arm] for r in result.values()]
        for k in ("attacks", "fn", "fp", "activeFP", "early", "late", "hanging", "valid"):
            if sum(t[k] for t in totals) != expected[k]:
                raise ValueError("Bad aggregate "+k)
        for k in ("by", "clean"):
            if [sum(t[k][j] for t in totals) for j in range(len(DEADLINES))] != expected[k]:
                raise ValueError("Bad deadlines")
    return dict(cards=result, digest=sha(directory/"report.json"))


def data(development_only=False):
    groups = {"Development": load_report(WORK/"BuiltReport", WORK/"ref/development", DEV)}
    if not development_only:
        from phase6_final import gate, verify
        verify()
        done = gate.load(gate.TRIAL/"completed.json")
        if done["missing"] or len(done["reports"]) != 1:
            raise ValueError("Incomplete comparison. Inspect the run-specific receipts first.")
        part = next(iter(done["reports"]))
        groups["Same-session reserve"] = load_report(gate.TRIAL/part/"report", gate.REF, gate.CARDS)
    return dict(groups=groups, deadlines=list(DEADLINES), arms=ARMS)


def render(content):
    source = TEMPLATE.read_text(encoding="utf8")
    slot = "<!--PHASE6_JSON-->"
    if source.count(slot) != 1:
        raise ValueError("Need one data slot")
    packed = json.dumps(content, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return source.replace(slot, packed.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", nargs="?", default="p6-review")
    parser.add_argument("--development-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"p6-[a-zA-Z0-9-]+", args.name):
        parser.error("Choose a fresh p6- folder name")
    content = data(args.development_only)
    page = render(content)
    folder = WORK.parent / args.name
    folder.mkdir()
    path = folder/"index.html"
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(page)
    print(path.resolve(), path.stat().st_size, sha(path))


if __name__ == "__main__":
    main()
