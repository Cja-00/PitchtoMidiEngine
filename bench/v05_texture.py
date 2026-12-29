"""A new low string under a four-note development chord, with and without a re-pick.

Use only the recorded mono P02 and N01 attacks. Keep the attack labels
and a common gain for all related mixes. Store scores, hashes and events
locally. No per-source signal or annotation enters the replay process.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import struct

import numpy as np
from phase6_score import at, until, validate
from phase6_surge import convert
from v04_initial import replay_batch
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, annotate, decode, delivered,
                      digest, folder, sha, source, stamp, write)
from v05_held import bed
from v05_intervals import move

LEAD = 200 * MS + 13
LEVELS = (0, -9)
INTERVALS = (0, 75, 94, 125, 180)
PAIRS = {'original': ((0, 1), (4, 6)), 'varied': ((5, 7), (8, 9))}


def ringing(data, group):
    ref, di, _ = data
    notes = [n for n in ref['notes'] if n.get('group') == f'chord-{group}']
    if (ref['card'] != 'P02' or ref['split'] != 'development' or
            sorted(n['key'] for n in notes) != [48, 55, 64, 71]):
        raise ValueError('Wrong four-note chord')
    begin = notes[0]['on']-LEAD
    target = notes[-1]['on']-begin+436*MS
    stop = target+560*MS
    if begin < 0 or begin+stop > min(n['offLo'] for n in notes):
        raise ValueError('Crossed another release')
    out = np.zeros(stop+260*MS, dtype='<f4')
    out[:stop] = di[begin:begin+stop]
    out[:8*MS] *= np.linspace(0, 1, 8*MS)
    out[stop-8*MS:stop] *= np.linspace(1, 0, 8*MS)
    marked = []
    for n in notes:
        high = dict(id=n['id'], key=n['key'], initial=n['initial'], group=n['group'],
                    on=n['on']-begin, lo=n['lo']-begin, hi=n['hi']-begin,
                    off=stop, offLo=stop-8*MS, offHi=stop, endType='gate', style=n['style'],
                    confidence='imposed', excerpt=[begin, begin+stop],
                    curve=[[t-begin,p] for t,p in n['curve'] if t<begin+stop])
        marked.append(high)
    return out, dict(card='P02', split='development-derivative', rate=RATE, frames=len(out),
                     notes=marked, group=group, target=target, stop=stop, gate=target+385*MS)


def mixes(data, group, combos, levels, intervals, cut_after=None):
    high, ref = ringing(data['P02'], group)
    ref['cutAfter'] = cut_after
    if cut_after is not None:
        if cut_after not in (0, 145):
            raise ValueError('Unknown upper cutoff')
        end = ref['target']+cut_after*MS
        high[end-8*MS:end] *= np.linspace(1, 0, 8*MS)
        high[end:] = 0
        ref['stop'] = end
        for n in ref['notes']:
            n.update(off=end, offLo=end-8*MS, offHi=end,
                     curve=[[t,p] for t,p in n['curve'] if t<end],
                     excerpt=[n['excerpt'][0], n['excerpt'][0]+end])

    def check(audio, extra, pair, level, gap):
        signal = audio * np.float32(.62)
        if not np.isfinite(signal).all() or np.max(np.abs(signal))>=1:
            raise ValueError('Invalid mono input')
        r = dict(ref, notes=ref['notes']+extra, pair=pair, level=level, gap=gap, gain=.62)
        validate(r)
        return signal, r

    dry, hold = check(high, [], None, None, None)
    yield dry, hold
    for a,b in combos:
        for level in levels:
            single = None
            for gap in sorted(set(intervals) | {0}):
                mixture = high.copy()
                lows = []
                for j, index in enumerate((a,b) if gap else (a,)):
                    t = ref['target']+j*gap*MS
                    off = ref['gate'] if j or not gap else t+gap*MS
                    start = t-200*MS
                    x,n = bed(data['N01'], index, False, off-start)
                    if n['key']!=36 or n['hi']+start>off-8*MS or n['lo']<188*MS:
                        raise ValueError('Cut into a labelled C2 attack')
                    # Do not import the whole preceding room-noise floor a
                    # second time, or move the earlier pick in the repeat.
                    x[:182*MS] = 0
                    x[182*MS:188*MS] *= np.linspace(0, 1, 6*MS)
                    mixture[start:off] += x*np.float32(10**(level/20.))
                    lows.append(move(n,start,off,n['id']))
                audio, r = check(mixture, lows, f'{a}-{b}', level, gap)
                if not gap and not np.array_equal(audio[:t-18*MS], dry[:t-18*MS]):
                    raise ValueError('Chord prefix changed')
                if not gap:
                    single = audio
                elif not np.array_equal(single[:t-18*MS], audio[:t-18*MS]):
                    raise ValueError('First pick changed')
                if gap in intervals:
                    yield audio, r


def evaluate(ref, events, frames, rate):
    def tick(t):
        return (t*RATE+rate-1)//rate
    decoded = decode((tick(a),tick(d),*v) for a,d,*v in delivered(events,frames))
    score = annotate(ref, decoded)
    voices = {v['seq']:v for v in decoded[0]}
    high, low = score['matched'][:4], score['matched'][4:]
    t, gate, end = (ref[k] for k in ('target','gate','stop'))

    def here(n, point):
        if not n['hit']:
            return False
        v = voices[n['seq']]
        return v['on'] <= point < until(v) and abs(at(v,point)-n['key']) <= .5

    def picked(n):
        return bool(n['hit'] and n['ms']<=80 and n['beforeOff'] and not n['wrong'])

    tests = (t-20*MS, t+45*MS, t+115*MS, t+245*MS, gate-15*MS, gate+105*MS, end-15*MS)
    tests = sorted(set(u for u in tests if u<=end-15*MS))
    prior = sum(here(n,tests[0]) for n in high)
    kept = sum(all(here(n,u) for u in tests) for n in high)
    first = bool(low and picked(low[0]))
    second = len(low)==2 and picked(low[1])
    attacks = sum(picked(n) for n in low)
    stop = bool(low and here(low[-1],gate-15*MS) and
                until(voices[low[-1]['seq']])<=gate+80*MS)
    end_ok = all(here(n,end-15*MS) and until(voices[n['seq']])<=end+80*MS for n in high)
    clean = (kept==4 and end_ok and attacks==len(low) and (not low or stop) and
             not score['fp'] and not score['open'])
    return dict(prior=prior, kept=kept, first=first, second=second, hits=attacks, n=len(low),
                by30=sum(picked(n) and n['ms']<=30 for n in low),
                by40=sum(picked(n) and n['ms']<=40 for n in low),
                stop=stop, endOk=end_ok, fp=score['fp'], open=score['open'],
                merged=score['merged'], clean=bool(clean)), score


def trials(data,args):
    for group in args.groups:
        cases = mixes(data,group,PAIRS[args.sources],args.levels,args.intervals,args.cut_after)
        for audio,ref in cases:
            for rate in args.rates:
                x = convert(audio,rate)
                if not np.isfinite(x).all() or np.max(abs(x))>=1:
                    raise ValueError('Invalid resampling')
                info = {k:ref[k] for k in ('group','pair','level','gap','cutAfter')}
                info.update(rate=rate, frames=len(x), pcm=digest(x.tobytes()))
                packet = struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                yield info,ref,packet


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--rates', nargs='+', type=int, choices=(RATE,44100), default=[RATE,44100])
    ap.add_argument('--groups', nargs='+', type=int, choices=range(1,7), default=list(range(1,7)))
    ap.add_argument('--levels', nargs='+', type=int, choices=LEVELS, default=list(LEVELS))
    ap.add_argument('--intervals', nargs='+', type=int, choices=INTERVALS, default=list(INTERVALS))
    ap.add_argument('--sources', choices=tuple(PAIRS), default='original')
    ap.add_argument('--cut-after', type=int, choices=(0,145))
    ap.add_argument('--flags', nargs='+', type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build) or
            any(f is not None and not 0<=f<=0x7fffffff for f in args.flags) or
            any(len(set(a))!=len(a) for a in (args.flags,args.rates,args.groups,args.levels,args.intervals))):
        ap.error('Invalid settings')
    data = {name:source(name) for name in ('P02','N01')}
    run_trials(data,args,trials,evaluate,__file__)


def run_trials(data,args,cases,measure,script):
    exe = OUT.parent/args.build/'replay-native.exe'
    prior = OUT.parent/'v04-articulate'/'replay-native.exe'
    dest = folder(args.name)
    run = dict(start=stamp(), setup=vars(args), script=sha(Path(script)), control=sha(prior),
               binary=sha(exe), helpers={n:sha(Path(__file__).with_name(n)) for n in
                                        ('v05_held.py','v05_intervals.py','v05_texture.py',
                                         'v05_layers.py','v05_motion.py','v05_eval.py')},
               sources={k:v[2] for k,v in data.items()}, rows=[], traces={})
    group = []
    def flush():
        first = len(run['rows'])//len(args.flags)
        for flag in args.flags:
            player = prior if flag==ARTICULATE else exe
            events = replay_batch(player, b''.join(p for _,_,p in group), flag)
            if sha(prior)!=run['control'] or sha(exe)!=run['binary']:
                raise ValueError('Binary changed')
            name = f'{first}-{flag}.json.gz'
            out = []
            for i, ((info,ref,_), ev) in enumerate(zip(group,events,strict=True)):
                values, score = measure(ref,ev,info['frames'],info['rate'])
                run['rows'].append(dict(**info,**values,trace=name,index=i,flags=flag))
                out.append(dict(reference=ref,events=ev,score=score))
            (dest/name).write_bytes(gzip.compress(json.dumps(out,allow_nan=False).encode(),mtime=0))
            run['traces'][name] = sha(dest/name)
        write(dest/'run.json',run)
        print('through',first+len(group),flush=True)
        group.clear()
    for x in cases(data,args):
        group.append(x)
        if len(group)==16:
            flush()
    if group:
        flush()
    if not run['rows']:
        raise ValueError('No chord trials')
    run['end'] = stamp()
    write(dest/'run.json',run)


if __name__ == '__main__':
    main()
