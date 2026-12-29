"""Compare low-period evidence under changing amplitude and spectral balance."""
from v06_onsets import inputs, SR, np, Path, OUT, stamp, write, sha
from v06_compare import need

# Native 2 ms hops on either side of the reference. Only preceding samples.
T=np.arange(14,67,2)
K=np.arange(4,209)
KEY=69+12*np.log2(SR/440./K)


def estimate(values):
    s=values[:,K]
    eligible=(s>values[:,K-1])&(s>=values[:,K+1])
    s=np.where(eligible,s,-1.)
    j=np.argmax(s,axis=1)
    k=K[j]
    i=np.arange(len(s))
    score=s[i,j]
    left,middle,right=(values[i,k+d] for d in (-1,0,1))
    d=np.clip(.5*(left-right)/(left+right-2*middle+1.e-15),-.5,.5)
    rival=np.where(abs(K-k[:,None])>6,s,-1.).max(axis=1)
    pitch=69+12*np.log2(SR/440./(k+d))
    return np.stack([pitch,score,score-rival],axis=-1)


def analyze(y):
    # A broad prewhitener and a fast local envelope normalizer. Neither
    # subtraction, rescaling nor a causal trailing taper changes the labels.
    v=np.diff(y,axis=1)
    z=v+.45*y[:,1:]
    rms=np.sqrt(np.maximum(0.,np.lib.stride_tricks.sliding_window_view(z*z,24,axis=1).mean(axis=2)))
    envelope=np.maximum(rms,np.max(rms,axis=1,keepdims=True)*.075+1.e-6)
    units=z[:,23:]/envelope
    first=(y[:,24:]-y[:,21:-3])/envelope
    n=1024
    estimates={}
    for label,a in (("raw",z),("local",units),("edge",first)):
        for length in (276,360):
            # A flat top gives the first weak return a vote.
            taper=np.ones(length)
            taper[:24]=taper[-1:-25:-1]=np.hanning(48)[:24]
            spec=np.abs(np.fft.rfft(a[:,-length:]*taper,n,axis=1))
            for exp in (.67,1.,2.):
                r=np.fft.irfft(spec**exp,n,axis=1)
                r/=np.maximum(1.e-11,r[:,0:1])
                estimates[f"{label}{length}-{exp}"]=estimate(r)
    for label,a in (("raw",z),("local",units),("edge",first)):
        for w in (60,96):
            win=np.lib.stride_tricks.sliding_window_view(a,w,axis=1)[:,-1:-211:-1]
            ab=(win*win[:,0:1,:]).sum(axis=2)
            ss=(win*win).sum(axis=2)
            cc=ab/np.sqrt(ss*ss[:,0:1]+1.e-15)
            estimates[label+str(w)]=estimate(cc)
    return estimates


def main():
    dest=OUT/"LowAlternatives"
    dest.mkdir()
    rows=[]
    frames=[]
    for n,x in inputs():
        rows.append(n)
        ends=12*(T+100)
        frames.append(x[ends[:,None]+np.arange(-421,0)])
    large=np.concatenate(frames,axis=0)
    results={}
    for start in range(0,len(large),96):
        r=analyze(large[start:start+96])
        for label,v in r.items():
            results.setdefault(label,[]).append(v)
    np.savez_compressed(dest/"frames.npz",**{k:np.concatenate(v).reshape(len(rows),-1,3) for k,v in results.items()})
    write(dest/"run.json",dict(ticks=T.tolist(),rows=rows,script=sha(Path(__file__)),raw=sha(dest/"frames.npz"),end=stamp()))
    pitch=np.asarray([r["pitch"]for r in rows])[:,None]
    kind=np.asarray([r["key"]for r in rows])
    for label,v in results.items():
        pred,score,margin=np.concatenate(v).T.reshape(3,len(rows),-1)
        good=(abs(pred-pitch)<=.50)&(score>0)
        two=good[:,1:]&good[:,:-1]&(abs(np.diff(pred,axis=1))<.37)
        false=(abs(pred-36.)<.50)&~good
        early=(T[1:]<=28)
        by40=(T[1:]<=38)
        danger=false[:,1:]&false[:,:-1]&(abs(np.diff(pred,axis=1))<.37)
        print(label,"C2",two[kind==36][:,early].any(axis=1).sum(),two[kind==36][:,by40].any(axis=1).sum(),
              "other",two[kind!=36][:,by40].any(axis=1).sum(),"danger",danger.any(axis=1).sum())


if __name__=="__main__":
    main()
