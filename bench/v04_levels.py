"""Paired level and sensitivity check, frozen development recordings only."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from v04_eval import (read, FAST, OUT, RATE, annotate, decode, delivered, digest, display, folder,
                      metrics, replay, sha, source, stamp, write)


CASES=((0,0),(-6,0),(-12,0),(2,0),(-6,6),(0,6))
CARDS=FAST+('P02','P05','Z01')


def level(audio,gain):
    y=(audio*(10.**(gain/20))).astype('<f4')
    if not np.isfinite(y).all() or np.max(np.abs(y))>=1:
        raise ValueError("Signal would clip")
    return y


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    args=ap.parse_args()
    path=folder(args.name)
    exe=OUT.parent/'v04-articulate/replay-native.exe'
    run=dict(start=stamp(),rate=RATE,width=64,clock='ideal',conditions=CASES,cards=CARDS,
             script=sha(Path(__file__)),binary=sha(exe),trials={})
    write(path/'run.json',run)
    for card in CARDS:
        ref,x,frozen=source(card)
        for g,sensitivity in CASES:
            a=level(x,g)
            for f in (127,None):
                if sha(exe)!=run['binary']:
                    raise ValueError('Binary drift')
                tag=f'{card}_{g}_{sensitivity}_{f}'
                record,_=replay(exe,a,f,sensitivity)
                wire=record['events']
                h=digest(json.dumps(wire,separators=(',',':')).encode())
                if f==127 and not (g or sensitivity) and h!=read(OUT.parent/'v03/Shipping/127'/f'{card}-0.json')['eventHash']:
                    raise ValueError('Baseline drift')
                scores=annotate(ref,decode(delivered(wire,len(a))))
                payload=json.dumps(dict(raw=record,score=scores),allow_nan=False).encode()
                target=path/(tag+'.json.gz')
                target.write_bytes(gzip.compress(payload,compresslevel=2,mtime=0))
                row=metrics(scores)
                display(tag,row)
                run['trials'][tag]=dict(input=digest(a.tobytes()),peak=float(np.abs(a).max()),
                    reference=frozen['reference'],events=h,metrics=row,packet=sha(target))
            write(path/'run.json',run)
    run['end']=stamp()
    write(path/'run.json',run)


if __name__=='__main__':
    main()
