"""Measure velocity consistency independently of the note choices.

Run after v04_spacing.py with --joined and both tracker defaults. Rebuild
the exact joined probes, disable only the isolated-velocity change, and
check onsets, offsets, pitches, channels, voice IDs and every bend.
"""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from phase6_surge import convert
from v03_spacing import diagnostics, excerpt
from v04_eval import OUT, RAPID, digest, folder, read, replay, sha, source, stamp, write


NO_DYNAMICS = ((1 << 24) - 1) ^ (1 << 12)


def same_events(left, right):
    changes = 0
    for a, b in zip(left, right, strict=True):
        if a == b:
            continue
        if a[1] != 0 or a[:4] != b[:4] or a[5:] != b[5:]:
            raise ValueError("Velocity switch changed a note decision")
        if not (1 <= a[4] <= 127 and 1 <= b[4] <= 127):
            raise ValueError("Invalid note velocity")
        changes += 1
    return changes


def triples(s):
    return np.array([m['velocity'] if m['hit'] else 0 for m in s['matched']]).reshape(-1, 3)


def stats(values):
    v = values[np.min(values, axis=1) > 0]
    if not len(v):
        return dict(n=0)
    span = np.ptp(v, axis=1)
    first = v[:, 0] - v[:, 1:].mean(axis=1)
    return dict(n=len(v), meanRange=float(np.mean(span)), medianRange=float(np.median(span)),
                p95Range=float(np.percentile(span, 95)), meanFirstBias=float(np.mean(first)),
                medianVelocity=float(np.median(v)), clipped=int((v == 127).sum()))


def probe(path, row):
    f = path/(row['tag'] + '.json.gz')
    if sha(f) != row['hash']:
        raise ValueError("Changed spacing packet")
    return json.loads(gzip.decompress(f.read_bytes()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--joined', default='PlayerJoined')
    args = ap.parse_args()
    if not args.joined.isalnum():
        ap.error("Expected a local trial name")
    path = OUT/args.joined
    index = read(path/'run.json')
    exe = OUT.parent/index['config']['build']/'replay-native.exe'
    if not index.get('end') or sha(exe) != index['binary'] or not index['config']['joined']:
        raise ValueError("Expected completed joined probes from this build")
    dest = folder(args.name)
    run = dict(begin=stamp(), script=sha(Path(__file__)), source=sha(path/'run.json'),
               binary=sha(exe), mask=NO_DYNAMICS, results={})
    write(dest/'run.json', run)
    rows = {row['tag']:row for row in index['rows']}
    sources = {card:source(card)[:2] for card in ('P01', 'P04')}
    for rate in (48000, 44100):
        groups, changes, count, events = [], 0, 0, 0
        for row in rows.values():
            if row['rate'] != rate or row['flags'] is not None:
                continue
            if row['gap'] or sha(exe) != run['binary']:
                raise ValueError("Unexpected setup")
            control = rows[str(RAPID) + row['tag'][4:]]
            a, b = probe(path, control), probe(path, row)
            d, ref = excerpt(*sources[row['card']], row['style'], row['interval'], 0, row['copies'])
            x = convert(d, rate)
            if (digest(x.tobytes()) != row['pcm'] or control['pcm'] != row['pcm'] or
                    a['reference'] != ref or b['reference'] != ref):
                raise ValueError("Different source or ordering")
            raw, _ = replay(exe, x, flags=NO_DYNAMICS, rate=rate)
            changes += same_events(raw['events'], b['raw']['events'])
            events += len(raw['events'])
            count += sum(ev[1] == 0 for ev in raw['events'])
            if row['copies'] == 3:
                before, _ = diagnostics(ref, raw['events'], len(x), rate)
                groups.append(np.stack([triples(a['score']), triples(before), triples(b['score'])]))
        data = np.concatenate(groups, axis=1)
        if data.shape != (3, 342, 3) or not changes or not (data[1].astype(bool) == data[2].astype(bool)).all():
            raise ValueError("Incomplete comparison")
        common = np.min(data, axis=(0, 2)) > 0
        result = dict(changed=changes, onsets=count, events=events, available=data.shape[1])
        for i, key in enumerate(('rapid', 'unadjusted', 'articulate')):
            result[key] = dict(allComplete=stats(data[i]), common=stats(data[i, common]))
            print(rate, key, 'common', result[key]['common'], flush=True)
        run['results'][str(rate)] = result
        print(rate, changes, 'adjusted velocities across', count, 'starts and', events, 'events')
    run['end'] = stamp()
    write(dest/'run.json', run)


if __name__ == '__main__':
    main()
