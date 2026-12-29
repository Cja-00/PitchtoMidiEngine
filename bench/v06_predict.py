"""Development-only complex-band measurements on known single-string/pair probes.

This script measures separability before deciding whether to add an early
attack path. No labels or external bands are available to the native engine.
"""
import numpy as np
from v06_sustain import MS, RATE, OUT, START, SHIFT, cases, mixture, stamp, write, sha, Path

T=np.arange(41)-20
CO=.18*np.sinc(.18*T)*np.hanning(41)
CO/=sum(CO)
F=440*2**((36-69)/12)
R=RATE//4
N=1+round(2*R/F)
H=np.arange(1,13)
W=np.exp(2j*np.pi*F*H[:,None]*np.arange(N)/R)*np.hanning(N)*4/(N-1)


def view(x,t):
    sig=np.convolve(x,CO)[3::4]
    ix=t*12
    frame=np.lib.stride_tricks.sliding_window_view(sig,N)[ix-N,::-1]
    spectra=np.einsum("ij,kj->ik",frame,W)
    hi=np.diff(sig,2)
    steps=np.lib.stride_tricks.sliding_window_view(hi,72)[ix-74]
    return spectra, np.sqrt(np.mean(steps**2,axis=1))


def features(z,hi,q):
    # Compare the current frame with t-24 and t-48 ms. Carry the
    # relative phase of the preceding 24 ms for each individual line.
    a=z[12:]
    b=z[6:-6]
    c=z[:-12]
    mag=np.abs(b)
    pred=b*b*c.conj()/np.maximum(1.e-12,mag*np.abs(c))
    p=H%q==0
    # Estimate common fade from lines that an entering string cannot use.
    size=np.sum(mag[:,~p]**2,axis=1)
    attenuation=np.clip(np.sum((a*pred.conj()).real[:,~p],axis=1)/np.maximum(1.e-12,size),.05,1.3)
    delta=a-pred*attenuation[:,None]
    error=np.abs(np.angle(a*pred.conj()))
    power=np.abs(delta)**2
    previous=np.sum(mag**2,axis=1)
    total=np.maximum(1.e-12,power.sum(axis=1))
    series=power[:,p].sum(axis=1)
    member=np.maximum(1.e-12,series)
    exclusive=p&(H%(5-q)!=0)
    angle=np.angle(delta[1:]*delta[:-1].conj()*np.exp(-2j*np.pi*F*H*.004))/(2*np.pi*F*H*.004)
    err=np.zeros_like(power)
    err[1:]=12*np.log2(np.clip(1+angle,.5,1.5))
    strong=power>np.maximum((member*.012)[:,None],.002**2)
    voiced=strong & ((error>.6)|(np.abs(a)>5*mag))
    stable=(np.abs(err)<.57)&strong
    return dict(energy=np.sqrt(member),ratio=series/total,
                miss=np.sqrt((total-series).clip(0)),ambig=power[:,5]/member,
                other=power[:,exclusive].sum(axis=1)/member,
                rise=member/np.maximum(1.e-9,previous),
                attack=hi[12:]/np.maximum(1.e-5,hi[6:-6]),
                sharp=hi[12:],
                root=power[:,q-1]/member,
                old=np.sqrt(np.maximum(1.e-12,size)),keep=attenuation,
                new=voiced[:,p].sum(axis=1),lines=strong[:,p].sum(axis=1),
                stable=stable[:,p].sum(axis=1),different=(stable&voiced)[:,p].sum(axis=1),
                phase=np.maximum(0,np.sum((err*power)[:,p],axis=1)/member))


def measure(group):
    records=[]
    for j,case in enumerate(cases(group)):
        x,ref=mixture(*case)
        high=ref["notes"][1] if len(ref["notes"])==2 else None
        attack=(high["on"] if high else SHIFT)/MS
        start=int((attack-52)//4)*4+2
        t=np.arange(start,start+132,4,dtype=int)
        z,hi=view(x,t)
        for k in (2,3):
            vals=features(z,hi,k)
            for i,u in enumerate(t[12:]):
                records.append(dict(group=group,index=j,series=k,pick=case[1] if high else 0,
                                    delay=float(u-attack),**{f:float(a[i]) for f,a in vals.items()}))
    return records


if __name__=="__main__":
    path=OUT/"Predictions"
    path.mkdir()
    for group in ("plain","solo","extended","pairs","other","quiet"):
        val=measure(group)
        print(stamp(),group,len(val),flush=True)
        write(path/(group+".json"),val)
    write(path/"run.json",dict(script=sha(Path(__file__)),end=stamp()))
