"""First-note stability at several alignments. Do not score excerpt ends.

Fresh engine reset before every probe. Only unreserved Session B N01, N02,
N06 and Z01. Assess the first voice, even if a later one would have matched.
"""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess

import numpy as np
from phase6_surge import convert
from v04_eval import MS, OUT, RAPID, delivered, digest, folder, sha, source, stamp, write

OFFSETS = (0, 17, 53, 89, 122, 155, 191)
CARDS = ('N01', 'N02', 'N06', 'Z01')


def probes(rate):
    for c in CARDS:
        r, x, frozen = source(c)
        for n in r['notes']:
            t = n['on']
            start, end = t-250*MS, t+140*MS
            if start < 0 or end > len(x):
                raise ValueError("Insufficient context")
            y = convert(x[start:end], rate)
            for p in OFFSETS:
                z = np.pad(y, (p, 0))
                info = dict(card=c, id=n['id'], key=n['key'], pitch=n['initial'],
                            ref=frozen['reference'], excerpt=[start, end], offset=p,
                            rate=rate, frames=len(z), pcm=digest(z.tobytes()))
                yield info, struct.pack('<4i', rate, len(z), 13, 64) + z.astype('<f8').tobytes()


def replay_batch(exe, packet, flags):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('PITCH_', 'RAPID_'))}
    if flags is not None:
        env['RAPID_FLAGS'] = str(flags)
    p = subprocess.run([exe], input=packet, capture_output=True, check=True, env=env, timeout=180)
    return [json.loads(s)['events'] for s in p.stdout.splitlines()]


def first(events, setup):
    rate = setup['rate']
    bends = {}
    for u, d, kind, ch, pitch, value, ident, _ in delivered(events, setup['frames'], setup['offset']):
        if kind == 2:
            bends[ch] = 48*(pitch-8192)/8192
        elif kind == 0:
            observed = pitch+bends.get(ch, 0)
            ms = 1000*d/rate-250
            right = abs(observed-setup['pitch']) <= .5
            return dict(observed=observed, ms=ms, u=u, d=d, correct=right,
                        by40=right and -10 <= ms <= 40, by80=right and -10 <= ms <= 80)
    return dict(observed=None, ms=None, correct=False, by40=False, by80=False)


def summary(rows):
    valid = [r['ms'] for r in rows if r['by80']]
    return dict(n=len(rows), wrong=sum(not r['correct'] and r['observed'] is not None for r in rows),
                silent=sum(r['observed'] is None for r in rows), by40=sum(r['by40'] for r in rows),
                by80=len(valid), median=float(np.median(valid)) if valid else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    args = ap.parse_args()
    dest = folder(args.name)
    exe = OUT.parent/'v04-articulate/replay-native.exe'
    result = dict(start=stamp(), script=sha(Path(__file__)), binary=sha(exe), comparisons=[])
    for rate in (48000, 44100):
        setups, packets = zip(*probes(rate))
        if len(setups) != 39*len(OFFSETS):
            raise ValueError("Unexpected trial count")
        packet = b''.join(packets)
        for flags in (RAPID, None):
            traces = replay_batch(exe, packet, flags)
            if sha(exe) != result['binary']:
                raise ValueError("Binary drift")
            rows = [dict(**s, **first(raw, s)) for s, raw in zip(setups, traces, strict=True)]
            low = [r for r in rows if r['key'] == 36]
            if len(low) != 18*len(OFFSETS):
                raise ValueError("Unexpected C2 count")
            entry = dict(rate=rate, flags=flags, packet=digest(packet),
                         traces=digest(json.dumps(traces, separators=(',', ':')).encode()),
                         all=summary(rows), C2=summary(low), rows=rows)
            result['comparisons'].append(entry)
            print(rate, flags, entry['all'], 'C2', entry['C2'], flush=True)
    result['end'] = stamp()
    write(dest/'run.json', result)


if __name__ == '__main__':
    main()
