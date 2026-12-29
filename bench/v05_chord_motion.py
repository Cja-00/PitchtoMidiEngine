"""Diagnostic motion of one already assigned ID in a five-note development mix.

Use the same single recordings and levels as v05_layers. Retiming applies
to one held tone after the low string enters. Only the mono buffer reaches
the detector. These imposed gestures are not annotated human bends.
"""
import argparse
import re
import struct

import numpy as np
from phase6_score import intended, until, validate
from phase6_surge import convert
from v05_eval import (ARTICULATE, BUILD, MS, RATE, annotate, decode, delivered,
                      digest, source)
from v05_held import shifted
from v05_layers import LAYERS, ROOTS, add_note
from v05_motion import examine, speed, GRID
from v05_texture import run_trials


KEYS = (36,48,55,64,81)
PROFILES = ('flat','rise','fast','down','vibrato')
BASSES = ('low','strong','light')


def part(data, descriptor, time, stop, start, profile):
    name, k, key = descriptor
    mark = add_note(data,np.zeros(stop,dtype='<f4'),descriptor,time,stop)
    n = data[name][0]['notes'][k]
    raw = data[name][1]
    left = mark['excerpt'][0]
    begin = left+time-n['on']
    amount = stop-begin
    positions, delta = speed(amount+800*MS,start-begin,profile)
    positions = positions[:amount]+left
    if positions[-1]+17>=n['offLo']:
        raise ValueError('Motion reaches the source release')
    y = shifted(raw,positions)
    y[:6*MS] *= np.linspace(0,1,6*MS)
    y[-8*MS:] *= np.linspace(1,0,8*MS)
    local = np.arange(time-begin,amount,GRID)
    curve = intended(n,positions[local])+delta[local]
    mark.update(style=profile,excerpt=[left,int(np.ceil(positions[-1]))+1],
                curve=[[int(u)+begin,float(p) if np.isfinite(p) else None]
                       for u,p in zip(local,curve,strict=True)])
    return begin,y,mark


def mixes(data,group,root,profiles,keys):
    if group not in range(1,4) or root not in BASSES:
        raise ValueError('Unknown chord or bass')
    spacing, sources = LAYERS[group-1]
    first = 200*MS+13
    t = first+(spacing*3+228)*MS
    start, gate, stop = t+100*MS,t+690*MS,t+734*MS
    offsets = [first+i*spacing*MS for i in range(4)]+[t]
    cache = {}
    def build(moving,profile):
        signal = np.zeros(stop+250*MS,dtype='<f4')
        notes = []
        for i,desc in enumerate((*sources,ROOTS[root])):
            action = profile if desc[2]==moving else 'flat'
            if (i,action) not in cache:
                cache[i,action] = part(data,desc,offsets[i],gate if i==4 else stop,start,action)
            begin,y,n = cache[i,action]
            signal[begin:begin+len(y)] += y
            notes.append(n)
        signal *= np.float32(.55)
        r = dict(card='motion',split='development-derivative',rate=RATE,frames=len(signal),
                 notes=notes,group=group,root=root,target=t,start=start,gate=gate,
                 moving=moving,profile=profile,gain=.55)
        validate(r)
        return signal,r
    base,ref = build(0,'flat')
    if 'flat' in profiles:
        yield base,ref
    for profile in profiles:
        if profile=='flat':
            continue
        for key in keys:
            if key not in KEYS or profile not in PROFILES:
                raise ValueError('Unknown motion')
            audio,r = build(key,profile)
            if not np.array_equal(base[:start],audio[:start]):
                raise ValueError('Changed prefix')
            yield audio,r


def evaluate(ref, events, frames, rate):
    def tick(t):
        return (t*RATE+rate-1)//rate
    decoded = decode((tick(a),tick(d),*v) for a,d,*v in delivered(events,frames))
    score = annotate(ref, decoded)
    voices = {v['seq']:v for v in decoded[0]}
    times = np.arange(ref['start'],ref['gate']-15*MS,GRID)
    present = sum(((v['on']<=times)&(times<until(v))).astype(int) for v in decoded[0])
    good = np.ones(len(times),dtype=bool)&(present==len(KEYS))
    kept = prior = moved = others = n = other_n = ends = 0
    details = []
    for m,note in zip(score['matched'],ref['notes'],strict=True):
        result,ok = examine(note,m,voices,times)
        details.append(dict(result,key=note['key']))
        good &= ok
        kept += int(result['kept'])
        prior += int(result['measured'][0] is not None)
        if m['hit']:
            off = until(voices[m['seq']])
            ends += int(note['off']-15*MS<=off<=note['off']+80*MS)
        if note['key']==ref['moving']:
            moved += result['ok']
            n += result['n']
        else:
            others += result['ok']
            other_n += result['n']
    score['motion'] = details
    return dict(n=n,correct=moved,other=others,otherN=other_n,kept=kept,prior=prior,
                good=int(good.sum()),points=len(good),ends=ends,fp=score['fp'],
                open=score['open']),score


def trials(data,args):
    for group in args.groups:
        for root in args.roots:
            for audio,r in mixes(data,group,root,args.profiles,args.keys):
                for rate in args.rates:
                    x = convert(audio,rate)
                    if not np.isfinite(x).all() or np.max(abs(x))>=1:
                        raise ValueError('Bad resampled input')
                    info = dict(group=group,root=root,profile=r['profile'],moving=r['moving'],
                                rate=rate,frames=len(x),pcm=digest(x.tobytes()))
                    packet = struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                    yield info,r,packet


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--rates',nargs='+',type=int,choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument('--groups',nargs='+',type=int,choices=(1,2,3),default=[1,2,3])
    ap.add_argument('--profiles',nargs='+',choices=PROFILES,default=list(PROFILES))
    ap.add_argument('--roots',nargs='+',choices=BASSES,default=list(BASSES))
    ap.add_argument('--keys',nargs='+',type=int,choices=KEYS,default=list(KEYS))
    ap.add_argument('--flags',nargs='+',type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build) or
            any(f is not None and not 0<=f<=0x7fffffff for f in args.flags) or
            any(len(set(a))!=len(a) for a in (args.flags,args.rates,args.groups,args.roots,
                                               args.keys,args.profiles))):
        ap.error('Invalid settings')
    data = {name:source(name) for name in ('P01','P05','N01','N02')}
    run_trials(data,args,trials,evaluate,__file__)


if __name__ == '__main__':
    main()
