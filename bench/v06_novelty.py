"""Causal spectrogram alternatives for an entry over a held chord.

Offline diagnostic only. At fixed offsets from known reference times (including
one negative per attack), rank every potential MIDI key 35–88. Native code has
to find both the entry time and the note without reference access.
"""
from pathlib import Path
import numpy as np
from v06_entries import sources,entries,OUT,RATE
from v06_eval import digest,sha,write,stamp
from v06_compare import need

OFFSETS=(-68,14,18,22,26,30,34)
RATE4=RATE//4
BINS=385
N=1024
KEYS=np.arange(35,89)
H=np.arange(1,15)
K=np.arange(BINS)
W=np.hanning(384)
BW=RATE4/N
FILTER=np.sinc(.18*np.arange(-20,21))*np.hanning(41)
FILTER/=FILTER.sum()
BASE=440*2.**((KEYS-69)/12.)
FREQ=BASE[:,None]*H
WEIGHT=1/np.sqrt(H)


def frame(y,ends):
    x=y[ends[:,None]+np.arange(-len(W),0)]
    return (np.fft.rfft(x*W,n=N,axis=-1)*2./W.sum())[:,:BINS]


def trials():
    meta=[]
    seq=[]
    for q,x,r in entries(sources(),"dev"):
        on=r["enter"]
        start=on-192*48-(on%4)
        y=np.convolve(x[start:on+48*48],FILTER)[3::4]
        # The same 4 ms grid and completed windows as the native tracker.
        ends=(np.asarray(OFFSETS)*48+on)//192*48-start//4
        need(ends.min()>len(W)+60*12,"Short context")
        seq.append(np.stack([[frame(y,ends-lag-back) for lag in (0,336,672)]
                             for back in (0,48)]))
        meta.extend([dict(**q,offset=offset,actual=(4*j+start-on)/48)
                     for offset,j in zip(OFFSETS,ends)])
    return meta,np.concatenate(seq,axis=2)


def variants(z):
    a,b,c=z.transpose(1,0,2,3)
    ma,mb,mc=map(np.abs,(a,b,c))
    pred=b*b*np.conj(c)/np.maximum(mb*mc,1.e-14)
    yield "mix",a
    yield "increase",a*np.maximum(0.,1.-mb/(ma+1.e-12))
    yield "complex",a-pred
    yield "conservative",(a-pred)*np.minimum(1.,ma/(mb+1.e-12))
    # Estimate whether the *old* bin itself was beating before using it.
    trust=np.clip(1.-np.abs(mb-mc)/np.maximum(mb,1.e-6),0.,1.)
    yield "combined",(a-pred)*np.minimum(1.,(ma/(mb+1.e-12))**2)*(.5+.5*trust)


def identify(now,before):
    v=np.abs(now)
    a,b,c=(np.log(v[:,i:len(K)+i-2]+1.e-12) for i in range(3))
    selected=(a<b)&(b>=c)
    df=np.clip(.5*(a-c)/(a+c-2*b+1.e-16),-.5,.5)
    frequency=(K[1:-1]+df)*BW
    height=np.exp(b-.25*df*(a-c))
    k1=K[1:-1]
    phase=np.angle(now[:,1:-1]*before[:,1:-1].conj()*np.exp(-2j*np.pi*k1*48/N))
    instantaneous=k1*BW+phase*(RATE4/48/(2*np.pi))
    precise=.58*frequency+.42*instantaneous
    predictions=[]
    for mask,p,m in zip(selected,precise,height,strict=True):
        keep=mask&(p>=54)&(m>.0006)&(m>=.022*np.max(m))
        f=p[keep]
        amp=m[keep]
        perm=np.argsort(f)
        f,amp=f[perm],amp[perm]
        a=np.searchsorted(f,FREQ)
        if not len(f):
            predictions.append([0,0.,0,0.,0.])
            continue
        u=np.clip(a,0,len(f)-1)
        v=np.maximum(a-1,0)
        pix=np.where(abs(f[u]-FREQ)<abs(f[v]-FREQ),u,v)
        distance=abs(f[pix]-FREQ)/np.maximum(11.,.031*FREQ)
        weights=np.where((distance<1)&(FREQ<4400),amp[pix]*(1-.58*distance**2),0.)
        points=(np.sqrt(weights)*WEIGHT).sum(axis=1)
        points*=np.where(weights[:,0]>0,1.,.63)
        points*=np.where(weights[:,:3].sum(axis=1)>0,1.,0.)
        ix=points.argmax()
        strengths=weights[ix]
        estimate=(f[pix[ix]]/H*strengths).sum()/max(1.e-16,strengths.sum())
        predictions.append([int(KEYS[ix]),float(points[ix]),int((strengths>0).sum()),
                            float(np.sqrt(.5*(strengths**2).sum())),float(69+12*np.log2(max(estimate,1.)/440.))])
    return predictions


def main():
    out=OUT/"NoveltyAligned"
    out.mkdir()
    meta,z=trials()
    run=dict(start=stamp(),script=sha(Path(__file__)),matrix=digest(z.tobytes()),
             meta=meta,results={})
    truth=np.asarray([q["key"] for q in meta])
    for name,(now,prev) in variants(z):
        records=identify(now,prev)
        run["results"][name]=records
        found=np.asarray(records)
        good=(abs(found[:,4]-truth)<.5)
        print(name,"in tune",good.reshape(-1,len(OFFSETS)).sum(axis=0),
              "median score",np.round(np.median(found[:,1].reshape(-1,len(OFFSETS)),axis=0),3),flush=True)
    write(out/"run.json",run)


if __name__=="__main__":
    main()
