"""Read private, measured Focus evidence. No audio, training or detector runs.

Report paired wins and losses, sensitivity to the parent excerpt chosen and
what a "false note" actually was on the wire. All variants of an excerpt
and both sample rates travel together. This is a sensitivity analysis of a
small, dependent set, not a population confidence interval.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path

import numpy as np

from phase6_score import decode, pitch_at, until
from v06_eval import CLARITY, RATE, MS, delivered, read, sha
from v06_compare import need

FIRST = Path('bench-out/v06')
FINAL = Path('bench-out/v06-release')
ARMS = ('Clarity', 'Focus')


def load(root, trial):
    a = read(root / trial / 'run.json')
    expected = read(root/'selection.json')['artifacts']
    if 'engines' in a:
        need(a['engines'] == dict(Clarity=expected['control'], Focus=expected['replay']), trial)
    else:
        need(a['binary'] == expected['replay'], trial)
    need(a.get('end'), 'Unfinished ' + trial)
    return a


def align(rows):
    """Pair on the actual audio, allowing repeats in the same recorded order."""
    keyed = defaultdict(lambda: defaultdict(list))
    for r in rows:
        need(r['flags'] in (None, CLARITY), 'Unknown selector')
        keyed[r['rate'], r['pcm']][r['flags']].append(r)
    for arms in keyed.values():
        for a, b in zip(arms[CLARITY], arms[None], strict=True):
            for k in ('key','group','root','start','card','n','interval','level'):
                need(a.get(k) == b.get(k), 'Condition changed ' + k)
            yield dict(Clarity=a,Focus=b,pcm=a['pcm'],rate=a['rate'])


def influence(rows, field, parent, denominator=None):
    """Unweighted cases per group, pooled numerator over the stated exposure."""
    table = defaultdict(Counter)
    for row in rows:
        a,b = [int(row[m][field]) for m in ARMS]
        n = int(row['Clarity'][denominator]) if denominator else 1
        if denominator:
            need(n == int(row['Focus'][denominator]), 'Unpaired denominator')
        table[parent(row)].update(n=n, a=a, b=b, gain=max(0,b-a), loss=max(0,a-b))
    totals = Counter()
    for block in table.values():
        totals.update(block)
    n,a,b = (totals[k] for k in ('n','a','b'))
    delta = [(b-a-r['b']+r['a'])/(n-r['n']) for r in table.values() if n>r['n']]
    pct = lambda x: round(100*x, 3)
    return dict(den=n, Clarity=a, Focus=b, increase=totals['gain'], decrease=totals['loss'],
                parents=len(table), positive=sum(s['b']>s['a'] for s in table.values()),
                negative=sum(s['b']<s['a'] for s in table.values()),
                per100=pct((b-a)/n), omitOne=[pct(min(delta)),pct(max(delta))] if delta else [])


def paired(root, context=False):
    def index(r):
        return r['key'][0]
    groups = load(root, 'Challenge')['groups']
    rows = groups['solo']['rows']
    need(len(rows)==480, 'Incomplete bass test')
    yield 'changing bass',rows,index,'extras kept clean'
    rows = groups['pairs']['rows']
    need(len(rows)==768, 'Incomplete dyads')
    yield 'pairs',rows,index,'high80 kept upper clean extras'
    for h,name in ((2,'C3'),(3,'G3')):
        for db in (-6,-15):
            block = [r for r in rows if r['key'][1] == h and r['key'][5] == db]
            yield f'{name} {db}',block,index,'high80 kept upper clean extras'
    rows = list(align(load(root,'AvailableStrings')['rows']))
    need(len(rows)==208, 'Incomplete crossing')
    for ring in (False, True):
        part=[r for r in rows if r['Clarity']['key'][4]==ring]
        yield ('overlap' if ring else 'mute'),part,lambda r:r['Clarity']['key'][0],(
            'kept46 hit clean46 extras' if ring else 'free46 hit clean46 extras')
    rows = list(align(load(root,'CheckEntries')['rows']))
    need(len(rows)==192, 'Incomplete entries')
    yield 'entry by chord', rows, lambda r:r['Clarity']['group'], 'first first80 kept fp clean'
    yield 'entry by run', rows, lambda r:(r['Clarity']['card'],r['Clarity']['start']), 'first first80'
    if context:
        import focus_context
        need(root == FINAL, 'Only the corrected build has these controls')
        rows=focus_context.verify()
        for condition in ('plain','moderate','opposite','matching'):
            yield 'long '+condition,[r for r in rows if r['condition']==condition],index,(
                'high80 kept upper extras clean')
    else:
        rows=load(root,'LongChangesFull')['rows']
        yield 'long matching',[r for r in rows if r['key'][3]!='solo'],index,'high80 kept upper extras clean'
    yield 'over bass by interval',list(align(load(root,'PlayerBalance')['rows'])),(
        lambda r:r['Clarity']['interval']), 'by30/n clean/n merged/n fp/n'


def sensitivity(root, context):
    result={}
    for name,rows,parent,fields in paired(root, context):
        result[name] = {}
        for field in fields.split():
            metric, _, denom = field.partition('/')
            result[name][field] = influence(rows, metric, parent, denom or None)
    return result


def longest_run(mask):
    count = best = 0
    for flag in mask:
        count = count+1 if flag else 0
        best = max(best,count)
    return best


def risk(ref, diag, rate):
    """Check the initial ID at 5 ms steps during the interior of a hold.

    The original pitch trace remains the reference when a partial grows.
    Dropout, drift and a separate On are scored independently. Sample counts
    require a valid reference except the fixed ID presence check.
    """
    note, = ref['notes']
    match, = diag['result']['matched']
    end = note['off']-20*MS
    begin = note['on']+100*MS
    need(note['key']==match['key']==36 and end > begin, 'Wrong reference')
    frames = math.ceil(ref['frames']*rate/RATE)
    tick = lambda u: (u*RATE+rate-1)//rate
    records = decode((tick(u),tick(d),*tail) for u,d,*tail in delivered(diag['events'],frames))
    need(not records[1] and not records[2], 'Invalid wire while auditing')
    voices = {v['seq']:v for v in records[0]}
    main = voices.get(match.get('seq')) if match['hit'] else None
    need(bool(main) == match['hit'], 'Missing matched ID')
    all_times = np.array([t for t,p in note['curve'] if begin<=t<=end],dtype=int)
    target = np.array([p for t,p in note['curve'] if begin<=t<=end],dtype=float)
    valid = np.isfinite(target)
    need(len(target) and np.all(np.diff(all_times)==5*MS) and valid.any(),'Missing pitch grid')
    alive = np.zeros(len(valid),dtype=bool)
    err = np.zeros(len(valid))
    if main:
        need(main['on']==match['d'] and main['off']==match['actualOff'] and
             main['ch']==match['ch'] and main['id']==match['voice'], 'Different original ID')
        alive = (main['on']<=all_times)&(all_times<until(main))
        err = np.abs(pitch_at(main['points'], all_times) - target)
    bound = valid & alive
    hit = bound & (err<=.5)
    extra = diag['result']['extras']
    need(len(voices)==len(extra)+int(match['hit']) and all(
        voices[e['seq']]['on']==e['on'] and voices[e['seq']]['initial']==e['pitch']
        for e in extra), 'Unaccounted start')
    other = [e for e in extra if abs(e['pitch'] - 36) > .5]
    overlap = [e for e in other if main and main['on'] <= e['on'] < until(main)]
    return dict(cases=1, points=int(valid.sum()), bound=int(bound.sum()), correct=int(hit.sum()),
                held=int(alive.all()), entire=int(hit[valid].all()), newPitch=len(other),
                newPitchWithBass=len(overlap), samePitchExtra=len(extra)-len(other),
                offPitch20=int(longest_run(bound & (err>.5))>=4),
                largeShift20=int(longest_run(bound & (err>2))>=4),
                miss=int(not match['hit']))


def solos(root):
    for trial in ('Challenge','LongChangesFull'):
        log = load(root,trial)
        part = log['groups']['solo'] if trial == 'Challenge' else log
        index = 0
        for file, expected in part['traces'].items():
            path = root/trial/file
            need(sha(path)==expected, 'Different packet')
            for t in json.loads(gzip.decompress(path.read_bytes())):
                r=part['rows'][index]
                index+=1
                if r['key'][3] == 'solo' or trial == 'Challenge':
                    need(len(t['reference']['notes'])==1, 'Different trial')
                    label = 'short' if trial=='Challenge' else f'long H{r["key"][1]}'
                    for arm in ARMS:
                        z = risk(t['reference'],t[arm],r['rate'])
                        need(z['newPitch']+z['samePitchExtra']==r[arm]['extras'], 'Extra mismatch')
                        yield label,arm,z
        need(index==len(part['rows']), 'Incomplete packet list')


def risks(root):
    table=defaultdict(Counter)
    for label, arm, row in solos(root):
        table[label+' '+arm].update(row)
    for k,r in table.items():
        need(r['cases']==(480 if k.startswith('short') else 30), 'Incomplete solo grid')
        r['onGridPct']=round(100*r['correct']/r['points'],3)
    return dict(table)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('action', choices=('risks','sensitivity'))
    cli.add_argument('--release',action='store_true')
    cli.add_argument('--context',action='store_true')
    cli.add_argument('--json',action='store_true')
    args = cli.parse_args()
    root = FINAL if args.release else FIRST
    results = risks(root) if args.action=='risks' else sensitivity(root,args.context)
    if args.json:
        print(json.dumps(results))
    elif args.action=='risks':
        for k,r in results.items():
            print(k,dict(r))
    else:
        for name,rows in results.items():
            for metric,r in rows.items():
                print(name,metric,r['den'],r['Clarity'],r['Focus'],r['increase'],r['decrease'],
                      r['positive'],r['negative'],r['parents'],r['per100'],r['omitOne'])


if __name__=='__main__':
    main()
