"""Private speed perturbations of recorded sustains, alone and over a neighbour.

Both inputs are development DI. Retiming is applied before mixing and is
known only to the scorer. A propagated pitch curve tests the ability to
follow a continuous change without a fresh attack. This cannot establish
the quality of tracking on a real guitarist's bends.
"""
import argparse
import gzip
import json
from pathlib import Path
import re

import numpy as np

from phase6_score import intended, pitch_at, until, validate
from phase6_surge import convert
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, annotate, decode, delivered,
                      digest, folder, replay, sha, source, stamp, write)
from v05_held import shifted


SOURCES = {'natural36': ('N01', 0, 36), 'natural48': ('N02', 0, 48),
           'natural55': ('N02', 1, 55), 'sustain48': ('P05', 0, 48),
           'sustain55': ('P05', 1, 55), 'sustain64': ('P05', 2, 64)}
PROFILES = {'flat': (0, 44), 'rise': (2, 175), 'step': (1, 24),
            'fast': (2, 44), 'down': (-1, 36), 'vibrato': (.4, 160)}
PLACES = ('solo', 'upper', 'lower')
HIGH = 640 * MS + 19
START = HIGH + 550 * MS
STOP = START + 960 * MS
FRAMES = STOP + 350 * MS
GRID = 5 * MS


def speed(length, start, profile):
    if start < 0 or start + 800*MS > length:
        raise ValueError('Motion outside sustain')
    depth, ramp = PROFILES[profile]
    t = (np.arange(length) - start) / MS
    if profile == 'vibrato':
        motion = depth * np.sin(2*np.pi*np.clip(t / ramp, 0., 4.))
    else:
        phase = np.clip(t/ramp, 0., 1.) - np.clip((t-ramp-150)/ramp, 0., 1.)
        motion = depth * .5 * (1. - np.cos(np.pi*phase))
    steps = np.exp2(motion / 12.)
    positions = np.zeros(length)
    positions[1:] = np.cumsum(.5 * (steps[1:] + steps[:-1]))
    return positions, motion


def part(sources, choice, offset, profile, variant=0):
    c, i, key = SOURCES[choice]
    if variant not in range(6):
        raise ValueError('Unknown development pair')
    i += variant * {'N01':1, 'N02':2, 'P05':0}[c]
    ref, raw, _ = sources[c]
    n = ref['notes'][i]
    if ref['split'] != 'development' or n['key'] != key:
        raise ValueError('Unexpected parent')
    start = n['on'] - 200 * MS
    positions, motion = speed(STOP-offset, START-offset, profile)
    positions += start
    if positions[-1]+17 >= n['offLo']:
        raise ValueError('Retiming crosses a recorded release')
    x = shifted(raw, positions)
    x[:8*MS] *= np.linspace(0, 1, 8*MS)
    x[-8*MS:] *= np.linspace(1, 0, 8*MS)
    local = np.arange(200*MS, len(x), GRID)
    pitch = intended(n, positions[local]) + motion[local]
    curve = [[int(t)+offset, float(p) if np.isfinite(p) else None] for t,p in zip(local,pitch)]
    note = dict(id=n['id'], key=key, initial=n['initial'], curve=curve,
                lo=n['lo']-start+offset, on=n['on']-start+offset, hi=n['hi']-start+offset,
                offLo=STOP-8*MS, off=STOP, offHi=STOP, endType='gate', style=profile,
                confidence='imposed', excerpt=[start,int(np.ceil(positions[-1]))+1])
    return x, note


def trim(x, note, offset, stop):
    if stop == STOP:
        return x, note
    if not note['on']+8*MS < stop < STOP:
        raise ValueError('Cannot cut outside sustain')
    result = x[:stop-offset].copy()
    result[-8*MS:] *= np.linspace(1, 0, 8*MS)
    return result, dict(note, off=stop, offLo=stop-8*MS, offHi=stop,
                        curve=[p for p in note['curve'] if p[0] < stop])


def assemble(parts, cache, cut, first):
    signal = np.zeros(FRAMES, dtype='<f4')
    notes = []
    for j, descriptor in enumerate(parts):
        stop = START + cut*MS if j == first else STOP
        offset = descriptor[1]
        x, n = trim(*cache[descriptor], offset, stop)
        signal[offset:stop] += x
        notes.append(n)
    return signal, notes


def arrangements(choices, places, bases, variant):
    for case in choices:
        for place in places:
            if place == 'solo':
                if not variant or not case.startswith('sustain'):
                    yield case, place, None
                continue
            for base in bases:
                if SOURCES[case][2] <= SOURCES[base][2]:
                    continue
                # P05 has just one parent per pitch.
                if variant and base.startswith('sustain') and case.startswith('sustain'):
                    continue
                yield case, place, base


def mixtures(sources, choices, places, profiles, cuts=(0,), variant=0, bases=('natural36',)):
    cache = {}
    for case, place, base in arrangements(choices, places, bases, variant):
        for profile in profiles:
            parts = [(case, HIGH, profile)]
            if place == 'upper':
                parts.insert(0, (base, 0, 'flat'))
            if place == 'lower':
                parts = [(base, 0, profile), (case, HIGH, 'flat')]
            for descriptor in parts:
                if descriptor not in cache:
                    cache[descriptor] = part(sources, *descriptor, variant)
            for cut in cuts:
                order = range(2) if cut and place != 'solo' else ([] if cut else [-1])
                for first in order:
                    signal, notes = assemble(parts, cache, cut, first)
                    ref = dict(card='motion', split='development-derivative', frames=FRAMES,
                               rate=RATE, notes=notes, case=case, place=place, base=base, profile=profile,
                               target=int(place=='upper'), start=START, variant=variant,
                               cut=cut, first=first)
                    validate(ref)
                    yield signal, ref


def examine(n, match, voices, times):
    v = voices[match['seq']] if match['hit'] else None
    wanted = intended(n, times)
    valid = np.isfinite(wanted)
    retained = np.zeros(len(times), dtype=bool)
    obs = np.full(len(times), np.nan)
    if v:
        retained = (v['on'] <= times) & (times < until(v))
        obs[retained] = pitch_at(v['points'], times[retained])
    cents = abs(obs-wanted)*100.
    in_tune = valid & retained & (cents <= 50.)
    def finite(y):
        return [float(p) if np.isfinite(p) else None for p in y]
    return dict(n=int(valid.sum()), kept=bool(retained.all()), labelled=bool(valid.all()),
                hit=bool(match['hit']), ok=int(in_tune.sum()), tight=int((cents <= 25.).sum()),
                error=finite(cents), measured=finite(obs), expected=finite(wanted)), in_tune


def evaluate(ref, record, rate, frames):
    def src(t):
        return (t * RATE + rate - 1) // rate
    events = ((src(a),src(b),*rest) for a,b,*rest in delivered(record['events'], frames))
    decoded = decode(events)
    score = annotate(ref, decoded)
    voices = {v['seq']:v for v in decoded[0]}
    limit = START + (ref['cut']-8 if ref.get('cut') else 800)*MS
    times = np.arange(START, limit, GRID)
    n_live = sum(((v['on'] <= times) & (times < until(v))).astype(int)
                 for v in decoded[0])
    good = np.full(len(times), True) & (n_live == len(ref['notes']))
    details = []
    for n, m in zip(ref['notes'], score['matched'], strict=True):
        d, ok = examine(n, m, voices, times)
        details.append(d)
        good &= ok
    target = details[ref['target']]
    row = {k:target[k] for k in ('hit','kept','n','ok','tight','labelled')}
    row.update(clean=int(good.sum()), checks=len(times), fp=score['fp'], early=score['early'],
               late=score['late'], open=score['open'])
    if len(details)==2:
        other = details[1-ref['target']]
        row.update(other=other['kept'], otherOK=other['ok'], otherN=other['n'])
    if ref.get('cut'):
        row.update(separation(ref, score, voices))
    return row, dict(score=score, checks=details)


def separation(ref, score, voices):
    first = ref['first']
    other = 1-first
    stop = ref['notes'][first]['off']
    def live_end(i):
        m = score['matched'][i]
        return until(voices[m['seq']]) if m['hit'] else -1
    delay = (live_end(first)-stop)/MS if live_end(first) >= 0 else None
    cut = delay is not None and -8 <= delay <= 100
    kept = live_end(other) >= STOP-8*MS
    times = np.arange(stop+100*MS, STOP-8*MS, GRID)
    d, good = examine(ref['notes'][other], score['matched'][other], voices, times)
    active = sum(((v['on'] <= times) & (times < until(v))).astype(int) for v in voices.values())
    accurate = int((good & (active == 1)).sum())
    return dict(released=cut, delay=delay, remaining=kept, after=accurate, afterN=len(times),
                passed=cut and kept and score['fp']==0 and score['open']==0,
                afterValid=d['n'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--flags', nargs='+', type=lambda v:None if v == 'default' else int(v),
                    default=[ARTICULATE, None])
    ap.add_argument('--cases', nargs='+', choices=SOURCES, default=list(SOURCES))
    ap.add_argument('--bases', nargs='+', choices=[k for k in SOURCES if SOURCES[k][2]<64],
                    default=['natural36'], help='Lower recording to use for pairs')
    ap.add_argument('--profiles', nargs='+', choices=PROFILES, default=list(PROFILES))
    ap.add_argument('--places', nargs='+', choices=PLACES, default=list(PLACES))
    ap.add_argument('--cuts', type=int, nargs='+', choices=(0,137,387,694), default=[0])
    ap.add_argument('--variant', type=int, choices=range(6), default=0)
    ap.add_argument('--rates', type=int, nargs='+', choices=(RATE,44100), default=[RATE,44100])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+', args.build)
            or any(f is not None and not 0 <= f <= 0x7fffffff for f in args.flags)
            or not any(arrangements(args.cases, args.places, args.bases, args.variant))
            or args.places == ['solo'] and 0 not in args.cuts
            or any(len(a) != len(set(a)) for a in (args.flags,args.cases,args.bases,args.places,args.profiles,args.rates,args.cuts))):
        ap.error('Invalid or repeated condition')
    exe = OUT.parent / args.build / 'replay-native.exe'
    prior = OUT.parent / 'v04-articulate' / 'replay-native.exe'
    root = folder(args.name)
    data = {c:source(c) for c in ('N01','N02','P05')}
    meta = dict(start=stamp(), setup=vars(args), binary=sha(exe), control=sha(prior),
                script=sha(Path(__file__)), sources={c:r[2] for c,r in data.items()}, rows=[])
    for signal, ref in mixtures(data, args.cases, args.places, args.profiles, args.cuts, args.variant, args.bases):
        for rate in args.rates:
            x = convert(signal, rate)
            if np.max(abs(x)) >= 1 or not np.isfinite(x).all():
                raise ValueError('Clipping or non-finite output')
            for f in args.flags:
                player = prior if f == ARTICULATE else exe
                raw, _ = replay(player, x, f, rate=rate)
                row, detail = evaluate(ref, raw, rate, len(x))
                suffix = f"-{ref['cut']}-{ref['first']}" if ref['cut'] else ''
                pair = ref['base']+'-' if ref['base'] not in (None,'natural36') else ''
                path = root / f"{pair}{ref['case']}-{ref['place']}-{ref['profile']}-{rate}-{f}{suffix}.json.gz"
                payload = json.dumps(dict(reference=ref, raw=raw, **detail), allow_nan=False).encode()
                path.write_bytes(gzip.compress(payload, compresslevel=2, mtime=0))
                meta['rows'].append(dict(case=ref['case'], place=ref['place'], base=ref['base'], profile=ref['profile'],
                                         cut=ref['cut'], first=ref['first'], variant=args.variant,
                                         flags=f, rate=rate, pcm=digest(x.tobytes()), trace=sha(path),
                                         name=path.name, **row))
        print(path.stem, row['ok'], row['clean'], row['fp'], flush=True)
        write(root / 'run.json', meta)
    if not meta['rows']:
        raise ValueError('No compatible profile, source and offset')
    if sha(exe) != meta['binary'] or sha(prior) != meta['control']:
        raise ValueError('Changed replay')
    meta['end'] = stamp()
    write(root / 'run.json', meta)


if __name__ == '__main__':
    main()
