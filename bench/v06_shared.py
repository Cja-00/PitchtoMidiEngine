"""Check whether partials arriving with an upper note identify its survival.

Retrospective sampling times are chosen using the reference or an actual
earlier failure. Only the native replay can demonstrate a detector result.
"""
import gzip
import json
from collections import Counter

import numpy as np
from v06_sustain import CUT,END,MS,OUT,RATE,cases,mixture,stamp,write,sha,Path
from v06_novelty import FILTER
from v06_split import F,N,W


def checks(x,q,start,t):
    y=np.convolve(x,FILTER)[3::4]
    ts=np.r_[start-60,t,t-12,t-20,t-60]
    z=np.fft.rfft(y[(ts[:,None]*12)+np.arange(-N,0)]*W,1024)
    bins=np.rint(F*np.arange(1,10*q+1)*1024/12000).astype(int)
    amp=abs(z[:,bins[:,None]+np.arange(-1,2)]).max(axis=2)
    a,b,c,d=np.split(amp[1:],4)
    raw=np.arange(1,len(bins)+1)
    other=(raw%q!=0)&(raw<=11)
    usable=(raw%q==0)&(raw>q)
    ratio=(a[:,other]**2).sum(axis=1)/max(1e-10,(amp[0,other]**2).sum())
    control=np.clip(ratio,.04,1.0)[:,None]*amp[0,usable]**2
    pre=amp[0,usable]**2
    curr=a[:,usable]**2
    recent=d[:,usable]**2
    k=bins[usable]
    peak=k+np.argmax(abs(z[1:1+len(t),k[:,None]+np.arange(-1,2)]),axis=2)-1
    z1,z2,z3,_=np.split(z[1:],4)
    ph=[]
    for previous,delay in ((z2,12),(z3,20)):
        p=np.take_along_axis(z1*np.conj(previous),peak,axis=1)
        nominal=2*np.pi*F*raw[usable]*delay/1000
        ph.append(np.angle(p*np.exp(-1j*nominal))/nominal)
    steady=(abs(ph[0]-ph[1])<.011)&(abs(ph[0])<.026)&(curr>.18*b[:,usable]**2)
    held=steady&(curr>.0007**2)
    independent=held&(curr>4*pre)
    scaled=held&(curr>4*control)
    dropped=(recent>.0007**2)&(recent>3*pre)&(curr<.075*recent)
    return [dict(held=int(held[j].sum()),strong=int(independent[j].sum()),
                 scaled=int(scaled[j].sum()),drop=int(dropped[j].sum()),ratio=round(float(ratio[j]),3))
            for j in range(len(t))]


def main():
    directory=OUT/"SharedLines"
    directory.mkdir()
    info=dict(start=stamp(),script=sha(Path(__file__)),rows=[])
    for group in ("pairs","plain","other","quiet"):
        for i,case in enumerate(cases(group)):
            folder="Family16" if group=="quiet" else "Family17"
            path=OUT/folder/(group+"-48000-"+str(i)+".json.gz")
            d=json.loads(gzip.decompress(path.read_bytes()))
            m=d["result"]["matched"][1]
            if not m["hit"]:
                continue
            x,r=mixture(*case)
            entry=m["d"]//MS
            indexes=dict(early=entry+150,middle=entry+385)
            if case[6]=="upper-first":
                indexes.update(muted=CUT//MS+62,tail=CUT//MS+285)
            if case[6]=="bass-first":
                indexes.update(top=CUT//MS+62)
            if m["actualOff"] and m["release"]<-50 and m["actualOff"]//MS-entry>120:
                indexes["lost"]=m["actualOff"]//MS-3
            signals=checks(x,case[1],entry,np.array(list(indexes.values())))
            info["rows"].append(dict(group=group,index=i,case=case,trace=sha(path),
              tests=dict(zip(indexes,signals,strict=True))))
    for group in ("pairs","plain","other","quiet"):
        for label in ("middle","top","muted","tail","lost"):
            rows=[r["tests"][label] for r in info["rows"] if r["group"]==group and label in r["tests"]]
            print(group,label,len(rows),*(sum(r[key]>=n for r in rows) for key,n in
                 (("held",3),("strong",1),("strong",2),("scaled",1),("scaled",2),("drop",2))))
    info["end"]=stamp()
    write(directory/"run.json",info)


if __name__=="__main__":
    main()
