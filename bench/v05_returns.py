"""Private short second picks and upper-first damping with a continuing C2.

All taps are from the same four development attacks as v05_intervals.
These imposed envelopes measure a specific failure mode and are not fresh
guitar takes. The default gate mutes the upper note before the bass.
The paired damping check can use the same prefix and let that note ring.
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
from v05_intervals import ATTACK, END, FRAMES, move


SPACING = (0,62,94,125,180)
DAMP = ATTACK+330*MS


def sequence(data, root, high, level, interval, *, stop_at=DAMP, next_high=None):
    if stop_at not in (ATTACK+252*MS,DAMP,ATTACK+405*MS,END) or (not interval and next_high):
        raise ValueError('Invalid release or second attack')
    if interval not in SPACING or level not in (0,-9) or root not in (0,1):
        raise ValueError('Unknown variant')
    signal = np.zeros(FRAMES,dtype='<f4')
    low, bass = bed(data['N01'],root,False,END)
    if bass['key']!=36:
        raise ValueError('Expected C2')
    signal[:END] = low
    labels = [bass]
    name,index = high
    times = [ATTACK,ATTACK+interval*MS] if interval else [ATTACK]
    for j,t in enumerate(times):
        stop = stop_at if j==len(times)-1 else times[j+1]
        if j and next_high:
            name,index = next_high
        start = t-200*MS
        x,note = bed(data[name],index,False,stop-start)
        if note['key'] not in (48,55):
            raise ValueError('Expected a real octave or twelfth')
        if note['hi']-note['on']>stop-t-8*MS or (j and note['key']!=labels[1]['key']):
            raise ValueError('Invalid separation or changed pitch')
        if j:
            x[:182*MS] = 0
            x[182*MS:188*MS] *= np.linspace(0,1,6*MS)
        signal[start:stop] += x*np.float32(10**(level/20.))
        labels.append(move(note,start,stop,note['id']+('-again' if j else '')))
    if not np.isfinite(signal).all() or np.max(abs(signal))>=1:
        raise ValueError('Invalid pair')
    ref = dict(rate=RATE,card='N01',split='development-derivative',frames=FRAMES,
               interval=interval,level=level,notes=labels)
    validate(ref)
    return signal,ref


def evaluate(ref,events,frames,rate):
    def tick(t):
        return (t*RATE+rate-1)//rate
    d = decode((tick(u),tick(v),*e) for u,v,*e in delivered(events,frames))
    score = annotate(ref,d)
    bass,*high = score['matched']
    voices = {x['seq']:x for x in d[0]}

    def held(m,t):
        if not m['hit']:
            return False
        v = voices[m['seq']]
        return v['on']<=t<until(v) and abs(at(v,t)-m['key'])<=.5

    def picked(m):
        return m['hit'] and m['ms']<=80 and m['beforeOff'] and not m['wrong']

    last = high[-1]
    gate = ref['notes'][-1]['off']
    together = gate==END
    checkpoint = min(END-15*MS, gate+120*MS)
    kept = all(held(bass,t) for t in [ATTACK-15*MS, *(m['on']+40*MS for m in high), checkpoint])
    release = (until(voices[last['seq']])-gate)/MS if last['hit'] else None
    stop = held(last,gate-15*MS) and release<=80
    no_top = not any(v['on']<=checkpoint<until(v) and v['seq']!=bass.get('seq') for v in d[0])
    first = picked(high[0])
    second = len(high)==2 and picked(last)
    tail = stop and (held(last,checkpoint) if together else no_top)
    clean = first and (len(high)==1 or second) and tail and kept and not score['fp'] and not score['open']
    return dict(key=high[0]['key'],kept=kept,first=first,again=second,release=release,
                later=held(last,gate-15*MS),stop=stop,quiet=no_top,clean=clean,fp=score['fp'],
                merged=score['merged'],open=score['open']),score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates',nargs='+',type=int,choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument('--intervals',nargs='+',type=int,choices=SPACING,default=list(SPACING))
    ap.add_argument('--flags',nargs='+',type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build) or
            any(f is not None and not 0<=f<=0x7fffffff for f in args.flags) or
            any(len(set(a))!=len(a) for a in (args.flags,args.intervals,args.rates))):
        ap.error('Invalid settings')
    dest = folder(args.name)
    player = OUT.parent/args.build/'replay-native.exe'
    control = OUT.parent/'v04-articulate'/'replay-native.exe'
    data = {name:source(name) for name in ('N01','N02','P05')}
    header = dict(start=stamp(),setup=vars(args),binary=sha(player),control=sha(control),
                  script=sha(Path(__file__)),helpers={p:sha(Path(__file__).with_name('v05_'+p+'.py'))
                                                    for p in ('held','intervals')},
                  sources={c:r[2] for c,r in data.items()},rows=[])
    for gap in args.intervals:
        for low in (0,1):
            for name,k,level in ((n,k,g) for n in ('N02','P05') for k in (0,1) for g in (0,-9)):
                mono,ref = sequence(data,low,(name,k),level,gap)
                for rate in args.rates:
                    x = convert(mono,rate)
                    if not np.isfinite(x).all() or np.max(abs(x))>=1:
                        raise ValueError('Invalid rate conversion')
                    for flag in args.flags:
                        raw,_ = replay(control if flag==ARTICULATE else player,x,flag,rate=rate)
                        if sha(player)!=header['binary'] or sha(control)!=header['control']:
                            raise ValueError('Changed build')
                        row,s = evaluate(ref,raw['events'],len(x),rate)
                        key = f'{gap}-{low}-{name}{k}-{level}-{rate}-{flag}'
                        path = dest/(key+'.json.gz')
                        body = json.dumps(dict(reference=ref,raw=raw,score=s),allow_nan=False).encode()
                        path.write_bytes(gzip.compress(body,compresslevel=2,mtime=0))
                        header['rows'].append(dict(interval=gap,low=low,high=name+str(k),level=level,rate=rate,
                                                   flags=flag,name=path.name,pcm=digest(x.tobytes()),
                                                   trace=sha(path),**row))
            print(gap,low,'done',len(header['rows']),flush=True)
            write(dest/'run.json',header)
    header['end'] = stamp()
    write(dest/'run.json',header)


if __name__ == '__main__':
    main()
