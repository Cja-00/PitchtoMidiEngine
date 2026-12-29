"""Read the sealed comparison results. No audio input, plugins or private export.

The statistical unit changes between whole takes, stress cases and intended
attacks. Never combine sample counts between different families or rates.
"""
import argparse
from collections import defaultdict
import json

from phase6_score import quantiles
from v05_freeze import TRIALS, require
from v05_summary import KEYS, totals
from v06_eval import CLARITY, OUT, read
from v06_receipt import REPLAY_HASH, pairs

FLAGS = CLARITY, None
ARMS = 'Clarity', 'Focus'
LOW = 'kept stopped high30 high80 upper extras stray early late hung clean open'.split()
ENTRY = 'prior kept first first80 by30 by80 n fp stale80 clean open'.split()
STRINGS = 'low prior hit by30 present kept30 kept46 free46 clean30 clean46 extras open'.split()
EXPERIMENTS = ('Challenge', 'CheckEntries', 'AvailableStrings', 'FocusEntries', 'FocusStrings',
               'FocusOvertones', 'FocusRepick', 'FocusTouch', 'FocusSustain')


def data(name):
    r = read(OUT / name / 'run.json')
    require(r.get('end') and r.get('binary', r.get('exe', REPLAY_HASH)) == REPLAY_HASH, name)
    return r


def part(rows, group=None):
    parts = defaultdict(list)
    for row in rows:
        parts[group(row) if group else 'all'].append(row)
    for k in sorted(parts, key=str):
        yield k, parts[k]


def split(rows):
    pairs(rows, len(rows)//2, 'score')
    return [[t for t in rows if t['flags'] == f] for f in FLAGS]


def simple(rows, keys):
    return {k:sum(int(t[k]) for t in rows) for k in keys}


def regressions(name, rate=None, group=None):
    key = 'Player' + name
    all_rows = data(key)['rows']
    require(len(all_rows) == TRIALS[key], 'Count ' + name)
    rows = [r for r in all_rows if not rate or r['rate'] == rate]
    for label, block in part(rows, (lambda r: r[group]) if group else None):
        arms = split(block)
        yield label, len(arms[0]), [totals(name, arm) for arm in arms]


def experiments(name, rate=None, group=None):
    d = data(name)

    def clusters(rows):
        subset = [r for r in rows if not rate or r['rate'] == rate]
        def pick(r):
            return r['key'][int(group)] if group.isdigit() else r[group]
        return part(subset, pick if group else None)

    if name == 'Challenge':
        for family, item in d['groups'].items():
            for k, rows in clusters(item['rows']):
                yield (family, k), len(rows), [simple([t[a] for t in rows], LOW) for a in ARMS]
        return
    if name == 'FocusSustain':
        earlier = read(OUT/'Baseline'/'run.json')
        for family in ('solo', 'extended', 'pairs', 'plain', 'other', 'quiet'):
            rows = []
            for hz in ((rate,) if rate else (48000, 44100)):
                key = f'{family}-{hz}'
                a, b = [x['results'][key]['rows'] for x in (earlier, d)]
                for x, y in zip(a, b, strict=True):
                    require(x['hash'] == y['hash'] and x['case'] == y['case'], 'Unmatched ' + key)
                    rows.append(dict(key=x['case'], rate=hz, scores=(x['score'], y['score'])))
            for k, block in clusters(rows):
                yield (family, k), len(block), [simple([t['scores'][j] for t in block], LOW) for j in (0,1)]
        return
    if name == 'FocusTouch':
        for family, item in d['groups'].items():
            for k, rows in clusters(item['rows']):
                yield (family, k), len(rows)//2, [
                    dict(simple([t['score'] for t in arm], LOW), **simple(arm, ['repeated']))
                    for arm in split(rows)]
        return
    for k, rows in clusters(d['rows']):
        def counts(arm):
            if name.endswith('Entries'):
                return simple(arm, ENTRY)
            if name.endswith('Strings'):
                return simple(arm, STRINGS)
            result = simple([t['score'] for t in arm], LOW)
            if name == 'FocusRepick':
                # Second is a matched delay in milliseconds, or None on a
                # miss. The deadline denominators remain all intended attacks.
                delays = [r['second'] for r in arm if r['second'] is not None]
                require(len(delays) == result['high80'], 'Repick matching changed')
                result['secondMedian'], result['secondP95'] = quantiles(delays)
            return result
        yield k, len(rows)//2, [counts(arm) for arm in split(rows)]


def collect(names, rate, group):
    for name in names:
        method = experiments if name in EXPERIMENTS else regressions
        for label, count, arms in method(name, rate, group):
            yield dict(family=name, group=label, cases=count, **dict(zip(ARMS, arms, strict=True)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('families', nargs='*')
    ap.add_argument('--rate', type=int, choices=(48000, 44100))
    ap.add_argument('--group', help='Field name or numeric key index')
    ap.add_argument('--diff', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    choices = [*EXPERIMENTS, *KEYS]
    if not set(a.families) <= set(choices):
        ap.error('Choose from ' + ', '.join(choices))
    results = list(collect(a.families or choices, a.rate, a.group))
    if a.json:
        print(json.dumps(results, indent=2))
        return
    print('Clarity / Focus. Counts per arm include dependent cases.')
    for item in results:
        x, y = [item[k] for k in ARMS]
        fields = [f'{k}={x[k]}/{y[k]}' for k in x if x[k] != y[k] or not a.diff]
        if fields:
            print(item['family'], item['group'], item['cases'], *fields)


if __name__ == '__main__':
    main()
