"""Test a ringing, stopped or re-picked low C under a real octave or twelfth.

Private development derivatives. The second input is either a recorded C3,
a recorded G3 or silence. Only the final mono channel goes to the player.
"""
import argparse
import gzip
import json
from pathlib import Path
import re

import numpy as np

from phase6_score import at, until, validate
from phase6_surge import convert
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, annotate, decode, delivered,
                      digest, folder, replay, sha, source, stamp, write)
from v05_held import bed


ATTACK = 1097 * MS + 27
END = ATTACK + 525 * MS
FRAMES = END + 275 * MS
CHANGES = {'held': None, 'before': -29, 'together': 0, 'after': 31, 'repick': -16, 'return': 19}


def move(note, shift, stop, identity):
    return dict(note, id=identity, on=shift+note['on'], hi=shift+note['hi'], lo=shift+note['lo'],
                off=stop, offLo=stop-8*MS, offHi=stop,
                curve=[[t+shift,p] for t,p in note['curve'] if t+shift<stop])


def variants(group):
    if group == 'original':
        high = [(name,i) for name in ('N02','P05') for i in (0,1)]
        return [(i,i,high) for i in range(2)]
    if group == 'varied':
        first, stop, h, count = 2, 8, 2, 3
    elif group == 'extension':
        first, stop, h, count = 8, 15, 8, 2
    else:
        raise ValueError('Unknown development source group')
    return [(i,i+1 if i+1<stop else first,
             [('N02',h+2*((i-first)%count)+j) for j in (0,1)]) for i in range(first,stop)]


def pair(data, root, change, high, level, other=None, gain_db=0):
    if other is None:
        other = root
    if (change not in CHANGES or root not in range(15) or other not in range(15)
            or level not in (0,-9) or gain_db not in (0,-3)):
        raise ValueError('Unknown condition')
    samples = np.zeros(FRAMES, dtype='<f4')
    gap = CHANGES[change]
    stop = END if gap is None else ATTACK + gap*MS
    low, n = bed(data['N01'], root, False, stop)
    if n['key'] != 36:
        raise ValueError('Expected C2')
    notes = [n]
    samples[:stop] = low
    if change in ('repick', 'return'):
        shift = stop - 200*MS
        x, new = bed(data['N01'], other, False, END-shift)
        if new['key'] != 36:
            raise ValueError('Expected a low C re-pick')
        # Retain the recorded contact in the final 18 ms before the label.
        x[:182*MS] = 0
        x[182*MS:188*MS] *= np.linspace(0,1,6*MS)
        samples[shift:END] += x
        notes.append(move(new, shift, END, new['id']+'-again'))
    if high:
        name, index = high
        shift = ATTACK - 200*MS
        x, upper = bed(data[name], index, False, END-shift)
        if upper['key'] not in (48,55):
            raise ValueError('Expected C3 or G3')
        samples[shift:END] += x*np.float32(10**(level/20.))
        notes.append(move(upper, shift, END, upper['id']))
    # Use a single gain for every member of the extension cohort including
    # its silence and solo controls. Never normalise by the individual peak.
    if gain_db:
        samples *= np.float32(10**(gain_db/20.))
    if np.max(abs(samples)) >= 1 or not np.isfinite(samples).all():
        raise ValueError('Invalid source mix')
    ref = dict(rate=RATE, card='N01', frames=FRAMES, notes=sorted(notes,key=lambda n:n['on']),
               split='development-derivative', change=change, level=level, root=root)
    validate(ref)
    return samples, ref


def evaluate(ref, raw, rate, frames):
    def orig(t):
        return (t*RATE + rate-1)//rate
    rows = decode((orig(u),orig(d),*v) for u,d,*v in delivered(raw['events'],frames))
    score = annotate(ref, rows)
    notes = score['matched']
    live = {v['seq']:v for v in rows[0]}
    first = notes[0]
    second = next((m for m in notes if m['id'].endswith('-again')), None)
    high = next((m for m in notes if m['key'] in (48,55)), None)

    def holds(m, t):
        if not m['hit']:
            return False
        v = live[m['seq']]
        return v['on'] <= t < until(v) and abs(at(v,t)-m['key']) <= .5

    def start(m):
        return m['hit'] and m['ms'] <= 80 and m['beforeOff']

    check = ATTACK+130*MS
    gate = first['off']
    prior = holds(first, min(gate-15*MS, ATTACK-15*MS))
    if ref['change'] == 'held':
        bass = prior and holds(first,check)
    else:
        stopped = prior and gate-15*MS <= until(live[first['seq']]) <= gate+80*MS
        bass = stopped and (second is None or (start(second) and holds(second,check)))
    valid = high is not None and start(high)
    upper = valid and holds(high,check)
    clean = bass and (high is None or upper) and score['fp'] == score['open'] == 0
    return dict(key=high['key'] if high else 0, prior=prior, bass=bass, by80=valid,
                by40=valid and high['ms']<=40, stable=upper, clean=clean,
                fp=score['fp'], early=score['early'], open=score['open']), score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates', nargs='+', type=int, choices=[RATE,44100], default=[RATE,44100])
    ap.add_argument('--flags', nargs='+', type=lambda v: None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    ap.add_argument('--sources', choices=['original','varied','extension'], default='original',
                    help='Re-use same strike or pair distinct recorded low-C attacks')
    ap.add_argument('--changes', nargs='+', choices=list(CHANGES), default=list(CHANGES))
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build)
            or any(f is not None and not 0<=f<=0x7fffffff for f in args.flags)
            or any(len(x)!=len(set(x)) for x in (args.flags,args.rates,args.changes))):
        ap.error('Invalid or repeated condition')
    exe = OUT.parent/args.build/'replay-native.exe'
    prior = OUT.parent/'v04-articulate'/'replay-native.exe'
    dest = folder(args.name)
    data = {name:source(name) for name in ('N01','N02','P05')}
    meta = dict(start=stamp(), setup=vars(args), binary=sha(exe), control=sha(prior),
                script=sha(Path(__file__)), helper=sha(Path(__file__).with_name('v05_held.py')),
                sources={k:v[2] for k,v in data.items()}, rows=[])
    meta['mixGainDb'] = -3 if args.sources == 'extension' else 0
    for root, other, uppers in variants(args.sources):
        groups = [(None,0)] + [(q,level) for q in uppers for level in (0,-9)]
        for change in args.changes:
            for high, level in groups:
                mono, ref = pair(data,root,change,high,level,other,meta['mixGainDb'])
                label = 'solo' if high is None else high[0]+str(high[1])
                for rate in args.rates:
                    x = convert(mono,rate)
                    if np.max(abs(x))>=1 or not np.isfinite(x).all():
                        raise ValueError('Clipping or non-finite conversion')
                    pcm = digest(x.tobytes())
                    for f in args.flags:
                        raw, _ = replay(prior if f==ARTICULATE else exe,x,f,rate=rate)
                        if sha(exe)!=meta['binary'] or sha(prior)!=meta['control']:
                            raise ValueError('Binary changed')
                        row, score = evaluate(ref,raw,rate,len(x))
                        name = f'{root}-{change}-{label}-{level}-{rate}-{f}.json.gz'
                        path = dest/name
                        packet = json.dumps(dict(reference=ref,raw=raw,score=score),allow_nan=False).encode()
                        path.write_bytes(gzip.compress(packet,compresslevel=2,mtime=0))
                        meta['rows'].append(dict(root=root,other=other,change=change,high=label,level=level,rate=rate,
                                                 flags=f,name=name,trace=sha(path),pcm=pcm,**row))
            write(dest/'run.json',meta)
            for f in args.flags:
                trials = [t for t in meta['rows'] if t['root']==root and t['change']==change and t['flags']==f]
                print(root,change,f,len(trials),
                      {k:sum(t[k] for t in trials) for k in ('prior','bass','by80','stable','clean','fp','open')},
                      flush=True)
    meta['end'] = stamp()
    write(dest/'run.json',meta)


if __name__ == '__main__':
    main()
