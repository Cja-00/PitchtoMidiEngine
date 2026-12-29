"""Offline annotation helpers for one mixed DI. These use BOTH sides of a cue.

No plugin, note log, detector, or input to the real-time engine here. All sample
indices are zero based, off exclusive. Keep the actual packets under bench-out.
"""
import math
from pathlib import Path
import json

import numpy as np

from session_b import ROOT, RATE, db, sha

OUT = Path("bench-out/p6/ref")
MS = RATE//1000


def hz(key):
    return 440 * 2 ** ((key-69)/12)


def save(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, allow_nan=False, indent=1)
        f.write("\n")


def flux(x):
    """Symmetric 16 ms log-magnitude novelty. One ms grid, preceding 15 ms background."""
    w = 16*MS
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, w//2), w)[::MS]
    bands = np.vstack([np.abs(np.fft.rfft(f*np.hanning(w), 1024))[:, 1:180]
                       for f in np.array_split(frames, max(1, len(frames)//512))])
    p = np.log1p(bands/.012)
    back = np.maximum.reduce((np.roll(p, 1, axis=1), np.roll(p, -1, axis=1), p))
    return np.pad(np.sum(np.maximum(0, p[15:]-back[:-15])**1.65, axis=1)**(1/1.65), (15, 0))


def strikes(x, first, last, space=100, floor=2.0):
    z = flux(x)
    peaks = []
    for i in np.argsort(z)[::-1]:
        if z[i] < floor:
            break
        if first <= i <= last and all(abs(i-j) >= space for j in peaks):
            peaks.append(int(i))
    return [(i-5, round(float(z[i]), 2)) for i in sorted(peaks)]


def pluck(x, hint, radius=9):
    """Snap a reviewed hint in ms to the leading edge of a sharp bright transient."""
    s = (hint-radius-6)*MS
    y = np.diff(x[s:(hint+radius+7)*MS+2].astype(float), n=2)
    v = np.mean(y.reshape(-1, MS//4)**2, axis=1)
    z = np.r_[0., np.cumsum(v)]
    idx = np.arange(24, len(v)-24)
    post = (z[idx+8]-z[idx])/8
    pre = (z[idx]-z[idx-20])/20
    merit = post/(pre+1.2e-8)**.68
    p = int(idx[np.argmax(merit)])
    return int(s+p*(MS//4))


def pitch_track(x, on, end, key, window=95, hop=5, reach=.48, partial=1):
    """Offline interpolated harmonic peak, centred at source times.

    Search the strongest local maximum near the annotated pitch. Reject weak
    lines, band edges and ambiguous crossings in the caller. No interpolation
    through rejected intervals. Output in fractional MIDI units.
    """
    n = window*MS//4//2*2
    # Low-pass before reducing to 12 kHz. No recording-derived coefficients.
    a = max(0, on-2*n-16)
    b = min(len(x), end+2*n+16)
    y = np.convolve(x[a:b], np.hanning(17)/8, mode="same")[::4]
    f = hz(key)*partial
    centers = np.arange(on, end, hop*MS)
    indices = (centers-a)//4 - n//2
    st = np.lib.stride_tricks.sliding_window_view(np.pad(y, n), n)
    win = np.hanning(n)*(4/(n-1))
    size = 4096
    low, high = [round(f*2**(d/12)*size/12000) for d in (-reach, reach)]
    bins = np.arange(low-1, high+2)
    vals = []
    for ix in np.array_split(indices, max(1, math.ceil(len(indices)/128))):
        z = np.abs(np.fft.rfft(st[ix+n]*win, size))[:, bins]
        k = np.argmax(z, axis=1).clip(1, len(bins)-2)
        i = np.arange(len(k))
        l, c, r = (np.log(1e-10+z[i, k+j]) for j in (-1, 0, 1))
        shift = np.clip(.5*(l-r)/np.minimum(-1e-9, l+r-2*c), -.5, .5)
        pitch = 69+12*np.log2((bins[k]+shift)*12000/(size*partial*440))
        ok = (c >= l) & (c >= r) & (abs(pitch-key) < reach) & (db(z[i, k]) > -61)
        vals.extend([float(round(p, 4)) if good else None for p, good in zip(pitch, ok)])
    return [[int(t), v] for t, v in zip(centers, vals, strict=True)]


def measured_initial(x, t, key, limit):
    """Estimate tuning using the first low harmonic with a clear peak.

    An overtone is an optional cross-check, never evidence of note intent.
    """
    y = x[t+14*MS:min(t+106*MS, limit)]
    if len(y) < 40*MS:
        return float(key), "nominal-short"
    spec = np.abs(np.fft.rfft(y*np.hanning(len(y)), 65536))*4/len(y)
    q = []
    for h in (1, 2, 3):
        f = hz(key)*h
        j = round(f*65536/RATE)
        r = max(3, round(j*.028))
        i = j-r+int(np.argmax(spec[j-r:j+r+1]))
        if abs(i-j) >= r or spec[i] < .003:
            continue
        l, c, p = np.log(spec[i-1:i+2]+1e-12)
        v = key+12*np.log2((i+.5*(l-p)/min(-1e-9, l-2*c+p))*RATE/65536/f)
        if abs(v-key) < .43:
            q.append(v)
    if len(q) >= 2 and max(q)-min(q) < .4:
        return round(float(np.median(q)), 4), "low partials"
    if q and abs(q[0]-key) < .2:
        return round(float(q[0]), 4), "one line"
    return float(key), "nominal-uncertain"


class Packet:
    def __init__(self, card, x, split):
        self.x = x
        self.doc = dict(card=card, rate=RATE, frames=len(x), split=split, revision="di-1",
                        source=sha(ROOT/"mono"/(card+".wav")),
                        status="single offline DI review, provisional", notes=[], observations=[])

    def mark(self, start, end, comment, key=None):
        self.doc["observations"].append(dict(start=round(start*MS), end=min(len(self.x), round(end*MS)),
                                             key=key, comment=comment))

    def add(self, key, on, off, style, *, lo=None, hi=None, off_lo=None, off_hi=None,
            end_type="mute", transient=None, curve=False, role=None, group=None,
            confidence="clear", comment="", **fields):
        """Reviewed integer sample marks. Missing/doubtful releases never count as successes."""
        frames = len(self.x)
        lo = on-4*MS if lo is None else lo
        hi = on+4*MS if hi is None else hi
        off_lo = off-14*MS if off_lo is None else off_lo
        off_hi = off+14*MS if off_hi is None else off_hi
        if off == frames:
            end_type, off_hi = "file-cut", frames
        if not 0 <= lo <= on <= hi < off <= off_hi <= frames or not hi <= off_lo <= off:
            raise ValueError(f"Invalid {self.doc['card']} {key}: {lo,on,hi,off_lo,off,off_hi}")
        stable = max(on, transient if transient is not None else on)
        initial, method = measured_initial(self.x, stable, key, off)
        n = dict(id=self.doc["card"]+"-%03d" % (len(self.doc["notes"])+1),
                 key=key, initial=initial, tuning=method, on=on, lo=lo, hi=hi,
                 transient=transient, stableProbe=stable+14*MS, style=style, role=role,
                 group=group, confidence=confidence, comment=comment, off=off, offLo=off_lo,
                 offHi=off_hi, endType=end_type, **fields)
        if curve:
            n["curve"] = pitch_track(self.x, on, off, key)
        self.doc["notes"].append(n)
        return n

    def finish(self, path):
        self.doc["notes"].sort(key=lambda n: n["on"])
        save(path/(self.doc["card"]+".json"), self.doc)
        print(self.doc["card"], len(self.doc["notes"]), "intended",
              sum(n["confidence"] != "clear" for n in self.doc["notes"]), "uncertain",
              sum(n["endType"] == "file-cut" for n in self.doc["notes"]), "censored", flush=True)
