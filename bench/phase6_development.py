"""Reviewed Session B development cues. All timings local to each untrimmed mono file.

No comparison output is opened here. The lists follow DI transients and their
harmonic ladders, including deviations from nominal cards. Never import this
file in an engine or host. Render labels once and hash the resulting packets.
"""
import json
import numpy as np
from session_b import ROOT, RATE, load_card
from phase6_reference import OUT, MS, Packet, hz, pluck, strikes

# Pick release (bright transient), last sustained region, and endpoint spread,
# all in ms. Fading tails reflect a review interval, not an exact musical Off.
ISOLATED = {
    "N01": [
        (4424, 15780, 50), (19198, 31910, 60), (33311, 45720, 90),
        (46280, 61220, 100), (63657, 76770, 70), (78745, 89840, 60),
        (93108, 104230, 60), (105880, 117000, 90), (119357, 133700, 510),
        (134261, 148120, 100), (149792, 161550, 130), (162402, 174830, 180),
        (177651, 188960, 120), (191041, 203860, 100), (207228, 220020, 140)],
    "N02": [
        (3194, 13360, 240), (16338, 23720, 250), (28100, 37230, 170),
        (38593, 47240, 320), (48769, 57490, 190), (59418, 69070, 260),
        (73480, 83820, 100), (86660, 96420, 170), (98056, 109090, 140),
        (110908, 118970, 230), (120963, 131150, 140), (133214, 142000, 260)],
    "N06": [
        (5619, 19030, 120), (20690, 32160, 160), (37006, 49810, 80),
        (51253, 63650, 140), (65646, 78770, 90), (80001, None, 0)],
    "P05": [(4291, 21510, 85), (23369, 43070, 85), (45105, 61149, 25)]
}


def single(card, x, packet):
    mapping = json.loads((ROOT/"map.json").read_text())[card]
    if mapping["sha256"] != packet.doc["source"]:
        raise ValueError("Mismatched acoustic navigation")
    for m, (tip, end, spread) in zip(mapping["attacks"], ISOLATED[card], strict=True):
        t = pluck(x, tip)
        r = min(int(m["sample"]), t)
        off = end*MS if end else len(x)
        if abs(t-r) > 85*MS:
            raise ValueError("Review attack")
        style = "sustainer" if card == "P05" else "harmonic" if card == "N06" and m["key"] == 48 else "natural"
        packet.add(m["key"], r, off, style, lo=min(m["lower"], r)-3*MS, hi=max(t+2*MS, m["upper"]),
                   off_lo=off-spread*MS, off_hi=off+spread*MS, transient=t, curve=True,
                   end_type="mute" if card == "P05" else "natural", role="solo",
                   comment="Attributable DI crossing through main pluck. Tail limited by recording." if not end else
                           "Attributable DI crossing through main pluck. Last voiced interval before damping.")
    if card == "N01":
        packet.mark(45720, 46221, "Residual C2 separates two picks in one coarse energy region.", 36)
        packet.mark(129300, 134225, "Weak ringing past the navigation threshold. Exact end unclear.", 36)
    if card == "N06":
        packet.mark(78800, 79977, "Residual upper ringing. End of last open note truncated.")
    if card == "P05":
        packet.mark(980, 1220, "Short disturbance without the sustained pitch.")
        packet.mark(59920, 60020, "Brief brightness change on held E4. No clear second attack.", 64)


def noise(x, packet):
    # Scrapes can sustain short real pitches. These remain non-command sound.
    for a, b in [(3900, 5600), (8400, 12800), (16000, 17600),
                 (51850, 53600), (55700, 59500), (61700, 66000),
                 (98500, 100600), (104700, 109000), (110400, 115150)]:
        packet.mark(a, b, "Clicks, scrape or sympathetic ring. Intent inferred from repeated card order.")
    for i, (tip, end) in enumerate([(23910, 24940), (29395, 49700), (69406, 69815),
                                    (73233, 95150), (120810, 121390), (124269, None)]):
        t = pluck(x, tip)
        # Reviewed single-note exercise. Approximate initial energy and later bright pick.
        r = min(t, [23890, 29360, 69380, 73210, 120780, 124260][i]*MS)
        off = end*MS if end else len(x)
        spread = (50 if i % 2 == 0 else 500)*MS if end else 0
        packet.add(50, r, off, "stop" if i % 2 == 0 else "tail", transient=t, lo=r-5*MS, hi=t+4*MS,
                   off_lo=off-spread, off_hi=off+spread, role="solo", curve=True,
                   end_type="fade" if i % 2 else "mute")


def chords(x, packet):
    # The first four gestures resolve into separate picks, each C3 G3 E4 B4.
    # Within the last two common attacks the exact ordering is uncertain.
    rows = [
        ("arpeggio", [4547,4962,5425,5926], [12330,12280,12200,12190], 4510),
        ("arpeggio", [14057,14465,14884,15273], [20420,20380,20220,20280], 13980),
        ("roll", [21829,21869,21906,21967], [28190,28170,27860,27880], 21790),
        ("roll", [29681,29724,29764,29813], [35100,35060,34850,34860], 29620),
        ("together", [36935,36936,36940,36940], [42660,42620,42660,42640], 36925),
        ("together", [43912,43909,43905,43906], [48260,48250,48230,48230], 43897)]
    for j, (style, tips, ends, lead) in enumerate(rows):
        for k, (key, tip, end) in enumerate(zip([48,55,64,71], tips, ends, strict=True)):
            common = style == "together"
            t = tip*MS if common else pluck(x, tip, 6)
            r = lead*MS if k == 0 and not common else t
            lo = lead*MS if common else r-(6 if k else 4)*MS
            hi = (max(tips)+10)*MS if common else t+5*MS
            weak = k == 3 and j in (0, 2, 4)
            packet.add(key, r, end*MS, style, lo=lo, hi=hi, transient=t,
                       off_lo=(end-(170 if not weak else 2450 if j == 0 else 3000 if j == 4 else 850))*MS,
                       off_hi=(end+140)*MS, end_type="decay-unclear" if weak else "damped",
                       curve=True, group=f"chord-{j+1}", confidence="order" if common else "clear",
                       comment="High B tail falls close to the floor before group damping." if weak else "")
    packet.mark(36390, 36800, "Preparation noise, no full harmonic stack.")
    packet.mark(43495, 43880, "Preparation noise, no full harmonic stack.")


# Manually localized from the bright transient and the new stable series.
# Scientific MIDI numbers, including sounds outside the suggested scale/riff.
UP = [41,43,45,47,48,50,52,53,55,57,59,60,62,64,65,67,69,71,72,74,76,77,79,81]
SCALES = [
    ("slow", [1573,2288,2970,4284,4997,5632,6233,6897,7549,8197,8790,9467,
              10047,10632,11219,11888,12481,13071,13678,14271,14877,15487,16047,16688], UP, 18330),
    ("restart", [20358], [41], 20520),
    ("return", [22421,22671,22939,23128,23480,23769,24020,24265,24520,24779,25046,25196,
                25813,26037,26308,26528,26794,27046,27298,27583,27834,28099,28355,
                28604,28862,29111,29386,29616,29882,30133,30404,30665,30907,31153,
                31411,31667,31917,32142,32406,32669,32917,33139,33426,33666,33908,34149],
     UP[:12]+UP[13:]+UP[-2::-1], 35855),
    ("fast", [38319,38440,38761,38995,39207,39435,39661,39846,40077,40298,40508,40720,
              40923,41119,41335,41533,41733,41921,42134,42333,42567,42766,42971,43188],
     UP[:7]+[54,55,57,58]+UP[11:], 44500)]
RIFF = [44,52,58,46,54,60,52,60,66,54,62,68,60,68,70,62,70,72,71,70,68,60,68,62,54,62,56,48,47,46]
RIFFS = [
    ("riff1", [6562,6804,7037,7276,7501,7778,7982,8246,8464,8725,8960,9199,9441,9681,9904,
               10162,10425,10643,10875,11108,11331,11582,11811,12034,12266,12509,12752,12981,13235,13509], RIFF, 16360),
    ("riff2", [19195,19441,19658,19912,20130,20385,20619,20862,21074,21322,21578,21800,22029,22298,22523,
               22764,23001,23236,23466,23696,23917,24162,24387,24628,24845,25080,25330,25545,25792,26053], RIFF, 28880),
    ("riff3", [31637,31885,32112,32353,32559,32808,33027,33254,33476,33711,33927,34147,34369,34608,34828,
               35071,35299,35457,35737,35961,36179,36413,36609,36858,37073,37308,37529,37749,37982,38242], RIFF, 42330)]


def line_end(x, on, key, following):
    # Probe the two lowest partials through the next attack. Use only clear
    # falls as Off labels. Broad bounds on ringing/transition cases.
    ts = np.arange(on+28*MS, following, 3*MS)
    f = hz(key)
    size = 32*MS
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[ts-size//2][:, ::4]
    w = np.hanning(size//4)
    z = np.abs(frames@(np.exp(-2j*np.pi*np.outer(np.arange(len(w))/12000, [f,2*f]))*w[:, None]))
    env = np.sqrt(np.sum(z*z, axis=1))
    cutoff = max(.0015*w.sum(), np.percentile(env[:20], 85)*.18)
    loss = np.flatnonzero((ts >= following-230*MS) & (env < cutoff))
    if len(loss) and ts[loss[0]] <= following-17*MS:
        return int(ts[loss[0]]), "drop"
    return following, "transition"


def lines(card, x, packet):
    if card == "P01":
        packet.mark(25190, 25800, "C4 change then low residue. No convincing ascending D4.", 60)
        packet.mark(39800, 40720, "F sharp and B flat confirmed by series around 185 and 235 Hz.")
        packet.mark(23650, 23780, "D3 starts before pick. Possible separate hammer and re-pick.", 50)
        packet.mark(39370, 39440, "D3 again before the bright pick.", 50)
    else:
        packet.mark(6130, 6390, "Low C2 before riff, uncertain incidental contact.", 36)
        packet.mark(22210, 22490, "A3 sounds alongside G sharp. Possible additional attack.", 57)
        packet.mark(43070, 43300, "Post-riff ring. No clear intended pick.", 55)
    for style, tips, keys, last in SCALES if card == "P01" else RIFFS:
        times = [pluck(x, t, 11) for t in tips]
        for i, (t, tip, key) in enumerate(zip(times, tips, keys, strict=True)):
            special = {23769:23668, 25196:25191, 39435:39385, 35457:35452}
            r = min(t, special.get(tip, tip+12)*MS)
            uncertain = tip in special or tip in (22298, 20358)
            if i == len(times)-1:
                off, how = last*MS, "mute"
            elif tip == 25196:
                off, how = 25404*MS, "drop"
            else:
                off, how = line_end(x, t, key, times[i+1])
            bound = 18 if how == "drop" else 55
            packet.add(key, r, off, style, lo=r-7*MS, hi=t+7*MS, transient=t, role="line",
                       off_lo=max(t+8*MS, off-bound*MS), off_hi=off+bound*MS, end_type=how,
                       confidence="boundary" if uncertain else "clear", ordinal=i+1)


def skips(x, packet):
    # Review of each series on the DI, not a fixed-tempo transcription. Weak
    # changes in an already ringing line are retained with explicit flags.
    grid = strikes(x, 9990, 39350)
    if len(grid) != 183 or any(not 110 <= y[0]-z[0] <= 205 for z, y in zip(grid, grid[1:])):
        raise ValueError("Review P03 grid")
    block = [51,74,59,74,74,57,74,59,74,57,74,59]
    first = block*4
    first[24] = 50
    second = [55,70,53,70,55,70,53,70,55,70,53,46,70,55,70,53,70,55,53,70,55,70,53,70,55,70,53,47,
              70,55,70,53,70,55,53,70,55,70,53,70,55,70,53,46]
    keys = [first[i//2] if i%2 == 0 else 67 for i in range(96)]
    keys += [second[i//2] if i%2 == 0 else 63 for i in range(87)]
    packet.mark(25399, 25580, "Portamento or slide into G3, uncertain new stroke. Excluded as a separate On.")
    packet.mark(39310, 47400, "Ringing final stack continues beyond last pick. Ends inferred per series.")
    notes = []
    for i, ((tip, strength), key) in enumerate(zip(grid, keys, strict=True)):
        if i == 95:
            continue
        lane = "inner" if i%2 else "top" if key in (74,70) else "lower"
        notes.append((i, pluck(x, tip+4), key, lane, strength))
    for j, (i, t, key, lane, strength) in enumerate(notes):
        nxt = next((n for n in notes[j+1:] if n[3] == lane), None)
        if nxt and i not in (92,93,94):
            off = nxt[1]
            how = "repick" if nxt[2] == key else "transition"
            lo = max(t+50*MS, off-100*MS)
            hi = off+25*MS
        elif i in (92,93,94):
            off, how, lo, hi = 25400*MS, "slide", 25300*MS, 25580*MS
        else:
            off = (47280 if lane == "lower" else 44800 if lane == "inner" else 43300)*MS
            how, lo, hi = "decay-unclear", off-1900*MS, off+1500*MS
        packet.add(key, t, off, "skip1" if i<96 else "skip2", transient=t, lo=t-7*MS, hi=t+5*MS,
                   off_lo=lo, off_hi=hi, end_type=how, role=lane, ordinal=i+1,
                   confidence="weak" if strength < 10 else "clear", flux=strength)


def main():
    dest = OUT/"development"
    dest.mkdir(parents=True, exist_ok=False)
    for card in [*ISOLATED, "P02", "P01", "P03", "P04", "Z01"]:
        x = load_card(card)
        packet = Packet(card, x, "development")
        if card in ISOLATED:
            single(card, x, packet)
        elif card == "Z01":
            noise(x, packet)
        elif card == "P02":
            chords(x, packet)
        elif card == "P03":
            skips(x, packet)
        else:
            lines(card, x, packet)
        packet.finish(dest)


if __name__ == "__main__":
    main()
