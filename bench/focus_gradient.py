"""Post-selection response to intermediate changes in bass harmonic content.

The first five new treatments per parent include one genuine C2 alone
and the four existing versions with an upper note. End points come from
the earlier trials. Keep both binaries fixed. All mixtures are private
and the replay only gets one channel.
"""
import argparse
from collections import Counter
from pathlib import Path
import struct
from unittest.mock import patch

import numpy as np

import v06_long as long
import focus_context as ctx
from focus_spectrum import WINDOW, measure
from v04_initial import replay_batch
from v06_eval import MS, RATE, read, sha, stamp, write
from v06_release import OUT, matched_builds
from v06_sustain import START, compress, convert, grade, need

ROOT = OUT/'Gradient'
HERE = Path('bench/focus_gradient.py')
DEPTHS = (0, 2, 4, 6, 7, 8)  # eighths of the full change in amplitude


def provenance():
    files = (HERE, Path('bench/focus_spectrum.py'), ctx.ROOT/'run.json',
             OUT/'LongChangesFull/run.json')
    return dict(inputs=ctx.producer(), other={f.as_posix():sha(f) for f in files})


def controls():
    original = read(OUT/'LongChangesFull/run.json')
    solo = {(tuple(t['key']),t['rate']):t for t in original['rows'] if t['key'][3]=='solo'}
    for i in range(15):
        for rate in ctx.RATES:
            for h in (2,3):
                for level,order in ((0,0),(8,h)):
                    t = solo[(i,order,0,'solo'),rate]
                    yield dict(t, key=[i,h,0,'solo'], step=level)
    for r in ctx.verify():
        if r['condition']!='opposite':
            yield dict(r, step={'plain':0,'moderate':4,'matching':8}[r['condition']])


def index(row):
    return (tuple(row['key']),row['rate'],row['step'])


def trials(i):
    """Only reweight the bass. Check all original mixtures on the way."""
    band=long.change_band
    cache={}
    def change(x,order):
        if order not in (2,3):
            return x
        if step==0:
            # Preserve even the signed zero at the start of the 8 ms fade.
            return x.astype(float)
        if order not in cache:
            cache[order]=(x,band(x,order))
        old,full=cache[order]
        need(np.array_equal(x,old),'Changed bass excerpt')
        if step==8:
            return full
        return (1-step/8)*x.astype(float)+(step/8)*full

    for step in DEPTHS:
        with patch.object(long,'change_band',change):
            for key,x,r in long.trials(i):
                if key[1] in (2,3):
                    yield step,key,x,r


def run():
    images=matched_builds()
    old={index(t):t for t in controls()}
    need(len(old)==840, 'Incomplete anchors')
    doc=dict(start=stamp(),source=provenance(),rows=[],profiles=[],files={})
    need(doc['source']['inputs']==read(ctx.ROOT/'run.json')['source'], 'Changed source')
    ROOT.mkdir()
    for i in range(15):
        seen={}
        for rate in ctx.RATES:
            records=[]
            start=long.PICK+i*107-START
            early=(long.CHANGE-10*MS)*rate//RATE
            common=(start-10*MS)*rate//RATE
            head={}
            for step,key,x,r in trials(i):
                h=key[1]
                pos=start-20*MS
                y=convert(x,rate)
                token=(key,rate,step)
                digest=ctx.encode(y)
                need(np.isfinite(y).all() and abs(y).max()<1, 'Clipped')
                if key[3]=='solo':
                    if rate==RATE:
                        need(pos-WINDOW>long.CHANGE+1200*MS,'Incomplete ramp')
                        doc['profiles'].append(dict(i=i,step=step,order=h,
                            **measure(y[pos-WINDOW:pos],36)))
                    seen[step,h]=y[:common].copy()
                need(np.array_equal(y[:common],seen[step,h]),'Different bass before upper')
                if token in old:
                    need(old[token]['pcm']==digest,'Different original input')
                    continue
                need(step in (2,6,7) or (step==4 and key[3]=='solo'),'Unknown trial')
                row=dict(step=step,key=key,rate=rate,pcm=digest)
                entry=dict(key=key,step=step,reference=r)
                packet=struct.pack('<4i',rate,len(y),13,64)+y.astype('<f8').tobytes()
                for arm,path in ctx.ARMS.items():
                    events,=replay_batch(path,packet,None)
                    for prefix,uid in [(early,arm),(common,(arm,h,step))]:
                        xs=[e for e in events if e[0]+1<prefix]
                        need(head.setdefault(uid,xs)==xs,'Changed shared event prefix')
                    row[arm],score=grade(r,events,rate,len(y))
                    entry[arm]=dict(events=events,result=score)
                records.append(entry)
                doc['rows'].append(row)
            need(len(records)==32,'Missing treatment')
            path=ROOT/f'{i}-{rate}.json.gz'
            compress(path,records)
            doc['files'][path.name]=sha(path)
            write(ROOT/'run.json',doc)
            print(stamp(),i,rate,len(doc['rows']),flush=True)
    need(images==matched_builds() and doc['source']==provenance(),'Protocol changed')
    doc['end']=stamp()
    write(ROOT/'run.json',doc)


def verify():
    x=read(ROOT/'run.json')
    need(x.get('end') and x['source']==provenance() and len(x['files'])==30
         and len(x['rows'])==960 and len(x['profiles'])==180,'Incomplete gradient')
    for name,expected in x['files'].items():
        need(sha(ROOT/name)==expected,'Unknown gradient evidence')
    rows=x['rows']+list(controls())
    options=[(0,'solo')]+[(db,k) for db in (-6,-15) for k in ('upper-first','bass-first')]
    target=Counter(((i,h,db,k),rate,s) for i in range(15) for h in (2,3)
                   for db,k in options for rate in ctx.RATES for s in DEPTHS)
    need(Counter(map(index,rows))==target and len(rows)==1800, 'Unpaired series')
    return rows,x['profiles']


def report(rows,profiles):
    def pair(sample,field):
        return '/'.join(str(sum(t[a][field] for t in sample)) for a in ctx.ARMS)
    print('order step median% solo-kept/30 solo-extras pair-kept/120 high80 upper extras clean')
    for h in (2,3):
        for s in DEPTHS:
            r=[t for t in rows if t['key'][1]==h and t['step']==s]
            solo=[t for t in r if t['key'][3]=='solo']
            mixed=[t for t in r if t['key'][3]!='solo']
            p=[t['h'+str(h)] for t in profiles if t['order']==h and t['step']==s]
            need(len(p)==15 and len(mixed)==120 and len(solo)==30, 'Incomplete step')
            print(h,s,round(float(np.median(p)),2),pair(solo,'kept'),pair(solo,'extras'),
                  *(pair(mixed,k) for k in ('kept','high80','upper','extras','clean')))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('task',choices=('run','verify','report'))
    mode=cli.parse_args().task
    if mode=='run':
        run()
    all_rows,profiles=verify()
    if mode=='verify':
        print('Verified 960 intermediate trials and 840 anchors')
    else:
        report(all_rows,profiles)
