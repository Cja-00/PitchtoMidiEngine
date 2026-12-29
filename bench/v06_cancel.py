"""Measure two-stage time-domain cancellation as a conditional pitch cue.

No detector has access to the development onset annotations, the isolated
bass or its pitch. Try detunings to see if a live approximation is plausible.
"""
from pathlib import Path
import numpy as np
from v06_counterpoint import DELAY, measures, OUT, RATE4, sha, stamp, write


def shifted(a,p):
    i=int(p)
    w=p-i
    result=np.zeros(len(a))
    result[i+1:]=(1.-w)*a[1:-i]+w*a[:-i-1]
    return result


def estimate(x,ends,window):
    # Short-term cancellation cost for the body, slope and normalized mix.
    lags=np.arange(6,131)
    times=ends[:,None]+np.arange(-window,0)
    numer=np.empty((len(lags),len(times)))
    for step,weight in ((0,.62),(1,.38)):
        z=x if not step else np.diff(x,prepend=0)
        y=z[times]
        q=(y*y).sum(axis=1)
        for j,lag in enumerate(lags):
            xy=z[times-lag]
            den=(xy*xy).sum(axis=1)
            v=(xy*y).sum(axis=1)/(q+den+1.e-14)
            if step:
                numer[j]+=2*weight*v
            else:
                numer[j]=2*weight*v
    a,b,c=numer[:-2],numer[1:-1],numer[2:]
    peaks=np.where((a<b)&(b>=c),b,-1.)
    best=peaks.max(axis=0)
    ids=np.argmax(peaks>=best-.073,axis=0)
    i=np.arange(len(times))
    d=.5*(a[ids,i]-c[ids,i])/(a[ids,i]+c[ids,i]-2*b[ids,i]+1.e-15)
    pitch=69+12*np.log2(RATE4/440/(lags[1:-1][ids]+np.clip(d,-.5,.5)))
    return np.stack((pitch,peaks[ids,i]),axis=-1)


def curves(y):
    yield "ordinary",y
    p=RATE4/(440*2**((36-69)/12.))
    for cents in (0,-16,16):
        gap=p/2**(cents/1200)
        once=shifted(y,gap)
        twice=shifted(y,2*gap)
        yield f"cancel{cents}",y-once
        yield f"average{cents}",y-.5*(once+twice)
    yield "long",y-shifted(y,2*p)
    yield "blend",y-.74*shifted(y,p)


def report(records):
    for name in records[0]['tests']:
        a=np.array([x['tests'][name] for x in records])
        wanted=np.array([row['actual'] for row in records])
        missing=np.array([row['missed'] for row in records])
        val=abs(a[:,:,0]-wanted[:,None])<=.5
        good=val.sum(axis=0)
        stable=(abs(a[:,4,0]-a[:,3,0])<.38)&(a[:,4,1]>.58)&(a[:,3,1]>.52)
        print(name,good.tolist(),'stable',*((stable&use&mask).sum()
              for use in (val[:,4],~val[:,4]) for mask in (wanted>0,wanted<=48,missing)))


def main():
    path=OUT/'Cancel'
    path.mkdir()
    meta=dict(start=stamp(),script=sha(Path(__file__)),source=sha(Path('bench/v06_counterpoint.py')),
              delay=DELAY,rows=[])
    for tag,y,ends,rows in measures():
        for t in rows:
            t.update(tag=tag,tests={})
        for label,v in curves(y):
            for ms in (7,12):
                results=estimate(v,ends,ms*12).reshape(len(rows),len(DELAY),2)
                for t,r in zip(rows,results):
                    t['tests'][f'{label}-{ms}']=r.tolist()
        print(tag,flush=True)
        meta['rows'].extend(rows)
    meta['end']=stamp()
    write(path/'run.json',meta)
    report(meta['rows'])


if __name__=='__main__':
    main()
