"""Compare the same rapid upper-string DI against recorded held notes.

The middle excerpt of the existing varied-interval test avoids unisons
with the sustained part. Preserve the performance, level and attack order
of each upper excerpt. Only the mixed float32 channel reaches the engine.
The optional speed sweep is a diagnostic on existing sustainer audio. Its
trajectory is imposed, not a newly labelled human bend.
"""
import argparse
import gzip
import json
from pathlib import Path
import re

import numpy as np

from phase6_score import at, intended, until, validate
from phase6_surge import convert
from v04_varied import varied
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, annotate, decode, delivered,
                      digest, folder, replay, sha, source, stamp, write)


CASES = {'solo': None, 'natural36': ('N01', 0, False),
         'natural48': ('N02', 0, False), 'natural55': ('N02', 1, False),
         'sustain48': ('P05', 0, False), 'sustain55': ('P05', 1, False),
         'moving48': ('P05', 0, True), 'moving55': ('P05', 1, True)}


def upper(line, bass, spacing):
    _, labels = varied(line, bass, spacing, False)
    notes = labels['notes'][33:72]
    if len(notes) != 39 or min(n['key'] for n in notes) < 60:
        raise ValueError('Different source passage')
    offset = notes[0]['on'] - 751 * MS - 19
    end = notes[-1]['off'] + 300 * MS - offset
    out = np.zeros(end + 350 * MS, dtype='<f4')
    result = []
    fade = 4 * MS
    # Reassemble only these 39 excerpts so there is no unlabelled
    # stroke in the first or last crossfade.
    for n in notes:
        a, b = n['excerpt']
        clip = line[1][a:b].copy()
        tail = n['off'] - n['offLo']
        clip[:fade] *= np.linspace(0, 1, fade)
        clip[-tail:] *= np.linspace(1, 0, tail)
        t = n['off'] - offset
        out[t-len(clip):t] += clip
        fade = tail
        result.append({**n, **{k:n[k]-offset for k in ('on','lo','hi','off','offLo','offHi')}})
    return out, result, end


def scan_time(length):
    # A slow excursion in playback speed from one to +1.25 semitones
    # and back, after the recorded attack. No lookahead in the detector.
    times = np.arange(length)
    phase = np.clip((times - 920*MS) / (1450*MS), 0., 1.)
    semis = .625 * (1. - np.cos(2*np.pi*phase))
    step = np.exp2(semis / 12.)
    x = np.zeros(length)
    x[1:] = np.cumsum(.5 * (step[1:] + step[:-1]))
    return x, semis


def shifted(x, positions):
    # Windowed sinc sampling of recorded DI, in bounded offline batches.
    if positions[0] < 16 or positions[-1] + 17 >= len(x):
        raise ValueError('Insufficient real input for this speed change')
    views = np.lib.stride_tricks.sliding_window_view(x, 33)
    out = np.empty(len(positions), dtype='<f4')
    for start in range(0, len(out), 8192):
        t = positions[start:start+8192]
        k = np.rint(t).astype(np.int64)
        dt = np.arange(-16, 17)[None, :] - (t - k)[:, None]
        weights = np.sinc(.84 * dt) * np.where(abs(dt) <= 16, .5 + .5*np.cos(np.pi*dt/16.), 0.)
        weights /= weights.sum(axis=1)[:, None]
        out[start:start+len(t)] = np.einsum('ij,ij->i', views[k-16], weights)
    return out


def bed(data, which, moving, length):
    ref, audio, _ = data
    n = ref['notes'][which]
    if ref['split'] != 'development' or n['key'] not in (36, 48, 55):
        raise ValueError('Unexpected parent')
    start = n['on'] - 200 * MS
    if moving:
        x, motion = scan_time(length)
        positions = start + x
    else:
        positions = start + np.arange(length)
        motion = np.zeros(length)
    if start < 16 or positions[-1] + 17 >= n['offLo']:
        raise ValueError('Outside held tone')
    part = shifted(audio, positions) if moving else audio[start:start+length].copy()
    part[:8*MS] *= np.linspace(0, 1, 8*MS)
    part[-8*MS:] *= np.linspace(1, 0, 8*MS)
    at_samples = np.arange(200*MS, length, 5*MS)
    pitch = intended(n, positions[at_samples]) + motion[at_samples]
    curve = [[int(t), None if not np.isfinite(p) else float(p)] for t, p in zip(at_samples, pitch)]
    note = dict(id=n['id'], key=n['key'], initial=n['initial'], curve=curve, copy=-1,
                lo=n['lo']-start, on=n['on']-start, hi=n['hi']-start, offLo=length-8*MS,
                off=length, offHi=length, endType='gate', style='speed' if moving else 'held',
                confidence='imposed', excerpt=[start, int(np.ceil(positions[-1]))+1])
    return part, note


def mixtures(sources, spacing, choices, levels):
    upper_di, notes, end = upper(sources['P04'], sources['N01'], spacing)
    for case in choices:
        backing = np.zeros_like(upper_di)
        targets = notes
        if CASES[case]:
            name, index, move = CASES[case]
            sound, low = bed(sources[name], index, move, end)
            backing[:end] = sound
            targets = [low] + notes
        for level in levels:
            x = backing + upper_di * np.float32(10 ** (level / 20))
            if x.dtype != np.float32 or not np.isfinite(x).all() or np.max(abs(x)) >= 1:
                raise ValueError('Invalid mono signal')
            ref = dict(card='P04', split='development-derivative', frames=len(x),
                       rate=RATE, notes=targets, interval=spacing, case=case, level=level)
            validate(ref)
            yield x, ref


def evaluate(ref, record, rate, frames):
    def src(t):
        return (t * RATE + rate - 1) // rate
    events = ((src(a),src(b),*rest) for a,b,*rest in delivered(record['events'], frames))
    decoded = decode(events)
    score = annotate(ref, decoded)
    notes = ref['notes']
    lower = notes[0]['copy'] == -1
    bass = score['matched'][0] if lower else None
    rows = []
    for n, m in zip(notes, score['matched'], strict=True):
        if n['copy'] < 0:
            continue
        t = n['on'] + 30 * MS
        live = {v['seq']:v for v in decoded[0] if v['on'] <= t < until(v)}
        def sounding(row):
            return row['hit'] and row['seq'] in live
        def right(row, wanted):
            return sounding(row) and abs(at(live[row['seq']], t) - wanted) <= .5
        p = intended(notes[0], [t])[0] if lower else 0.
        retained = not lower or sounding(bass)
        held = not lower or (retained and np.isfinite(p) and right(bass, p))
        timely = m['hit'] and m['ms'] <= 30 and m['beforeOff']
        upper_ok = timely and not m['wrong'] and right(m, n['initial'])
        clean = upper_ok and held and len(live) == 1 + int(lower)
        rows.append(dict(id=n['id'], hit=m['hit'], by30=timely, merged=m['merged'],
                         prior=retained, held=bool(held), upper=upper_ok,
                         labelled=bool(np.isfinite(p)), clean=bool(clean)))
    if len(rows) != 39:
        raise ValueError('Wrong count')
    counts = {k:sum(r[k] for r in rows) for k in rows[0] if k != 'id'}
    counts.update(n=len(rows), fp=score['fp'], early=score['early'], late=score['late'], open=score['open'])
    return counts, dict(score=score, checks=rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--flags', nargs='+', type=lambda v:None if v == 'default' else int(v),
                    default=[ARTICULATE, None])
    ap.add_argument('--cases', nargs='+', choices=CASES, default=list(CASES))
    ap.add_argument('--intervals', type=int, nargs='+', choices=(62,78,94), default=[62,78,94])
    ap.add_argument('--levels', type=int, nargs='+', choices=(0,-6,-12), default=[0,-6])
    ap.add_argument('--rates', type=int, nargs='+', choices=(RATE,44100), default=[RATE,44100])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+', args.build)
            or any(f is not None and not 0 <= f <= 0x7fffffff for f in args.flags)
            or any(len(a) != len(set(a)) for a in (args.flags,args.cases,args.intervals,args.levels,args.rates))):
        ap.error('Invalid or repeated condition')
    exe = OUT.parent / args.build / 'replay-native.exe'
    prior = OUT.parent / 'v04-articulate' / 'replay-native.exe'
    root = folder(args.name)
    data = {c:source(c) for c in ('N01','N02','P04','P05')}
    meta = dict(start=stamp(), setup=vars(args), binary=sha(exe), control=sha(prior),
                script=sha(Path(__file__)), sources={c:r[2] for c,r in data.items()}, rows=[])
    for interval in args.intervals:
        for signal, ref in mixtures(data, interval, args.cases, args.levels):
            for rate in args.rates:
                x = convert(signal, rate)
                if np.max(abs(x)) >= 1 or not np.isfinite(x).all():
                    raise ValueError('Clipping or non-finite output')
                for f in args.flags:
                    player = prior if f == ARTICULATE else exe
                    raw, _ = replay(player, x, f, rate=rate)
                    if sha(exe) != meta['binary'] or sha(prior) != meta['control']:
                        raise ValueError('Changed replay')
                    row, detail = evaluate(ref, raw, rate, len(x))
                    path = root / f"{ref['case']}-{interval}-{ref['level']}-{rate}-{f}.json.gz"
                    payload = json.dumps(dict(reference=ref, raw=raw, **detail), allow_nan=False).encode()
                    path.write_bytes(gzip.compress(payload, compresslevel=2, mtime=0))
                    meta['rows'].append(dict(case=ref['case'], interval=interval, level=ref['level'],
                                      flags=f, rate=rate, pcm=digest(x.tobytes()), trace=sha(path),
                                      name=path.name, **row))
                    print(path.stem, row['by30'], row['clean'], row['held'], row['fp'], flush=True)
                    write(root / 'run.json', meta)
    meta['end'] = stamp()
    write(root / 'run.json', meta)


if __name__ == '__main__':
    main()
