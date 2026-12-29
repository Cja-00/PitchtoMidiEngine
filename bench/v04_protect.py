"""Measure chord and long-note retention across block and hop placements.

The nominal labels stay on their original 48 kHz clock. We charge the
64-sample collection and scheduling blocks at the actual replay rate.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import numpy as np

from phase6_surge import convert
from v04_eval import (OUT, RAPID, RATE, annotate, decode, delivered, digest, display,
                      folder, metrics, replay, sha, source, stamp, write)
from v04_initial import OFFSETS


def score_at(ref, events, frames, offset, rate):
    if rate not in (RATE, 44100) or not 0 <= offset < frames:
        raise ValueError("Unexpected sample clock or offset")
    def tick(t):
        return (t * RATE + rate - 1) // rate
    rows = delivered(events, frames, offset)
    return annotate(ref, decode((tick(u), tick(d), *rest) for u, d, *rest in rows))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default='v04-articulate')
    ap.add_argument('--rates', type=int, choices=(RATE, 44100), nargs='+', default=[44100, RATE])
    ap.add_argument('--prefix', type=int, choices=OFFSETS, nargs='+', default=OFFSETS)
    args = ap.parse_args()
    if not re.fullmatch(r'v04-[a-zA-Z0-9-]+', args.build):
        ap.error("Expected a v04- build")
    exe = OUT.parent/args.build/'replay-native.exe'
    dest = folder(args.name)
    run = dict(begin=stamp(), binary=sha(exe), script=sha(Path(__file__)),
               setup=vars(args), rows=[])
    for sr in args.rates:
        for card in ('P02', 'P05'):
            ref, take, frozen = source(card)
            x = convert(take, sr)
            for offset in args.prefix:
                audio = np.pad(x, (offset, 0))
                for flag in (RAPID, None):
                    tag = f'{card}-{sr}-{offset}-{flag}'
                    raw, _ = replay(exe, audio, flag, rate=sr)
                    if sha(exe) != run['binary']:
                        raise ValueError("Binary drift")
                    s = score_at(ref, raw['events'], len(audio), offset, sr)
                    rollup = metrics(s)
                    display(tag, rollup)
                    trace = dest/(tag+'.json.gz')
                    payload = json.dumps(dict(raw=raw, score=s), allow_nan=False).encode()
                    trace.write_bytes(gzip.compress(payload, compresslevel=2, mtime=0))
                    run['rows'].append(dict(tag=tag, card=card, rate=sr, offset=offset,
                                            flags=flag, trace=sha(trace), input=digest(audio.tobytes()),
                                            reference=frozen['reference'], **rollup))
                write(dest/'run.json', run)
    run['end'] = stamp()
    write(dest/'run.json', run)


if __name__ == '__main__':
    main()
