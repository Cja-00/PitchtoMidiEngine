"""Measure how far the bass edits moved away from the recorded sustain.

Reference-only level check. Use the incoming DI before the additional
string's excerpt begins. Do not infer which source produced a frequency
from the spectrum of a mixture. No playback or detector changes.
"""
import argparse
import json
from collections import defaultdict

import numpy as np

import focus_context as control
import v06_long as long
from v06_sustain import RATE, MS, START, data, need

WINDOW = 200*MS
HANN = np.hanning(WINDOW)
F = np.fft.rfftfreq(WINDOW, 1/RATE)
ALL = (40 <= F) & (F <= 5000)
ORDERS = (2, 3, 5)


def measure(signal, key):
    x = np.asarray(signal, dtype=float)
    need(x.shape == (WINDOW,) and np.isfinite(x).all(), 'Missing or nonfinite window')
    power = abs(np.fft.rfft(x*HANN))**2
    band = power[ALL].sum()
    rms = np.mean(x*x)
    need(band > 0 and rms > 0, 'No energy')
    root = 440*2**((key-69)/12)
    return dict(db=float(10*np.log10(rms)), **{
        'h'+str(h):float(100*power[ALL & (abs(F-root*h) <= 15)].sum()/band)
        for h in (1, *ORDERS)})


def natural():
    # Same 48 nonoverlapping windows on each real attack. Check label
    # clearance at the end. Keep low-level windows identifiable.
    for card,keys in [('N01',[36]*15),('P05',[48,55,64])]:
        ref,x,_ = data(card)
        need([t['key'] for t in ref['notes']] == keys and ref['split']=='development'
             and ref['rate']==RATE, 'Wrong source')
        for t in ref['notes']:
            for ms in range(500, 10_000, 200):
                start = t['on']+ms*MS
                need(start+WINDOW < t['offLo'], 'Too close to release')
                yield dict(source=t['id'], key=t['key'], ms=ms,
                           **measure(x[start:start+WINDOW], t['key']))


def edits():
    # End 20 ms before even the upper string's pre-roll. Reconstruct
    # a whole scored packet per condition and verify its input hash.
    prior = {(r['condition'],tuple(r['key'])):r['pcm'] for r in control.verify()
             if r['rate']==RATE}
    for i in range(15):
        pos = long.PICK+i*107-START-20*MS
        need(pos-WINDOW > long.CHANGE+1200*MS, 'Outside plateau')
        done = set()
        for name,key,x,ref,full in control.paired(i):
            if key[2:] != (-6,'upper-first'):
                continue
            trial = [(name,x)]
            if name=='plain':
                trial.append(('matching',full))
            for label,y in trial:
                need(control.encode(y)==prior[label,key] and
                     pos < ref['notes'][1]['on']-START, 'Different input or timing')
                done.add((key[1],label))
                yield dict(source=ref['notes'][0]['id'], order=key[1], condition=label,
                           start=pos-WINDOW, **measure(y[pos-WINDOW:pos], 36))
        need(len(done)==8, 'Incomplete bass series')


def records():
    ref, trials = list(natural()),list(edits())
    need(len(ref)==18*48 and len(trials)==15*8, 'Missing observations')
    return dict(original=ref, edits=trials)


def report(results):
    print('source / order / windows / minimum dBFS / median H1 % / min, median, max selected % / >=90%')
    sets=defaultdict(list)
    for r in results['original']:
        for h in ORDERS:
            sets[str(r['key']),h].append(r)
    for r in results['edits']:
        sets[r['condition'],r['order']].append(r)
    for (name,h),rows in sets.items():
        target=np.array([r['h'+str(h)] for r in rows])
        first=np.median([r['h1'] for r in rows])
        values=[min(r['db'] for r in rows), first, target.min(), np.median(target), target.max()]
        print(name,h,len(rows),*(round(float(v),2) for v in values),int(sum(target>=90)))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--json',action='store_true')
    results=records()
    if ap.parse_args().json:
        print(json.dumps(results, allow_nan=False))
    else:
        report(results)
