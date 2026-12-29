"""Paired upper stops, re-picks and holds over a ringing C2.

At 48 kHz the samples preceding each 8 ms fade must agree exactly.
The 44.1 kHz derivative is converted as one mono signal after mixing.
Optionally use a different recorded attack for the second pick.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import struct

import numpy as np
from phase6_surge import convert
from v04_initial import replay_batch
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, digest, folder, sha, source, stamp, write)
from v05_intervals import ATTACK
from v05_returns import SPACING, evaluate, sequence


GATES = (252, 330, 405, 525)


def trials(data, args):
    for gap in args.intervals:
        if args.different and gap==0:
            continue
        for root in (0,1):
            for name in ('N02','P05'):
                for index in (0,1):
                    other = (('P05' if name=='N02' else 'N02'), index) if args.different else None
                    for level in (0,-9):
                        high = name,index
                        held = None
                        for gate in sorted(args.gates,reverse=True):
                            audio, ref = sequence(data,root,high,level,gap,
                                                  stop_at=ATTACK+gate*MS,next_high=other)
                            end = ATTACK + (gate-8)*MS
                            if held is None:
                                held = audio
                            elif not np.array_equal(held[:end],audio[:end]):
                                raise ValueError('Mismatched common prefix')
                            for rate in args.rates:
                                x = convert(audio,rate)
                                if not np.isfinite(x).all() or np.max(abs(x))>=1:
                                    raise ValueError('Invalid resampling')
                                info = dict(low=root,high=name+str(index),interval=gap,level=level,gate=gate,
                                            rate=rate,frames=len(x),pcm=digest(x.tobytes()))
                                yield info, ref, struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates',nargs='+',type=int,choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument('--intervals',nargs='+',type=int,choices=SPACING,default=list(SPACING))
    ap.add_argument('--flags',nargs='+',type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    ap.add_argument('--different', action='store_true')
    ap.add_argument('--gates', nargs='+',type=int,choices=GATES,default=list(GATES))
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build) or
            any(f is not None and not 0<=f<=0x7fffffff for f in args.flags) or
            any(len(set(a))!=len(a) for a in (args.flags,args.intervals,args.rates,args.gates))):
        ap.error('Invalid settings')
    data = {name:source(name) for name in ('N01','N02','P05')}
    exe = OUT.parent/args.build/'replay-native.exe'
    prior = OUT.parent/'v04-articulate'/'replay-native.exe'
    dest = folder(args.name)
    run = dict(start=stamp(), setup=vars(args), script=sha(Path(__file__)), control=sha(prior),
               binary=sha(exe), helper=sha(Path(__file__).with_name('v05_returns.py')), sources={k:v[2] for k,v in data.items()}, rows=[], traces={})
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
                values, score = evaluate(ref,ev,info['frames'],info['rate'])
                run['rows'].append(dict(**info,**values,trace=name,index=i,flags=flag))
                out.append(dict(reference=ref,events=ev,score=score))
            (dest/name).write_bytes(gzip.compress(json.dumps(out,allow_nan=False).encode(),mtime=0))
            run['traces'][name] = sha(dest/name)
        write(dest/'run.json',run)
        print('through',first+len(group),flush=True)
        group.clear()
    for x in trials(data,args):
        group.append(x)
        if len(group)==48:
            flush()
    if group:
        flush()
    if not run['rows']:
        raise ValueError('No second attacks')
    run['end'] = stamp()
    write(dest/'run.json',run)


if __name__ == '__main__':
    main()
