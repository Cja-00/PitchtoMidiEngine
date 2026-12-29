"""Post-build controls for the long two-note problem, using existing DI only.

Rebuild the unmodified long-probe packet for comparison. Generate three
counterfactuals at the input. Change no tracker parameters. No VST3 host,
audio device, new performance or reserve data. Source hashes are validated
by v06_eval.source. Keep full private event packets, no exported audio.
"""
import argparse
from collections import Counter
from pathlib import Path
import struct
from unittest.mock import patch

import numpy as np

from v04_initial import replay_batch
import v06_long as long
from v06_challenge import ENGINES
from v06_eval import digest, read, sha, stamp, write
from v06_release import BUILD, FIRST, OUT, REPLAY, matched_builds
from v06_sustain import RATE, MS, compress, convert, data, grade, need

ROOT = OUT / 'Context'
HERE = Path('bench/focus_context.py')
SCRIPTS = (HERE, Path('bench/v06_long.py'), Path('bench/v06_sustain.py'),
           Path('bench/v05_held.py'), Path('bench/v06_eval.py'))
NAMES = ('plain', 'moderate', 'opposite')
RATES = (48000, 44100)
ARMS = {'Clarity': ENGINES['Clarity'], 'Focus': BUILD/'replay-native.exe'}
DEPTH = .5


def paired(index):
    """For each pair keep both excerpts, level, pitch, fades and stops.

    plain = original recorded C2. moderate = half the imposed change in
    amplitude. opposite = other partial at full strength, mismatched to
    the added note. The full matching change is in LongChangesFull.
    """
    original = long.change_band
    def substitute(samples, order):
        if not order or order == 5:
            return samples.astype(float)
        if name == 'plain':
            return samples.astype(float)
        if name == 'opposite':
            return original(samples, 5-order)
        need(name == 'moderate', 'Unknown treatment')
        return (1-DEPTH)*samples + DEPTH*original(samples, order)
    full = {tuple(k): (x, r) for k, x, r in long.trials(index) if k[3] != 'solo'}
    need(len(full) == 8, 'Invalid reference set')
    for name in NAMES:
        with patch.object(long, 'change_band', substitute):
            for k, x, ref in long.trials(index):
                if k[3] == 'solo':
                    continue
                src, prior = full[tuple(k)]
                # Upper attacks start well after the common initial prefix.
                need(ref == prior and not np.array_equal(x, src) and
                     np.array_equal(x[:long.CHANGE], src[:long.CHANGE]),
                     'Changed reference or bass prefix')
                yield name, k, x, ref, src


def producer():
    previous = read(FIRST / 'selection.json')['artifacts']
    return dict(engines={k:sha(p) for k,p in ARMS.items()},
                original=previous['control'], expected=REPLAY,
                scripts={k.as_posix():sha(k) for k in SCRIPTS},
                parents={k:data(k)[2]['reference'] for k in ('N01', 'N02')})


def reference(base):
    original = read(base / 'LongChangesFull/run.json')
    need(original.get('end') and len(original['rows']) == 360, 'Missing controls')
    return {(tuple(r['key']), r['rate']):r for r in original['rows'] if r['key'][3] != 'solo'}


def encode(x):
    return digest(x.astype('<f4', copy=False).tobytes())


def run():
    images = matched_builds()
    inputs = producer()
    need(inputs['engines'] == dict(Clarity=inputs['original'], Focus=REPLAY),
         'Unexpected modules')
    old = reference(FIRST)
    ROOT.mkdir()
    result = dict(start=stamp(), source=inputs, rows=[], files={})
    for i in range(15):
        tests = list(paired(i))
        for rate in RATES:
            prefix = long.CHANGE if rate == RATE else (long.CHANGE - 10*MS)*rate//RATE
            first = {}
            traces = []
            for condition, k, x, ref, src in tests:
                y = convert(x, rate)
                before = convert(src, rate)
                shared = old[tuple(k), rate]['pcm']
                need(encode(before) == shared and np.array_equal(y[:prefix], before[:prefix])
                     and np.isfinite(y).all() and abs(y).max() < 1, 'Different original packet')
                row = dict(key=k, rate=rate, condition=condition, shared=shared, pcm=encode(y))
                entry = dict(reference=ref, key=k, condition=condition)
                packet = struct.pack('<4i', rate, len(y), 13, 64) + y.astype('<f8').tobytes()
                for arm, exe in ARMS.items():
                    events, = replay_batch(exe, packet, None)
                    head = [e for e in events if e[0]+1 < prefix]
                    need(first.setdefault(arm, head) == head, 'Changed earlier output')
                    row[arm], score = grade(ref, events, rate, len(y))
                    entry[arm] = dict(events=events, result=score)
                traces.append(entry)
                result['rows'].append(row)
            path = ROOT/f'{i}-{rate}.json.gz'
            compress(path, traces)
            result['files'][path.name] = sha(path)
            write(ROOT/'run.json',result)
            print(stamp(),i,rate,len(result['rows']),flush=True)
    need(len(result['rows']) == 720 and producer() == inputs and images == matched_builds(),
         'Inputs changed')
    result['end'] = stamp()
    write(ROOT/'run.json',result)


def verify():
    log = read(ROOT/'run.json')
    src = log['source']
    need(log.get('end') and src['engines'] == dict(Clarity=src['original'], Focus=REPLAY)
         and src['original'] == read(FIRST/'selection.json')['artifacts']['control']
         and src['scripts'] == {p.as_posix():sha(p) for p in SCRIPTS} and
         len(log['files']) == 30, 'Incorrect context protocol')
    for name, expected in log['files'].items():
        need(sha(ROOT/name) == expected, 'Changed trace')
    old, new = [reference(path) for path in (FIRST, OUT)]
    need(len(old)==len(new)==240, 'Unexpected dyad count')
    need(Counter((r['condition'],tuple(r['key']),r['rate']) for r in log['rows']) ==
         Counter((n,k,rate) for n in NAMES for (k,rate) in new), 'Not a complete crossing')
    for row in log['rows']:
        k = (tuple(row['key']),row['rate'])
        need(row['shared'] == new[k]['pcm'] == old[k]['pcm'] != row['pcm'] and
             new[k]['Clarity'] == old[k]['Clarity'], 'Missing full-change control')
    return log['rows'] + [dict(v,condition='matching') for v in new.values()]


def report():
    rows = verify()
    for cond in (*NAMES, 'matching'):
        for order in (2, 3):
            block = [r for r in rows if r['condition']==cond and r['key'][1]==order]
            for arm in ARMS:
                print(cond, order, len(block), arm, *(
                    sum(int(r[arm][k]) for r in block) for k in
                    ('kept','stopped','high80','upper','extras','early','late','clean','open')))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('task',choices=('run','verify','report'))
    mode = p.parse_args().task
    if mode == 'run':
        run()
    elif mode == 'report':
        report()
    else:
        print('Matched context controls',len(verify()))
