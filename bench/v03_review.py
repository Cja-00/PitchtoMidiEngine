"""Private, offline comparison of the three development performances.

Join the measured captures by reference ID, with no new event matching.
Read the internal Live arrangement and simulated output clock separately.
No audio, source file paths or raw MIDI leave the checkout.
"""
import argparse
import csv
from collections import Counter
import gzip
import json
from pathlib import Path
import re

from v03_clock import CLOCK, OLD, RAPID, combined
from v03_eval import FAST, OUT, RATE, WORK, digest, read, sha, stamp, write

TEMPLATE = Path(__file__).with_name('v03-review.html')
REASONS = ('Period', 'Spectrum fit', 'Articulation', 'Wave pair', 'Damping',
           'Pair end', 'Replaced', 'Chord', 'Short period', 'Fast stop',
           'Rising partials', 'Re-pick')
ON = {0, 1, 2, 3, 7, 8, 10, 11}


def checked(path, expected):
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(f'Changed file {path}')
    return raw


def decisions(card, flags, score, entries):
    name = f'{flags}/{card}-0'
    entry = entries[name]
    root = OUT/'Shipping'
    events = gzip.decompress(checked(root/(name+'.events.gz'), entry['compressed']))
    if digest(events) != entry['raw']:
        raise ValueError('Invalid wire digest')
    rows = json.loads(events)
    log = checked(root/(name+'.log'), entry['log']).decode('ascii')
    reasons = {}
    for row in csv.reader(log.splitlines()):
        last, which, voice, ch, key = map(int, row[:5])
        if which in ON:
            if (last, voice) in reasons:
                raise ValueError('Ambiguous onset decision')
            reasons[last, voice] = REASONS[which]
    starts = {}
    for i, (last, kind, ch, key, velocity, voice) in enumerate(rows):
        if kind == 0:
            starts[i] = (last+1, voice, reasons[last, voice])
    if len(starts) != len(reasons) or len(starts) != score['starts']:
        raise ValueError('Inconsistent start count')
    for m in score['matched']:
        if m['hit'] and starts[m['seq']][:2] != (m['requested'], m['voice']):
            raise ValueError('Wrong sender decision')
    if set(starts) != {m['seq'] for m in score['matched'] if m['hit']} | {e['seq'] for e in score['extras']}:
        raise ValueError('Unaccounted start')
    return starts


def point(m, reasons, gaps):
    item = {k:m[k] for k in ('hit', 'ms', 'merged', 'wrong', 'early', 'late', 'hanging', 'release')}
    if m['hit']:
        item.update(beforeOff=m['beforeOff'], error=round(m['initialError'], 2),
                    bounds=m['bounds'], velocity=m['velocity'])
        if reasons:
            item.update(reason=reasons[m['seq']][2], voice=m['voice'], channel=m['ch'])
    if m['id'] in gaps:
        g = gaps[m['id']]
        item['gap'] = dict(length=g['length'], quiet=g['quiet'], eligible=g['uncut'])
    return item


def section(name, ref, pair):
    items = []
    for n, a, b in zip(ref['notes'], *(s[0]['matched'] for s in pair), strict=True):
        for m in (a, b):
            if any(n[k] != m[k] for k in ('id', 'key', 'on', 'off', 'style', 'confidence')):
                raise ValueError('Reference mismatch')
        items.append(dict(id=n['id'], key=n['key'], section=n['style'], confidence=n['confidence'],
                          start=n['on']/RATE, end=n['off']/RATE,
                          results=[point(m, arm[1], arm[2]) for m, arm in zip((a, b), pair, strict=True)]))
    extras = []
    for s, reasons, _ in pair:
        extras.append([dict(time=e['on']/RATE, pitch=round(e['pitch'], 2),
                            duration=(e['off']-e['on'])/48 if e['off'] is not None else None,
                            tags=e['tags'], reason=reasons[e['seq']][2] if reasons else None)
                       for e in s['extras']])
    return dict(card=name, items=items, extras=extras)


def changes(a, b):
    def ok(m, n):
        return m['hit'] and m['beforeOff'] and m['ms'] <= n
    diffs = {}
    for limit in (20, 30, 80):
        counts = Counter((ok(x, limit), ok(y, limit)) for x, y in zip(a, b, strict=True))
        diffs[limit] = dict(gained=counts[False, True], lost=counts[True, False],
                            kept=counts[True, True], neither=counts[False, False])
    return diffs


def report(sources, live, scheduled, controls, prior):
    views, audit = {}, {}
    for clock in ('scheduled', 'live'):
        cards, old, new = [], [], []
        for name in FAST:
            path = WORK/'ref/development'/(name+'.json')
            r = read(path)
            if r['card'] != name or r['split'] != 'development' or r['rate'] != RATE:
                raise ValueError('Wrong reference')
            pair = []
            for side, flags in enumerate((0, 127)):
                if clock == 'scheduled':
                    trial = ('paired', 'first')[side]
                    campaign = 'ShippingClock' if side else 'Measured'
                    meta = (scheduled if side else prior)['results'][trial]
                    if meta['plugin'] != ('p6', 'v03')[side]:
                        raise ValueError('Wrong release')
                    capture = json.loads(checked(OUT/campaign/trial/'run.json', meta['manifest']))
                    if (capture['binary'] != (OLD, RAPID)[side] or capture['host'] != CLOCK
                            or not capture['pace'] or capture['width'] != 64 or capture['rate'] != RATE):
                        raise ValueError('Unexpected timing run')
                    p = OUT/campaign/(trial+'-score')/(name+'.json')
                    s = json.loads(checked(p, meta['files'][name]))
                    reasons = decisions(name, flags, s, controls['results'])
                    gaps = {}
                else:
                    tag = ('P6', 'v0.3')[side]
                    p = OUT/'ShippingLive'/tag.replace('.', '')/(name+'.json')
                    stats = live['results'][tag]['recording']['stats'][name]
                    recording = json.loads(checked(p, stats['details']))
                    s = recording['score']
                    reasons = {}
                    gaps = {z['id']:z for z in recording['gaps'].get('points', [])}
                if sha(path) != s['reference'] or name != s['card']:
                    raise ValueError('Different reference')
                pair.append((s, reasons, gaps))
            old.append(pair[0][0])
            new.append(pair[1][0])
            cards.append(section(name, r, pair))
        views[clock] = cards
        audit[clock] = dict(old=combined(old), new=combined(new),
                            changes=changes(*([m for s in group for m in s['matched']] for group in (old, new))))
        for arm, label in enumerate(('old', 'new')):
            expected = ((scheduled if arm else prior)['results'][('paired', 'first')[arm]]['fast'] if clock == 'scheduled'
                        else live['results'][('P6', 'v0.3')[arm]]['recording']['fast'])
            if audit[clock][label] != expected:
                raise ValueError('Whole-take summary drift')
    return views, dict(sources=sources, summary=audit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', help='New local v03- folder under bench-out')
    args = ap.parse_args()
    if not re.fullmatch(r'v03-[a-zA-Z0-9-]+', args.name):
        ap.error('Use a new v03- folder')
    files = ('ShippingLive/report.json', 'ShippingClock/run.json', 'Shipping/run.json', 'Measured/run.json')
    sources = {k:sha(OUT/k) for k in files}
    data = [json.loads(checked(OUT/k, sources[k])) for k in files]
    if not all(x.get('end') for x in data):
        raise ValueError('Incomplete evidence')
    views, audit = report(sources, *data)
    source = TEMPLATE.read_text(encoding='utf8')
    if source.count('<!--DATA-->') != 1:
        raise ValueError('Expected one data marker')
    packet = json.dumps(views, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
    dest = OUT.parent/args.name
    dest.mkdir()
    page = dest/'index.html'
    page.write_text(source.replace('<!--DATA-->', packet), encoding='utf8')
    audit.update(created=stamp(), script=sha(Path(__file__)), template=sha(TEMPLATE), page=sha(page))
    write(dest/'audit.json', audit)
    for key, val in audit['summary'].items():
        print(key, val['changes'])
    print(page)


if __name__ == '__main__':
    main()
