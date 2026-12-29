"""When a picked upper note is also close to a higher partial of the low C.

Same clearly isolated P01 notes in each condition. Include neighbours
between the integer multiples, with two levels and both release orders.
Inputs are edited mixtures of recorded DI, never separate input channels.
"""
import argparse
from functools import lru_cache
from pathlib import Path
import struct
import numpy as np

from v04_initial import replay_batch
from v06_eval import BUILD, CLARITY, OUT, RATE, digest, folder, sha, source, stamp, write
from v06_sustain import (MS, ROOTS, END, combine, compress, convert, grade,
                        mixture, move, need, validate)


@lru_cache(maxsize=1)
def scale():
    return source("P01")


def trials():
    ref,x,_=scale()
    selection=[4,8,10,11,12,13,15,18]
    need([ref['notes'][i]['key'] for i in selection]==[48,55,59,60,62,64,67,72],"Different take")
    for j,root in enumerate(ROOTS):
        for i in selection:
            n=ref['notes'][i]
            for db in (0,-10):
                # Vary the start independently of the analysis grid.
                t=(1061+13*j)*MS+11*j
                end=t+265*MS
                start=n['on']-10*MS
                stop=n['on']+end-t
                need(start>0 and stop<=n['offLo'],'Not an isolated stroke')
                high=x[start:stop].copy()
                high[:6*MS]*=np.linspace(0,1,6*MS)
                high[-8*MS:]*=np.linspace(1,0,8*MS)
                for early in (False,True):
                    low,initial=mixture(root,2,False,'plain')
                    limit=t+146*MS if early else end+181*MS
                    low[limit-8*MS:limit]*=np.linspace(1,0,8*MS)
                    low[limit:]=0
                    y=low[:end+450*MS]
                    y[t-10*MS:end]+=high*np.float32(.55*10**(db/20))
                    b=initial['notes'][0]
                    r=dict(initial,frames=len(y),notes=[move(b,0,limit,b['id']),
                         dict(id=n['id'],key=n['key'],initial=n['initial'],on=t,lo=t-7*MS,
                              hi=t+7*MS,off=end,offLo=end-8*MS,offHi=end,endType='gate',
                              style='held',confidence='imposed',excerpt=[start,stop])])
                    validate(r)
                    need(abs(y).max()<1 and np.isfinite(y).all() and limit<END,'Invalid mixture')
                    yield (root,n['key'],db,early),y,r


def main(a):
    root=folder(a.name)
    exe=OUT.parent/a.build/'replay-native.exe'
    run=dict(start=stamp(),setup=vars(a),script=sha(Path(__file__)),binary=sha(exe),rows=[],
             cards={k:source(k)[2] for k in ('N01','P01')},traces={})
    batch=[]
    def flush():
        buf=b''.join(struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                     for k,rate,x,r in batch)
        dest=root/(str(len(run['rows']))+'.json.gz')
        packets=[]
        for flags in a.flags:
            for (k,rate,x,r),events in zip(batch,replay_batch(exe,buf,flags),strict=True):
                row,s=grade(r,events,rate,len(x))
                run['rows'].append(dict(flags=flags,rate=rate,key=k,pcm=digest(x.tobytes()),score=row))
                packets.append(dict(raw=events,reference=r,score=s))
        need(run['binary']==sha(exe),'Changed binary')
        compress(dest,packets)
        run['traces'][dest.name]=sha(dest)
        write(root/'run.json',run)
        print(len(run['rows']),flush=True)
        batch.clear()
    for k,y,r in trials():
        for rate in a.rates:
            batch.append((k,rate,convert(y,rate),r))
            if len(batch)==24:
                flush()
    if batch:
        flush()
    run['summary']={str(f):combine([t['score'] for t in run['rows'] if t['flags']==f]) for f in a.flags}
    run['end']=stamp()
    write(root/'run.json',run)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--flags',nargs='+',type=lambda x:None if x=='default' else int(x),default=[CLARITY,None])
    ap.add_argument('--rates',nargs='+',type=int,default=[48000,44100],choices=(48000,44100))
    args=ap.parse_args()
    need(args.build.startswith('v06-') and Path(args.build).name==args.build and
         all(v is None or 0<=v<=0xffffffff for v in args.flags),'Invalid build')
    main(args)
