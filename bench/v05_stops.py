"""Private lower-voice release and replacement controls during a picked line.

Use the same two mono sources as v05_held. At three places either damp
the recorded lower note or damp and replay its actual attack. The upper
input remains exactly the same. There is no hard-coded release timer in
the detector. These deliberate edits test behaviour at known boundaries.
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
from v05_held import bed, CASES, upper


LOWERS = tuple(CASES)[1:6]
CUTS = (9, 20, 30)


def edits(data, interval, choices, cuts):
    high, notes, end = upper(data['P04'],data['N01'],interval)
    for case in choices:
        file, index, moving = CASES[case]
        if moving:
            raise ValueError('Use a recorded stationary hold')
        lower, n = bed(data[file], index, False, end)
        for cut in cuts:
            # Straddle the next high pick at three different offsets.
            t = notes[cut]['on'] + {9:-11,20:19,30:36}[cut] * MS
            stop = t - 8*MS
            low = lower.copy()
            low[stop:t] *= np.linspace(1, 0, t-stop)
            low[t:] = 0
            old = dict(n, off=t, offLo=stop, offHi=t,
                       curve=[(a,p) for a,p in n['curve'] if a<t])
            for again in (False, True):
                signal = high.copy()
                signal[:end] += low
                labels = [old, *notes]
                if again:
                    # Retain 12 ms of pre-pick context under a short fade.
                    w = 12*MS
                    part = lower[n['on']-w:n['on']+end-t].copy()
                    part[:w] *= np.linspace(0, 1, w)
                    part[-8*MS:] *= np.linspace(1, 0, 8*MS)
                    signal[t-w:end] += part
                    d = t - n['on']
                    labels.append(dict(n,id=n['id']+'-again',on=t,lo=n['lo']+d,hi=n['hi']+d,
                                       curve=[(a+d,p) for a,p in n['curve'] if a+d<end]))
                if not np.isfinite(signal).all() or np.max(abs(signal)) >= 1:
                    raise ValueError('Invalid mono signal')
                ref = dict(card='P04', frames=len(signal), rate=RATE, split='development-derivative',
                           notes=sorted(labels,key=lambda v:v['on']), interval=interval,
                           case=case, cut=cut, again=again, stop=t)
                validate(ref)
                yield signal, ref


def measure(ref, events, rate, frames):
    def src(t):
        return (t * RATE + rate - 1) // rate
    decoded = decode((src(a), src(b), *rest) for a,b,*rest in delivered(events,frames))
    score = annotate(ref, decoded)
    voices = {v['seq']:v for v in decoded[0]}
    old = score['matched'][0]
    t = ref['stop']
    key = ref['notes'][0]['key']
    kept = old['hit'] and until(voices[old['seq']]) >= t-15*MS
    delay = (until(voices[old['seq']])-t)/MS if old['hit'] else None
    done = kept and delay <= 80
    new = next((m for m in score['matched'] if m['id'].endswith('-again')), None)
    repeated = new is not None and new['hit'] and new['ms'] <= 80 and not new['wrong']
    sounding = [v for v in decoded[0] if v['on'] <= t+120*MS < until(v) and abs(at(v,t+120*MS)-key) <= .5]
    correct = (repeated and len(sounding)==1 and sounding[0]['seq']==new['seq']
               if ref['again'] else not sounding)
    clean = bool(done and correct)
    picks = sum(m['hit'] and m['ms'] <= 30 and m['beforeOff'] for m in score['matched']
                if m['id'].startswith('P04-'))
    return dict(first=old['hit'], kept=kept, stop=done, delay=delay, repeat=repeated,
                correct=correct, clean=clean, by30=picks, fp=score['fp'], open=score['open']), score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--cases', choices=LOWERS, nargs='+', default=list(LOWERS))
    ap.add_argument('--cuts', type=int, nargs='+', choices=CUTS, default=list(CUTS))
    ap.add_argument('--rates', type=int, nargs='+', choices=(44100,48000), default=[48000,44100])
    ap.add_argument('--intervals', type=int, nargs='+', choices=(62,78,94), default=[62,94])
    ap.add_argument('--flags', type=lambda v:None if v=='default' else int(v), nargs='+',
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build)
            or any(f is not None and not 0 <= f <= 0x7fffffff for f in args.flags)
            or any(len(k)!=len(set(k)) for k in (args.cases,args.cuts,args.rates,args.intervals,args.flags))):
        ap.error('Invalid or duplicate condition')
    exe = OUT.parent / args.build / 'replay-native.exe'
    prior = OUT.parent / 'v04-articulate' / 'replay-native.exe'
    data = {name:source(name) for name in ('N01','N02','P04','P05')}
    root = folder(args.name)
    meta = dict(start=stamp(), setup=vars(args), script=sha(Path(__file__)), binary=sha(exe),
                control=sha(prior), sources={c:r[2] for c,r in data.items()}, rows=[])
    for interval in args.intervals:
        for mono, ref in edits(data, interval, args.cases, args.cuts):
            for rate in args.rates:
                x = convert(mono, rate)
                if not np.isfinite(x).all() or np.max(abs(x)) >= 1:
                    raise ValueError('Invalid conversion')
                for f in args.flags:
                    player = prior if f == ARTICULATE else exe
                    record, _ = replay(player, x, f, rate=rate)
                    row, score = measure(ref, record['events'], rate, len(x))
                    if sha(prior) != meta['control'] or sha(exe) != meta['binary']:
                        raise ValueError('Changed replay')
                    key = f"{ref['case']}-{interval}-{ref['cut']}-{int(ref['again'])}-{rate}-{f}"
                    path = root / (key + '.json.gz')
                    payload = json.dumps(dict(reference=ref,raw=record,score=score),allow_nan=False).encode()
                    path.write_bytes(gzip.compress(payload,compresslevel=2,mtime=0))
                    meta['rows'].append(dict(case=ref['case'],interval=interval,cut=ref['cut'],
                                             again=ref['again'],rate=rate,flags=f,name=path.name,
                                             pcm=digest(x.tobytes()),trace=sha(path),**row))
                    write(root / 'run.json',meta)
                    print(key,row['clean'],row['delay'],row['by30'],row['fp'],flush=True)
    meta['end'] = stamp()
    write(root / 'run.json',meta)


if __name__ == '__main__':
    main()
