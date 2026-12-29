"""Estimate the effect of block size on *existing* development Note Ons.

No detector, synth, recordings, device or reserve access. For the two
transparent trackers only, hold requested offsets fixed, assume a positive
service time shorter than one block and charge the next output boundary.
This estimates the scheduling effect alone, not performance on a new PC.
"""
from collections import Counter
import json

from phase6_capture import DEV, WORK, read
from phase6_score import DEADLINES, MS, assign


def earliest(end, width):
    """First full boundary strictly after an input block, including a short tail."""
    if end <= 0 or width <= 0:
        raise ValueError("Expected positive block end and width")
    return (end//width+1)*width


def ons(result):
    rows = [(m["seq"], m["d"], m["initial"]) for m in result["matched"] if m["hit"]]
    rows.extend((e["seq"], e["on"], e["pitch"]) for e in result["extras"])
    if len(rows) != result["starts"] or len({k for k, _, _ in rows}) != len(rows):
        raise ValueError("Missing or duplicate sender row")
    return sorted(rows)


def slips(block, scheduled):
    delay = Counter()
    for (k, end, x), (j, actual, y) in zip(ons(block), ons(scheduled), strict=True):
        excess = actual-earliest(end, 64)
        if k != j or x != y or excess < 0 or excess % 64:
            raise ValueError("Inconsistent sender row or time")
        delay[excess//64] += 1
    return delay


def curve(ref, starts, width=None):
    voices = []
    for _, sample, pitch in starts:
        if width is not None:
            if not 0 <= sample < ref["frames"]:
                raise ValueError("Offset outside take")
            end = min(ref["frames"], (sample//width+1)*width)
            sample = earliest(end, width)
        voices.append(dict(on=sample, initial=pitch))
    notes = ref["notes"]
    pairs = assign(notes, voices, 80, 50)
    return [sum(voices[j]["on"] <= notes[i]["on"]+ms*MS
                and voices[j]["on"] < notes[i]["offHi"] for i, j in pairs.items())
            for ms in DEADLINES]


def main():
    folder = WORK/"BuiltReport"
    refs = {c: read(WORK/"ref/development"/(c+".json")) for c in DEV}
    if any(r["split"] != "development" or r["card"] != c or r["rate"] != 48000
           for c, r in refs.items()):
        raise ValueError("Expected the nine 48 kHz development packets")
    output = dict(attacks=sum(len(r["notes"]) for r in refs.values()),
                  deadlines=DEADLINES, extraBlocks={}, projected={})
    for run in ("1p6", "2p6", "2v01", "3v01", "1mg3", "4mg3"):
        lags = Counter()
        for c, ref in refs.items():
            def get(mode):
                row = read(folder/(run+"-"+mode)/(c+".json"))
                if row["card"] != c or row["frames"] != ref["frames"]:
                    raise ValueError("Changed take")
                return row
            scheduled = get("scheduled")
            block = get("block")
            lags.update(slips(block, scheduled))
            if run not in ("1p6", "2v01"):
                continue
            requested = get("requested")
            starts = ons(requested)
            expected = [(k, min(ref["frames"], (t//64+1)*64), x) for k,t,x in starts]
            if expected != ons(block) or curve(ref, starts) != requested["by"]:
                raise ValueError("Changed request or onset comparison")
            for width in (32, 64, 128, 256):
                counts = curve(ref, starts, width)
                if width == 64 and counts != scheduled["by"]:
                    raise ValueError("The ideal 64 schedule differs from the recorded first pass")
                bucket = output["projected"].setdefault(run, {}).setdefault(width, Counter())
                bucket.update(dict(zip(DEADLINES, counts, strict=True)))
        output["extraBlocks"][run] = lags
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
