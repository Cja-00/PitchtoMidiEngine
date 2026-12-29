"""Build the six references *between* phase6_final lock and seal.

Input is untrimmed DI plus a private, manual cue sheet under the same embargo.
The cue sheet contains no detector output. All cue hints in ms. Onsets and
exclusive releases in the packets are integer source samples. The pitch analysis
is offline and can use future data. It is never imported by the live engine.
"""
import argparse
import numpy as np

import phase6_seal as gate
from phase6_reference import MS, Packet, pitch_track, pluck
from session_b import sha

CUES = gate.TRIAL / "review" / "di-cues.json"
CUE_HASH = "83bbddd7db4b17dac8e83e88784a4dae3ed100193e251d659a39a0ea1664b038"


def attack(x, hint, *, first=False, common=False, dark=None, spread=7):
    """Leading attributable energy from rest or bright edge in a mixture."""
    t = pluck(x, hint)
    on, lo, hi = t, t-spread*MS, t+spread*MS
    if first:
        a = (hint-100)*MS
        y = x[a:(hint+16)*MS].astype(float).reshape(-1, MS)
        p = np.mean(y*y, axis=1)

        def crossing(db):
            ix = np.flatnonzero(p > 10**(db/10))
            return min(t, a+int(ix[0])*MS) if len(ix) else t

        on = crossing(-40)
        lo = min(on, crossing(-43))-3*MS
        hi = max(t+2*MS, crossing(-37))
    if common:
        # One coarse boundary and broad bounds for a common two-string gesture.
        lo, hi = min(lo, (hint-20)*MS), max(hi, (hint+20)*MS)
    if dark:
        lo = min(lo, (dark-4)*MS)
    return dict(on=on, lo=lo, hi=hi, transient=t)


def end(ms, kind, spread=60, low=None, high=None):
    return dict(off=ms*MS, end_type=kind, off_lo=(ms-spread if low is None else low)*MS,
                off_hi=(ms+spread if high is None else high)*MS)


def repeat(next_attack, lead=0, radius=38):
    t = next_attack["on"]
    return dict(off=t-lead*MS, off_lo=t-radius*MS, off_hi=t+5*MS, end_type="re-pick")


def contour(x, note, isolated=None):
    """Use independent partial checks. A shared partial cannot identify a voice.

    The 2nd or 4th line over the bass is a *proxy* for pitch after a reviewed
    attack. Mask disagreements, weak peaks and unsupported tails, including
    any line outside the reviewed interval of confidence for a mixed fade.
    """
    key = note["key"]
    role = note["role"]
    on, off = note["on"], note["off"]

    def follow(h=1, window=95, reach=.48):
        return pitch_track(x, on, off, key, window=window, reach=reach, partial=h)

    if role == "bass":
        return follow(window=140)
    if role == "bend":
        a, b = follow(2, 75, 2.6), follow(1, 90, 2.6)
        return [[t, p if p is not None and p >= key-.5 and q is not None and abs(p-q) <= .21 else None]
                for (t, p), (_, q) in zip(a, b, strict=True)]
    if note["style"] == "closing-line":
        # The E3 fundamental is weak. Its second and third partials agree
        # on a sharp pitch, including after the louder phrase has decayed.
        a, b = follow(2, 65), follow(3, 65)
        return [[t, p if p is not None and q is not None and abs(p-q) <= .2 else None]
                for (t, p), (_, q) in zip(a, b, strict=True)]
    if role != "upper":
        return follow()
    a, b = follow(4 if key == 48 else 3), follow(2)
    c = follow()
    samples = []
    for (t, p), (_, q), (_, r) in zip(a, b, c, strict=True):
        if isolated is not None and t >= isolated+80*MS:
            value = r if r is not None else q
        elif note["endType"] == "decay-unclear" and t > note["offLo"]:
            value = None
        else:
            value = p if p is not None and q is not None and abs(p-q) <= .22 else None
        samples.append([t, value])
    return samples


def add(packet, key, style, role, attack, finish, *, isolated=None, **fields):
    n = packet.add(key, style=style, role=role, **attack, **finish, **fields)
    n["curve"] = contour(packet.x, n, isolated)
    return n


def pairs(p, c):
    key = 48 if p.doc["card"] == "N03" else 55
    for j, (bt, ut, be, ue) in enumerate(c["pairs"]):
        style = "mute-upper" if j < 3 else "mute-bass"
        group = f"pair-{j+1:02}"
        add(p, 36, style, "bass", attack(p.x, bt, first=True),
            end(be, "damped" if j < 3 else "mute", 125 if j < 3 else 60), group=group)
        finish = end(ue, "mute", 75)
        if j >= 3:
            low, high = c["upperRanges"][j-3]
            finish = end(ue, "fade", low=low, high=high)
        add(p, key, style, "upper", attack(p.x, ut), finish, group=group, order="bass-first",
            level="quiet-intent", isolated=be*MS, comment="Audible fade, endpoint approximate." if j >= 3 else "")


def rolls(p, c):
    for j, ((bt, ut), be, ue, early, dark) in enumerate(zip(
            c["tips"], c["bassEnds"], c["upperEnds"], c["upperLo"], c["dark"], strict=True)):
        key = 48 if j < 9 else 55
        order = "together" if bt == ut else "bass-first" if bt < ut else "upper-first"
        group = f"roll-{j+1:02}"
        a = attack(p.x, bt, first=bt <= ut, common=bt == ut, dark=dark if bt > ut else None)
        b = attack(p.x, ut, first=ut <= bt, common=bt == ut, dark=dark if ut > bt else None)
        if j in (6, 7):
            a["hi"] = (bt+(58 if j == 6 else 36))*MS
        # Late upper-first rolls have a low displacement before a second
        # edge. Keep it as an alternative onset, not a second command.
        if j in (16, 17):
            a["on"] = dark*MS
        confidence = "order" if bt == ut or j in (6, 7, 16, 17) else "clear"
        add(p, 36, order, "bass", a, end(be, "damped", 165), group=group, confidence=confidence)
        # Decaying upper h4 (C3) or h3 (G3) on a 128 ms Hann, 5 ms hop.
        # Last -45 / -60 dB peaks after 150 ms averaging give the early
        # and central cues. The bass stop bounds unresolved lower lines.
        if j == 7:
            stop = end(ue, "mute", 90)
            comment = "Abrupt loss of the upper series."
        else:
            stop = end(ue, "decay-unclear", low=early, high=be+100)
            comment = "Independent decay unclear in the shared series. Last high partial proxy."
        add(p, key, order, "upper", b, stop, order=order, level="paired", group=group,
            confidence=confidence, comment=comment)


def repeated(p, c):
    changes = []
    for j, (bt, be, tips, ue, line, last) in enumerate(c["phrases"]):
        style = f"repeat-{j+1}"
        add(p, 36, style, "bass", attack(p.x, bt, first=True), end(be, "damped", 110), group=style)
        strikes = [attack(p.x, t) for t in tips]
        changes.extend((strikes[0]["on"], be*MS, line[0]*MS))
        for k, a in enumerate(strikes):
            finish = repeat(strikes[k+1], 12) if k < 3 else end(ue, "damped", 70)
            add(p, 55, style, "upper", a, finish, isolated=be*MS, group=style,
                order="bass-first", level="repeated", pick=k+1)
        line_attacks = [attack(p.x, t, spread=12) for t in line]
        # End of the bass exercise. Weak remnants would make a full-band
        # crossing an unreliable onset cue for the close.
        # Short-window h2 shows an earlier glide into F3 and sometimes
        # E3. Keep the pick as the centre and include the earlier motion.
        for a, span in zip(line_attacks, ((33, 32, 60, 14), (36, 19, 40, 45),
                                         (35, 26, 48, 12))[j], strict=True):
            a["lo"] = a["on"]-span*MS
        for k, (key, a) in enumerate(zip((57, 55, 53, 52), line_attacks, strict=True)):
            if k == 3:
                finish = end(last, "damped", 70)
            else:
                t = line_attacks[k+1]["on"]
                finish = dict(off=t-20*MS, off_lo=t-68*MS, off_hi=t+22*MS, end_type="transition")
            add(p, key, "closing-line", "solo", a, finish, group=f"close-{j+1}",
                confidence="transition" if k == 2 or (k == 3 and j == 1) else "clear")
    tip, stop = c["restart"]
    add(p, 36, "restart", "bass", attack(p.x, tip, first=True), end(stop, "mute", 90),
        confidence="intent", comment="Extra isolated full low attack between groups two and three.")
    p.doc["changes"] = sorted(changes)


def bends(p, c):
    for j, (dt, bt, de, be) in enumerate(c["bends"]):
        name = f"bend-{j+1}"
        add(p, 50, "neighbour", "still", attack(p.x, dt, first=True), end(de, "damped", 90),
            group=name, comment="Loss of the low series. Some second harmonic continues.")
        add(p, 59, "bend", "bend", attack(p.x, bt, dark=bt-43 if j == 0 else None),
            end(be, "damped", 55), group=name)


def bass_repicks(p, c):
    for j, (row, be, ue, low) in enumerate(zip(
            c["tips"], c["bassEnd"], c["upperEnd"], c["lowerBound"], strict=True)):
        key = 48 if j < 12 else 55
        kind = ("ring", "mute-upper", "mute-bass", "repick-upper")[j%12//3]
        name = f"repick-{j+1:02}"
        a, b, r = attack(p.x, row[0], first=True), attack(p.x, row[1]), attack(p.x, row[2], spread=12)
        add(p, 36, kind, "bass", a, repeat(r, radius=65), group=name, pick=1,
            confidence="contact" if a["hi"]-a["lo"] > 65*MS else "clear")
        add(p, 36, kind, "bass", r, end(be, "mute" if kind == "mute-bass" else "damped",
                                      70 if kind == "mute-bass" else 190), group=name, pick=2)
        last = end(ue, "decay-unclear" if kind in ("ring", "repick-upper") else "mute",
                   low=low, high=ue+(200 if kind != "mute-upper" else 150))
        if kind == "repick-upper":
            second = attack(p.x, row[3], spread=13)
            add(p, key, kind, "upper", second, last, group=name, pick=2, level="re-picked", order="bass-first")
            last = repeat(second, radius=68)
        add(p, key, kind, "upper", b, last, group=name, pick=1, level="quiet-intent",
            order="bass-first", isolated=be*MS)


def review(card, cues):
    packet = Packet(card, gate.annotation(card), "reserve")
    if card.startswith("N"):
        packet.doc["decay"] = "natural"
    packet.doc["cueHash"] = CUE_HASH
    for row in cues["marks"]:
        packet.mark(*row)
    {"N03": pairs, "N04": pairs, "N05": rolls, "N07": repeated,
     "B01": bends, "R01": bass_repicks}[card](packet, cues)
    notes = packet.doc["notes"]
    notes.sort(key=lambda n: n["on"])
    for i, n in enumerate(notes):
        if any(n["key"] == other["key"] and other["on"] < n["off"] for other in notes[i+1:]):
            raise ValueError("Overlapping labels for one string")
    for m in packet.doc["observations"]:
        if not 0 <= m["start"] < m["end"] <= len(packet.x):
            raise ValueError("Invalid observation")
    return packet


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Review counts and timing without writing any packet")
    args = ap.parse_args()
    if sha(CUES) != CUE_HASH or any(gate.REF.iterdir()):
        raise ValueError("Expected the private DI sheet and an empty reserve reference folder")
    cues = gate.load(CUES)
    if set(cues) != set(gate.CARDS):
        raise ValueError("Missing reference material")
    for card in gate.CARDS:
        packet = review(card, cues[card])
        if args.check:
            notes = packet.doc["notes"]
            print(card, len(notes), "notes", len(packet.doc["observations"]), "observations",
                  "short curves", [n["id"] for n in notes if sum(q is not None for _, q in n["curve"]) < 5],
                  "wide starts", [(n["id"], (n["hi"]-n["lo"])/MS) for n in notes if n["hi"]-n["lo"] > 65*MS],
                  "pitch outliers", [(n["id"], n["initial"]) for n in notes if abs(n["key"]-n["initial"]) > .2])
            if card == "B01":
                for n in notes:
                    pitches = [q for _, q in n["curve"] if q is not None]
                    print(n["key"], n["initial"], len(pitches), np.round(np.percentile(pitches, [0, 10, 90, 100]), 3))
        else:
            packet.finish(gate.REF)


if __name__ == "__main__":
    main()
