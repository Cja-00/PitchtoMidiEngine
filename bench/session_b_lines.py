"""Offline DI periodicity screen. A reference proxy only, with future samples."""
import json
import hashlib
import numpy as np
from session_b import ROOT, RATE, load_card, sha
from session_b_score import coverage, notes, vst

LINES=("P01","P03","P04")
HOP=480


def anchors(x):
    # 50 ms symmetric windows at 12 kHz after simple low pass. Retain only
    # strongly periodic frames with locally stable pitch. No score/key prior.
    y=np.convolve(x,np.hanning(17)/8,mode="same")[::4]
    frames=np.lib.stride_tricks.sliding_window_view(y,600)[60::120]
    frames=frames-frames.mean(axis=1,keepdims=True)
    power=np.cumsum(frames.astype("f8")**2,axis=1)
    cc=np.fft.irfft(np.abs(np.fft.rfft(frames,n=1200,axis=1))**2,axis=1)[:,:201]
    denom=power[:,-1:]+power[:,::-1][:,:201]-np.pad(power[:,:200],((0,0),(1,0)))
    score=2*cc/np.maximum(denom,1.e-10)
    peaks=(score[:,1:-1]>score[:,:-2])&(score[:,1:-1]>=score[:,2:])
    peaks[:,:8]=False
    best=np.where(peaks,score[:,1:-1],0).max(axis=1)
    i=np.arange(len(frames))
    j=1+np.argmax(peaks&(score[:,1:-1]>=best[:,None]-.04),axis=1)
    l,c,r=score[i,j-1],score[i,j],score[i,j+1]
    lag=j+np.clip(.5*(l-r)/np.minimum(l+r-2*c,-1.e-9),-.5,.5)
    midi=69+12*np.log2(12000/lag/440)
    good=(c>.88)&(power[:,-1]/600>10**(-45/10))&(midi>35.4)&(midi<88)
    stable=np.zeros(len(i),bool)
    stable[1:-1]=good[:-2]&good[1:-1]&good[2:]&(abs(midi[1:-1]-midi[:-2])<.3)&(abs(midi[1:-1]-midi[2:])<.3)
    return np.column_stack(((i[stable]+3)*HOP,midi[stable],c[stable]))


def line_screen(voices,frames,points):
    grid=coverage(voices,0,frames)
    rows=[]
    for delay in [0,5,8]:
        at=points[:,0].astype(int)//HOP+delay
        sel=at<grid.shape[1]
        test=grid[:,at[sel]]
        match=abs(test-points[sel,1])<=.5
        rows.append(dict(shiftMs=delay*10,n=int(sum(sel)),hit=int(match.any(axis=0).sum()),
                         alone=int((match.any(axis=0)&(np.isfinite(test).sum(axis=0)==1)).sum())))
    return rows


def main():
    output={}
    for card in LINES:
        x=load_card(card)
        points=anchors(x)
        out=dict(source=sha(ROOT/"mono"/(card+".wav")),anchors=points.tolist(),runs={})
        print(card,len(points),"frames",np.percentile(points[:,1],[5,50,95]).round(1))
        for name in ["jointTimed","mgTimed"]:
            path=ROOT/name
            manifest=json.loads((path/"run.json").read_text())
            file=path/(card+".csv")
            if manifest["cards"][card]["events"]!=sha(file) or \
                    manifest["cards"][card]["input"]!=hashlib.sha256(x.astype("<f4").tobytes()).hexdigest():
                raise ValueError("Changed event capture")
            vs=notes(vst(file,len(x)),len(x))
            screens={"all":line_screen(vs,len(x),points)}
            if card=="P01":
                for a,b in [(1,19),(22,36),(37,45)]:
                    selected=points[(points[:,0]>=a*RATE)&(points[:,0]<b*RATE)]
                    screens[str(a)]=line_screen(vs,len(x),selected)
            out["runs"][name]=screens
            print(name,[(k,[(r["hit"],r["alone"],r["n"]) for r in v]) for k,v in screens.items()])
        output[card]=out
    (ROOT/"lines.json").write_text(json.dumps(output))


if __name__=="__main__":
    main()
