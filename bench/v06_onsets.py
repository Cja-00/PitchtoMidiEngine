"""When is the first low pitch distinguishable in the existing mono DI?

Retrospective timing anchors for method comparison only. Nothing here
is linked into the native engine. Retain a full log of conditional answers,
including all silences and wrong keys. Compare the same past samples.
"""
from pathlib import Path
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import numpy as np
from v05_frets import kernel,transform
from v06_eval import OUT,RATE,MS,source,stamp,sha,write
from v06_novelty import FILTER

SR=RATE//4
TICKS=[16,20,24,28,32,36,40,44,52,60]
MIDI=np.arange(34*16,62*16+1)/16
F=440*np.exp2((MIDI-69)/12.)
CANDIDATES=(0,1,3,7,12)


def inputs():
    for card in ("N01","N06","N02","P01","Z01"):
        ref,x,_=source(card)
        for j,n in enumerate(ref["notes"]):
            if card=="P01" and (j>22 or n["key"]>60):
                continue
            for change in CANDIDATES if n["key"]==36 else (0,):
                y=transform(x,n["on"],kernel(change) if change else None)
                z=np.convolve(y[150*MS:330*MS],FILTER)[3::4]
                yield dict(id=n["id"],step=change,key=n["key"]+change,pitch=n["initial"]+change),z


def subspace(y,order):
    # Shift-invariant real Hankel basis. Keep only positive-frequency
    # near-unit modes. Whiten the low end mildly before decomposition.
    z=y[1:]-.81*y[:-1]
    h=np.lib.stride_tricks.sliding_window_view(z,96)
    vals,v=np.linalg.eigh(h.T @ h)
    space=v[:,-order:]
    op=np.linalg.lstsq(space[:-1],space[1:],rcond=None)[0]
    poles=np.linalg.eigvals(op)
    f=np.angle(poles)*(SR/(2*np.pi))
    keep=(f>=50)&(f<2800)&(abs(np.log(abs(poles)+1.e-12))<.044)
    return f[keep],np.exp(-45*abs(np.log(abs(poles[keep]))))


def peaks(y):
    n=2048
    spec=np.abs(np.fft.rfft(y*np.hanning(len(y)),n))**2
    k=np.flatnonzero((spec>np.roll(spec,1))&(spec>np.roll(spec,-1))&(spec>.001*spec.max()))
    k=k[(k>8)&(k*SR/n<2800)]
    l,m,r=(np.log(spec[ix]+1.e-24) for ix in (k-1,k,k+1))
    off=np.clip(.5*(l-r)/(l+r-2*m+1.e-18),-.5,.5)
    return (k+off)*SR/n,np.ones(len(k))


def confirm(y,f,w):
    if not len(f):return [0.,0.,0.,0.]
    y=y*np.hanning(len(y))
    peaks=np.abs(np.exp(-2j*np.pi/SR*np.outer(f,np.arange(len(y)))) @ y)
    a=w*np.sqrt(peaks/(peaks.max()+1.e-12))
    # Whole candidate families compete. Downweight distant orders.
    ratios=f[None,:]/F[:,None]
    h=np.rint(ratios).clip(min=1)
    width=np.maximum(9.,.017*f)
    score=(np.maximum(0.,1.-((f-h*F[:,None])/width)**2)*a/np.sqrt(h)).sum(axis=1)
    j=score.argmax()
    alt=score[abs(MIDI-MIDI[j])>=.65].max()
    return [float(MIDI[j]),float(score[j]),float(score[j]-alt),float(a.sum())]


def delay(y,whiten):
    k=np.arange(36,209)
    z=y[1:]-whiten*y[:-1]
    a=z[-76:]
    b=z[-76-k[:,None]+np.arange(76)]
    c=(b@a)/(np.linalg.norm(a)*np.linalg.norm(b,axis=1)+1.e-16)
    j=c.argmax()
    pitch=69+12*np.log2(SR/440/k)
    second=c[abs(pitch-pitch[j])>=.65].max()
    return [float(pitch[j]),float(c[j]),float(c[j]-second),float(np.linalg.norm(a))]


def evaluate(y):
    result={}
    for order in (16,28):
        result["space"+str(order)]=confirm(y,*subspace(y,order))
    result["peaks"]=confirm(y,*peaks(y))
    for w in (.5,.95):
        result["corr"+str(w)]=delay(y,w)
    return result


def main():
    path=OUT/"FirstSignals"
    path.mkdir()
    rows=[]
    run=dict(start=stamp(),script=sha(Path(__file__)),ticks=TICKS,rows=rows)
    for x,z in inputs():
        x["estimates"]=[evaluate(z[12*(100+t-25):12*(100+t)]) for t in TICKS]
        rows.append(x)
    for label,mask in (("C2",lambda x:x["key"]==36),("shifted",lambda x:x["step"]>0),
                       ("other",lambda x:x["key"]>36 and x["step"]==0)):
        chosen=[x for x in rows if mask(x)]
        for method in rows[0]["estimates"][0]:
            pitch=np.array([[p[method][0] for p in x["estimates"]] for x in chosen])
            err=pitch-np.array([x["pitch"]for x in chosen])[:,None]
            right=(abs(err)<=.50).sum(axis=0)
            print(label,len(chosen),method,right,"as C2", (abs(pitch-36)<.5).sum(axis=0))
    run["end"]=stamp()
    write(path/"run.json",run)


if __name__=="__main__":
    main()
