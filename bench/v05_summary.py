"""Recompute development totals from private, paired v0.5 experiment records.

Print counts, including failures. Each family has its own denominator and
definition of clean. The two entries in each pair are Articulate and Clarity.
No reading Session B reserve audio or loading a plugin.
"""
import argparse
from collections import Counter

import numpy as np

from v04_clock import combined
from v05_eval import ARTICULATE, CONTROL, FAST, OUT, PREVIOUS, read, sha
from v05_freeze import REPLAY_HASH, TRIALS, require

ARMS = (ARTICULATE, None)
FAMILIES = {
    'Joined Spacing': 'n by20 by30 clean merged early fp open',
    'Held': 'n by30 prior held upper clean merged fp early late open',
    'Balance Varied': 'n by30 clean kept merged fp early open',
    'Stops': 'first kept stop repeat correct clean by30 fp open',
    'Pairs': 'first both later same onsets open',
    'Intervals Different Extension': 'prior bass by40 by80 stable clean fp early open',
    'Returns Damping VarDamping': 'kept first again later stop quiet clean merged fp open',
    'Motion NearMotion': 'hit kept ok tight n labelled clean checks fp early late open',
    'CutMotion NearCutMotion': 'released remaining passed after afterN clean checks fp early late open',
    'Swaps LateSwaps': 'prior target second by30 by80 clean fp early open',
    'Texture VarTexture Cut0Texture Cut145Texture':
        'prior kept first second hits n by30 by40 stop endOk clean fp merged open',
    'Layers PlayedLayers SubLayers 117SubLayers 226SubLayers 293SubLayers':
        'prior kept ended ringing changed hits n timely stop fp falseC clean open',
    'ChordMotion': 'prior kept correct n other otherN good points ends fp open',
    'Handoff KeepHandoff OverHandoff': 'prior kept by30 by80 first n fp stale80 stale160 after80 after160 '
                                       'bass160 falseBass clean open',
}
KEYS = {name: fields.split() for group, fields in FAMILIES.items() for name in group.split()}


def data(name):
    run = read(OUT / name / 'run.json')
    require(run.get('end') and run['binary'] == REPLAY_HASH, name)
    return run


def pair(rows):
    arms = [[r for r in rows if r['flags'] == f] for f in ARMS]
    keys = [Counter((r['rate'], r['pcm']) for r in v) for v in arms]
    require(len(rows) == 2*len(arms[0]) and arms[0] and keys[0] == keys[1],
            'Different inputs, rates or missing control')
    return arms


def totals(name, rows):
    if name in ('Joined', 'Spacing'):
        strokes = [m for r in rows for m in r['notes'] if r['copies'] == 1 or m['copy'] > 0]
        counts = {k: sum(int(m[k]) for m in strokes) for k in KEYS[name] if k not in ('n','fp','open')}
        return dict(n=len(strokes), **counts, fp=sum(r['fp'] for r in rows), open=sum(r['open'] for r in rows))
    return {k: sum(int(r[k]) for r in rows) for k in KEYS[name]}


def derivatives(name, rate=None, group=None):
    tag = 'Player' + name
    rows = data(tag)['rows']
    require(len(rows) == TRIALS[tag], 'Partial ' + name)
    if rate:
        rows = [r for r in rows if r['rate'] == rate]
    if group is None:
        group = {'Joined': 'copies', 'Spacing': 'copies', 'Held': 'neighbour',
                 'Balance': 'level', 'Varied': 'mixed', 'Stops': 'again'}.get(name)

    def category(row):
        if group == 'neighbour':
            return row['case'] if row['case'] in ('solo', 'natural36') else 'other'
        return row[group] if group else 'both'

    for key in sorted(set(map(category, rows)), key=str):
        arms = pair([r for r in rows if category(r) == key])
        result = [totals(name, arm) for arm in arms]
        print(name, group or 'all', key, len(arms[0]), 'cases',
              ' '.join(f'{k}={a}/{result[1][k]}' for k,a in result[0].items()))


def whole():
    print('Nominal 48 kHz, 64 frames. All targets, 20/30/50/80 ms, extra, merged, early, late, hanging.')
    run = data('PlayerTakes')
    shifts = data('PlayerOffsets')['setup']['prefix']
    for f in ARMS:
        scores = {}
        for card in FAST + CONTROL:
            key = f'{f}/{card}-0'
            file = OUT / 'PlayerTakes' / (key+'.json')
            require(sha(file) == run['results'][key]['sha'], key)
            s = scores[card] = read(file)
            print(f, card, s['n'], s['by'][3:], s['fp'], s['merged'], s['early'], s['late'], s['hanging'])
        z = combined([scores[c] for c in FAST])
        print('Fast', z)
        picks = [m for c in FAST for m in scores[c]['matched'] if m['hit']]
        err = [abs(m['initialError']) for m in picks]
        print('Absolute cents median/p95', np.round(np.percentile(err, [50,95]), 2),
              'within 25 cents at 20/30/80',
              [sum(abs(m['initialError']) <= 25 and m['ms'] <= ms for m in picks) for ms in (20,30,80)])
        low = [m for s in scores.values() for m in s['matched'] if m['key'] == 36]
        delays = [m['ms'] for m in low if m['hit']]
        print('C2', len(low), 'matched', len(delays), 'by 30/40', [sum(x <= t for x in delays) for t in (30,40)],
              'median/p95', np.round(np.percentile(delays, [50,95]), 2))
        root, mode = (PREVIOUS, ARTICULATE) if f == ARTICULATE else (OUT, None)
        cases = []
        for offset in shifts:
            c = [read(root / 'PlayerOffsets' / str(mode) / f'{card}-{offset}.json') for card in FAST]
            m = combined(c)
            cases.append([*m['by'][3:5], m['tp'], m['fp'], m['merged'], m['early'], m['late'], m['hanging']])
        print('Offsets 20/30/matched/fp/merged/early/late/hanging', 'sum', np.sum(cases,0),
              'min', np.min(cases,0), 'max', np.max(cases,0))


def shared_onset(lo, hi, old, new):
    """Extrema of (new on time) minus (old on time) at one common onset.

    Each threshold is the earliest integer onset that would meet the deadline
    for the observed delivery, or None for an ineligible start. Between two
    thresholds neither result changes. Keep the assignments fixed.
    """
    require(lo <= hi, 'Reversed label bounds')
    points = {lo, hi}
    points.update(x for x in (old, new) if x is not None and lo <= x <= hi)
    delta = [int(new is not None and t >= new) - int(old is not None and t >= old)
             for t in points]
    return min(delta), max(delta)


def clocks():
    """Count paired deadline changes across the original label bounds."""
    from v05_eval import WORK, MS

    wide = OUT / 'PlayerClock480'
    runs = {base: read(base / 'run.json') for base in
            (PREVIOUS / 'ShippingClock', OUT / 'ShippingClock', wide)}
    for width, order in ((64, 'first'), (64, 'repeat'), (480, '1'), (480, '2')):
        trials = ([(b / 'ShippingClock', order) for b in (PREVIOUS, OUT)] if width == 64
                  else [(wide, label + order) for label in ('Articulate', 'Clarity')])
        paired = []
        for card in FAST:
            labels = WORK / 'ref/development' / (card + '.json')
            ref = read(labels)
            require(ref['card'] == card and ref['split'] == 'development', 'Different reference')
            arms = []
            for folder, tag in trials:
                path = folder / (tag + '-score') / (card + '.json')
                score = read(path)
                require(sha(path) == runs[folder]['results'][tag]['files'][card]
                        and score['reference'] == sha(labels), 'Different score or labels')
                arms.append(score['matched'])
            paired.extend(zip(ref['notes'], *arms, strict=True))
        require(len(paired) == 367, 'Unexpected paired count')
        for limit in (20, 30, 80):
            bounds = Counter()
            certain, gained, lost = [], [], []
            for note, a, b in paired:
                require(note['id'] == a['id'] == b['id'], 'Mismatched note')
                thresholds = [m['d'] - limit * MS if m['hit'] and m['beforeOff'] else None
                              for m in (a, b)]
                low, high = shared_onset(note['lo'], note['hi'], *thresholds)
                bounds['min'] += low
                bounds['max'] += high
                if low > 0:
                    certain.append(note['id'])
                change, _ = shared_onset(note['on'], note['on'], *thresholds)
                if change:
                    (gained if change > 0 else lost).append(note['id'])
            by = [runs[d]['results'][k]['fast']['by'][(20, 30, 50, 80).index(limit)+3]
                  for d, k in trials]
            require(len(gained) - len(lost) == by[1] - by[0], 'Different point count')
            print(width, order, limit, 'ms', by, 'net range', bounds['min'], bounds['max'],
                  'gained', gained, 'lost', lost, 'always gained', certain)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('trials', nargs='*', help='Whole, Clocks or one or more family names, e.g. Joined Held Layers')
    ap.add_argument('--rate', type=int, choices=(48000,44100), help='Filter derivative tests')
    ap.add_argument('--group', help='Group derivative rows by another field')
    args = ap.parse_args()
    names = args.trials or ['Whole', *KEYS]
    if not set(names) <= {'Whole', 'Clocks', *KEYS}:
        ap.error('Expected Whole, Clocks or ' + ', '.join(KEYS))
    print('Articulate/Clarity. Case counts include dependent repeats.')
    for name in names:
        if name == 'Whole':
            whole()
        elif name == 'Clocks':
            clocks()
        else:
            derivatives(name, args.rate, args.group)


if __name__ == '__main__':
    main()
