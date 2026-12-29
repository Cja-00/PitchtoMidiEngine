"""Challenge low starts or a weak adjacent fret change in the same DI.

These controls reuse 18 private development C2 attacks or five P01
changes. The optional boundary check adds detuning and the true octave.
All are derivatives of the originals. The mark stays at 250 ms.
Keep every derivative with its parent. Discard audio after native replay.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import struct

import numpy as np

from phase6_surge import convert
from v04_initial import first, replay_batch, summary
from v05_eval import (ARTICULATE, BUILD, MS, OUT, delivered, digest, folder, sha, source,
                      stamp, write)


BOUNDARY = (-.25, 0, .25, .75, 1, 1.25, 2, 3, 5, 7, 12)


def kernel(steps):
    """Return indices and weights of a 49-tap windowed sinc per output sample."""
    if steps not in BOUNDARY and steps not in range(8):
        raise ValueError('Only the covered neighbouring frets')
    speed = 2. ** (steps / 12.)
    time = np.arange(-250 * MS, 140 * MS) * speed
    center = np.rint(time).astype(np.int64)
    phase = time - center
    delta = np.arange(-24, 25)[None, :] - phase[:, None]
    cutoff = .90 / max(speed, 1.)
    w = np.sinc(cutoff * delta) * np.where(abs(delta) <= 24, .5 + .5 * np.cos(np.pi * delta / 24.), 0.)
    return center - 24, w / np.sum(w, axis=1)[:, None]


def transform(audio, at, weights):
    if weights is None:
        if at < 250 * MS or at + 140 * MS > len(audio):
            raise ValueError('Short parent')
        return audio[at - 250 * MS:at + 140 * MS].astype('<f4', copy=False)
    indices, taps = weights
    start = int(at + indices[0])
    end = int(at + indices[-1] + taps.shape[1])
    if start < 0 or end > len(audio):
        raise ValueError('Insufficient real context')
    views = np.lib.stride_tricks.sliding_window_view(audio[start:end], taps.shape[1])
    samples = np.einsum('ij,ij->i', views[indices - indices[0]], taps)
    return samples.astype('<f4')


def inputs():
    for name in ('N01', 'N06'):
        ref, x, frozen = source(name)
        for n in ref['notes']:
            if n['key'] == 36:
                yield n, x, frozen


def packets(parents, steps, rate, offsets):
    weights = kernel(steps) if steps else None
    for n, x, frozen in parents:
        samples = convert(transform(x, n['on'], weights), rate)
        if not np.isfinite(samples).all() or np.max(np.abs(samples)) >= 1:
            raise ValueError('Invalid or clipped output')
        for offset in offsets:
            signal = np.pad(samples, (offset, 0))
            packed = struct.pack('<4i', rate, len(signal), 13, 64) + signal.astype('<f8').tobytes()
            setup = dict(id=n['id'], key=n['key'] + steps, pitch=n['initial'] + steps,
                         reference=frozen['reference'], offset=offset, rate=rate, frames=len(signal),
                         pcm=digest(signal.tobytes()))
            yield setup, packed


def changes():
    ref, x, frozen = source('P01')
    for i in (37,46,55,86,95):
        n = ref['notes'][i-1]
        if n['id'] != f'P01-{i:03d}':
            raise ValueError('Unexpected P01 label')
        yield n, x, frozen


def change_result(events, setup, steps):
    """Time limits are in the edited playback. Scale only the pre-contact window."""
    bends = {}
    early = starts = hit = 0
    ms = None
    for u,d,kind,ch,key,value,ident,_ in delivered(events,setup['frames'],setup['offset']):
        if kind == 2:
            bends[ch] = 48 * (key-8192) / 8192
        elif kind == 0:
            t = 1000*d/setup['rate'] - 250
            early += -108 / 2**(steps/12) <= t < -10
            if -10 <= t <= 80:
                starts += 1
                if abs(key+bends.get(ch,0)-setup['pitch']) <= .5 and ms is None:
                    ms = t
                    hit = 1
    return dict(early=early, by30=hit and ms<=30, by80=hit, ms=ms, extra=starts-hit)


def change_totals(rows):
    target = [r for r in rows if r['id']=='P01-037']
    others = [r for r in rows if r['id']!='P01-037']
    return dict(targets=len(target), contacts=len(others),
                by30=sum(r['by30'] for r in target), by80=sum(r['by80'] for r in target),
                before=sum(r['early'] for r in others), after=sum(r['by80'] for r in others),
                extra=sum(r['extra'] for r in rows))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--offsets', type=int, nargs='+', default=[0, 53, 122])
    ap.add_argument('--rates', type=int, nargs='+', choices=[48000, 44100], default=[48000, 44100])
    ap.add_argument('--steps', type=int, nargs='+', choices=range(8), default=[0, 1, 2, 3, 4, 5, 7])
    ap.add_argument('--flags', nargs='+', type=lambda x: None if x == 'default' else int(x),
                    default=[ARTICULATE, None])
    ap.add_argument('--legato', action='store_true', help='Use the adjacent-fret check on P01')
    ap.add_argument('--boundary', action='store_true', help='Near C2, adjacent pitches and C3')
    args = ap.parse_args()
    if args.boundary:
        if args.legato:
            ap.error('Use the boundary grid only on the low string')
        args.steps = list(BOUNDARY)
    if (not re.fullmatch(r'v05-[A-Za-z0-9-]+', args.build)
            or any(len(a) != len(set(a)) for a in (args.rates, args.steps, args.offsets, args.flags))
            or not all(0 <= p < 192 for p in args.offsets)
            or not all(f is None or 0 <= f <= 0x7fffffff for f in args.flags)):
        ap.error('Invalid or duplicate condition')
    exe = OUT.parent / args.build / 'replay-native.exe'
    root = folder(args.name)
    prior = OUT.parent / 'v04-articulate' / 'replay-native.exe'
    prior_hash = sha(prior)
    results = dict(start=stamp(), settings=vars(args), script=sha(Path(__file__)),
                   binary=sha(exe), control=prior_hash, runs=[])
    parents = list(changes() if args.legato else inputs())
    if len(parents) != (5 if args.legato else 18):
        raise ValueError('Parent selection changed')
    for steps in args.steps:
        for rate in args.rates:
            setups, pcm = zip(*packets(parents, steps, rate, args.offsets))
            batch = b''.join(pcm)
            for flags in args.flags:
                player = prior if flags == ARTICULATE else exe
                raw = replay_batch(player, batch, flags)
                if sha(prior) != prior_hash:
                    raise ValueError('Reference changed')
                if sha(exe) != results['binary']:
                    raise ValueError('Build changed')
                if args.legato:
                    rows = [dict(**s,**change_result(r,s,steps)) for r,s in zip(raw,setups,strict=True)]
                    totals = change_totals(rows)
                else:
                    rows = [dict(**s, **first(r, s)) for r, s in zip(raw, setups, strict=True)]
                    totals = summary(rows)
                path = root / f'{steps}-{rate}-{flags}.json.gz'
                path.write_bytes(gzip.compress(json.dumps(dict(rows=rows, events=raw),
                                                          allow_nan=False).encode(), mtime=0))
                results['runs'].append(dict(steps=steps, rate=rate, flags=flags, summary=totals,
                                            pcm=digest(batch), trace=sha(path), name=path.name))
                print(rate, steps if args.legato else 36 + steps, flags, totals, flush=True)
                write(root / 'run.json', results)
    results['end'] = stamp()
    write(root / 'run.json', results)


if __name__ == '__main__':
    main()
