"""Compare a fast change with a two-note hold starting exactly the same way.

Only the final mono float32 channel goes to native replay. The first input
either continues unchanged or fades over eight milliseconds at the second
attack. Retain separate scores for preserving and releasing that first ID.
All edits stay with the original development DI. These are related tests.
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
from v05_motion import SOURCES

GAPS = (60, 78, 108)
RELEASES = (0, 45, 97, 162)
LEVELS = (-12, -6, 0)
FIRST = 200 * MS + 13
TAIL = 255 * MS
CHECKS = (30, 80, 140, 210)


def cut(data, name, variant):
    c, i, key = SOURCES[name]
    if variant not in range(6):
        raise ValueError('Unknown development pair')
    i += variant * {'N01': 1, 'N02': 2, 'P05': 0}[c]
    ref, x, _ = data[c]
    n = ref['notes'][i]
    start = n['on'] - FIRST
    if ref['split'] != 'development' or n['key'] != key or start < 0:
        raise ValueError('Wrong source')
    end = start + FIRST + max(GAPS)*MS + TAIL
    if end > n['offLo']:
        raise ValueError('Crossed a real release')
    return x[start:end].copy(), n, start


def stem(part, offset, stop, gain):
    audio, note, begin = part
    take = stop - offset
    if take > len(audio) or take < FIRST+8*MS:
        raise ValueError('Outside the recording')
    # Offset the complete lead-in. Never move the marked onset separately.
    x = audio[:take] * np.float32(gain)
    x[:8*MS] *= np.linspace(0, 1, 8*MS)
    x[-8*MS:] *= np.linspace(1, 0, 8*MS)
    shift = offset - begin
    marked = dict(id=note['id'], key=note['key'], initial=note['initial'],
                  on=note['on']+shift, lo=note['lo']+shift, hi=note['hi']+shift,
                  off=stop, offLo=stop-8*MS, offHi=stop, endType='gate', style='pair',
                  confidence='imposed', excerpt=[begin, begin+take],
                  curve=[[t+shift,p] for t,p in note['curve'] if begin<=t<begin+take])
    return x, marked


def cases(parts, first, second, gap, level, release=0):
    if release not in RELEASES:
        raise ValueError('Unknown gate')
    if gap not in GAPS or level not in LEVELS or SOURCES[first][2] == SOURCES[second][2]:
        raise ValueError('Invalid contrast')
    shift = gap*MS
    attack = FIRST+shift
    stop = attack+TAIL
    y, high = stem(parts[second], shift, stop, 1.)
    variants = []
    for together in (True, False):
        gate = stop if together else attack+release*MS
        x, low = stem(parts[first], 0, gate, 10**(level/20.))
        signal = np.zeros(stop + 230*MS, dtype='<f4')
        signal[:gate] = x
        signal[shift:stop] += y
        ref = dict(card=SOURCES[first][0], split='development-derivative', rate=RATE,
                   frames=len(signal), notes=[low, high], together=together,
                   first=first, second=second, gap=gap, level=level, release=release)
        validate(ref)
        variants.append((signal, ref))
    through = attack+(release-8)*MS
    if not np.array_equal(variants[0][0][:through], variants[1][0][:through]):
        raise ValueError('Different early audio')
    peak = max(float(np.abs(s).max()) for s,_ in variants)
    gain = min(1., .86/max(peak, 1.e-6))
    for signal, ref in variants:
        signal *= np.float32(gain)
        if not np.isfinite(signal).all() or np.max(abs(signal))>.87:
            raise ValueError('Invalid mono DI')
        yield signal, dict(ref, gain=gain)


def evaluate(ref, events, rate, frames):
    def orig(t):
        return (t*RATE+rate-1)//rate
    rows = decode((orig(u),orig(d),*v) for u,d,*v in delivered(events,frames))
    score = annotate(ref, rows)
    a, b = score['matched']
    when = b['on']
    live = {v['seq']:v for v in rows[0]}

    def present(m, t):
        if not m['hit']:
            return False
        v = live[m['seq']]
        return v['on'] <= t < until(v) and abs(at(v,t)-m['key']) <= .5

    before = present(a, when-9*MS)
    final = until(live[a['seq']]) if a['hit'] else -1
    stable = before and all(present(a,when+ms*MS) for ms in CHECKS)
    gate = a['off']
    stop = before and present(a,gate-9*MS) and gate-9*MS <= final <= gate+80*MS
    end = stable if ref['together'] else stop
    by80 = bool(b['hit'] and b['beforeOff'] and b['ms']<=80)
    second = by80 and all(present(b,when+ms*MS) for ms in CHECKS[1:])
    clean = end and second and not score['fp'] and not score['open']
    return dict(prior=before, target=end, second=second, by30=by80 and b['ms']<=30,
                by80=by80, fp=score['fp'], open=score['open'], early=score['early'],
                ms=b['ms'], clean=bool(clean), off=(final-when)/MS if a['hit'] else None), score


def trials(parts, args):
    for first in args.first:
        for second in args.second:
            if SOURCES[first][2] == SOURCES[second][2]:
                continue
            for gap in args.gaps:
                for level in LEVELS:
                    for release in args.release:
                        for audio, ref in cases(parts, first, second, gap, level, release):
                            if ref['together'] and (release!=args.release[0] or args.cuts):
                                continue
                            for rate in args.rates:
                                y = convert(audio,rate)
                                if np.max(abs(y))>=1 or not np.isfinite(y).all():
                                    raise ValueError('Invalid resampling')
                                info = dict(first=first, secondName=second, gap=gap, level=level,
                                            together=ref['together'], release=release, rate=rate,
                                            frames=len(y),
                                            pcm=digest(y.tobytes()))
                                yield info, ref, struct.pack('<4i',rate,len(y),13,64)+y.astype('<f8').tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates',nargs='+',type=int,choices=[RATE,44100],default=[RATE,44100])
    ap.add_argument('--flags',nargs='+',type=lambda v: None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    ap.add_argument('--first',nargs='+',choices=list(SOURCES),default=list(SOURCES))
    ap.add_argument('--second',nargs='+',choices=list(SOURCES),default=list(SOURCES))
    ap.add_argument('--gaps',nargs='+',type=int,choices=GAPS,default=list(GAPS))
    ap.add_argument('--variant',type=int,choices=range(6),default=0)
    ap.add_argument('--release',nargs='+',type=int,choices=RELEASES,default=[0],
                    help='Fade the earlier tone this many ms after the second mark')
    ap.add_argument('--cuts',action='store_true',help='Skip the uncut companion in this replay')
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build)
            or any(len(x)!=len(set(x)) for x in (args.rates,args.flags,args.first,args.second,args.gaps,args.release))
            or any(v is not None and not 0<=v<=0x7fffffff for v in args.flags)):
        ap.error('Invalid or duplicate condition')
    data = {c:source(c) for c in ('N01','N02','P05')}
    parts = {k:cut(data,k,args.variant) for k in sorted(set(args.first+args.second))}
    for name in args.first:
        n = parts[name][1]
        if n['hi'] - n['on'] > (min(args.gaps)-8)*MS:
            ap.error('The source attack uncertainty crosses the fade. Use a longer gap.')
    exe = OUT.parent/args.build/'replay-native.exe'
    prior = OUT.parent/'v04-articulate'/'replay-native.exe'
    dest = folder(args.name)
    run = dict(start=stamp(), setup=vars(args), script=sha(Path(__file__)), control=sha(prior),
               binary=sha(exe), sources={k:v[2] for k,v in data.items()}, rows=[], traces={})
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
                values, score = evaluate(ref,ev,info['rate'],info['frames'])
                run['rows'].append(dict(**info,**values,trace=name,index=i,flags=flag))
                out.append(dict(reference=ref,events=ev,score=score))
            (dest/name).write_bytes(gzip.compress(json.dumps(out,allow_nan=False).encode(),mtime=0))
            run['traces'][name] = sha(dest/name)
        write(dest/'run.json',run)
        print('through',first+len(group),flush=True)
        group.clear()
    for x in trials(parts,args):
        group.append(x)
        if len(group)==48:
            flush()
    if group:
        flush()
    if not run['rows']:
        raise ValueError('No distinct pitches')
    run['end'] = stamp()
    write(dest/'run.json',run)


if __name__ == '__main__':
    main()
