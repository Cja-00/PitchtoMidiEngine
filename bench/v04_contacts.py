"""Trace suspected triggered resonances on unreserved date-A material.

Use only the verified, unprocessed excerpts. These boundaries are diagnostic.
Do not combine them with Session B or treat different prefixes as new takes.
"""
import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import re

import numpy as np

from phase6_live_sound import wav
from phase6_surge import convert
from v04_eval import OUT, RATE, digest, folder, replay, sha, stamp, write
from v04_eval import ON, REASONS

ROOT = Path('recordings/dev')
NOISE = tuple(f'Z01-0{n}-{kind}' for kind in ('clicks', 'brush', 'scrape') for n in (1, 2, 3))
CASES = ('N06-06',) + NOISE
PREFIX = (0, 17, 53, 89, 122, 155, 191)


def excerpt(name):
    if name not in CASES:
        raise ValueError('Unrecognized date-A range')
    lines = (ROOT/'session.txt').read_text(encoding='utf-8-sig').splitlines()
    if 'Partition (dev or holdout) = dev' not in lines or not any('date-A, 2026-12-21' in l for l in lines):
        raise ValueError('Wrong recording session')
    row, = (line for line in lines if line.startswith(name+'.wav | '))
    _, start, end, *_, expected = row.split(' | ')
    path = ROOT/'excerpts'/(name+'.wav')
    if sha(path) != expected:
        raise ValueError('Changed date-A source')
    x, meta = wav(path)
    if (meta['channels'] != 1 or meta['rate'] != RATE or meta['bits'] != 24 or meta['rail']
            or len(x) != int(end)-int(start)):
        raise ValueError('Unexpected input format')
    return x, expected


def trace(exe, y, rate, prefix, flags):
    x = np.pad(y, (prefix, 0))
    wire, log = replay(exe, x, flags=flags, rate=rate, debug=True)
    events = wire['events']
    info = {}
    for row in csv.reader(log.decode('ascii').splitlines()):
        t, k, ident, ch, key = map(int, row[:5])
        if k in ON:
            info[t, ident] = (REASONS[k], [float(q) for q in row[7:]])
    active = {}
    notes = []
    for t, kind, ch, key, val, ident in events:
        if kind == 2:
            continue
        if kind == 0:
            if ident in active or t < prefix:
                raise ValueError('Duplicate or premature start')
            reason, detail = info.pop((t, ident))
            active[ident] = dict(start=t+1-prefix, end=None, key=key, velocity=val, channel=ch,
                                 voice=ident, reason=reason, diagnostics=detail)
            notes.append(active[ident])
        else:
            note = active.pop(ident)
            if note['key'] != key or note['channel'] != ch:
                raise ValueError('Mismatched end')
            note['end'] = t+1-prefix
    if info:
        raise ValueError('Unsent decision')
    return dict(count=len(notes), open=len(active), reasons=dict(Counter(n['reason'] for n in notes)),
                notes=notes, events=digest(json.dumps(events, separators=(',', ':')).encode()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default='v04-articulate')
    ap.add_argument('--flags', type=int, nargs='+', default=[127, None])
    ap.add_argument('--rates', type=int, nargs='+', choices=(RATE, 44100), default=[RATE])
    ap.add_argument('--prefix', type=int, nargs='+', choices=PREFIX, default=list(PREFIX))
    ap.add_argument('--cases', nargs='+', choices=CASES, default=CASES)
    args = ap.parse_args()
    if not re.fullmatch(r'v04-[A-Za-z0-9-]+', args.build):
        ap.error('Expected a private build')
    exe = OUT.parent/args.build/'replay-native.exe'
    dest = folder(args.name)
    run = dict(begin=stamp(), script=sha(Path(__file__)), binary=sha(exe), conditions=vars(args), results={})
    write(dest/'run.json', run)
    for name in args.cases:
        x, original = excerpt(name)
        for rate in args.rates:
            y = convert(x, rate)
            pcm = digest(y.astype('<f4', copy=False).tobytes())
            for f in args.flags:
                tag = f'{name}-{rate}-{f}'
                rows = {p:trace(exe, y, rate, p, f) for p in args.prefix}
                if sha(exe) != run['binary']:
                    raise ValueError('Binary drift')
                target = dest/(tag+'.json.gz')
                target.write_bytes(gzip.compress(json.dumps(rows, allow_nan=False).encode(), mtime=0))
                counts = [z['count'] for z in rows.values()]
                run['results'][tag] = dict(original=original, pcm=pcm, counts=counts,
                                           open=[z['open'] for z in rows.values()], packet=sha(target))
                print(tag, counts, flush=True)
        write(dest/'run.json', run)
    run['end'] = stamp()
    write(dest/'run.json', run)


if __name__ == '__main__':
    main()
