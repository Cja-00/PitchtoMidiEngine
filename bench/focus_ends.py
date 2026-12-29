"""Check end-of-file behaviour on the open date-A pair excerpts, both rates."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import numpy as np

from focus_context import ARMS
from v05_pairs import recorded, assess, convert, replay, sha, digest
from v06_compare import need
from v06_release import OUT
from v06_eval import read, write, CLARITY

PAIR=OUT/'PlayerPairs'
REPORT=OUT/'PairEnds.json'


def signature():
    return {path.as_posix():sha(path) for path in (
        Path('bench/focus_ends.py'),Path('bench/v05_pairs.py'),Path('bench/cards.mjs'),
        PAIR/'run.json',*ARMS.values())}


def run():
    need(not REPORT.exists(),'Use verify on existing results')
    source=signature()
    doc=read(PAIR/'run.json')
    rows=[r for r in doc['rows'] if r['open']]
    results=[]
    for meta,pcm in recorded():
        for row in rows:
            if row['id']!=meta['id']:
                continue
            rate=row['rate']
            x=convert(pcm,rate)
            path=PAIR/row['name']
            need(digest(x.tobytes())==row['pcm'] and sha(path)==row['trace'],'Different pair')
            report=json.loads(gzip.decompress(path.read_bytes()))
            name='Clarity' if row['flags']==CLARITY else 'Focus'
            exe=ARMS[name]
            need(report['meta']==meta and sha(exe)==doc['control' if name=='Clarity' else 'binary'],
                 'Different replay')
            raw,_=replay(exe,np.pad(x,(0,rate)),row['flags'],rate=rate)
            before=report['raw']['events']
            now=raw['events']
            remaining=now[len(before):]
            after,_=assess(meta,now,rate,len(x)+rate)
            need(now[:len(before)]==before and not after['open'] and
                 all(v[0]+1>=len(x) and v[1] in (1,2) for v in remaining),'Output changed')
            results.append(dict(id=row['id'],arm=name,rate=rate,frames=len(x),
                                prefix=len(before),tail=remaining,open=after['open']))
    need(source==signature(),'Changed inputs')
    write(REPORT,dict(source=source,rows=results))


def verify():
    x=read(REPORT)
    want=Counter((pair,arm,rate) for pair in ('N03-A3','N03-B2')
                 for arm in ARMS for rate in (48000,44100))
    need(x['source']==signature() and
         Counter((r['id'],r['arm'],r['rate']) for r in x['rows'])==want,'Wrong pairs')
    for r in x['rows']:
        tail=r['tail']
        off,=[v for v in tail if v[1]==1]
        need(not r['open'] and r['prefix'] and all(v[1]!=0 for v in tail)
             and tail[-1][1:4]==[2,off[2],8192],'Missing release or reset')
        print(r['id'],r['arm'],r['rate'],(off[0]+1-r['frames'])*1000/r['rate'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=('run','verify'))
    if cli.parse_args().mode=='run':
        run()
    verify()
