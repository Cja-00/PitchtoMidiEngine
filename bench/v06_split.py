"""Study per-family changes around imposed mutes. This script consumes no tracker output."""
import numpy as np
from v06_sustain import CUT,END,ORDER,MS,OUT,RATE,cases,mixture,stamp,write,sha,Path
from v06_novelty import FILTER

F=440*2**((36-69)/12)
N=64*12
H=np.arange(1,31)
T=np.array([-450,-340,-268,-172,-120,-60,0,22,32,42,52,62,72,82,112,230])
W=np.hanning(N)*2/(N-1)


def measures(x,q):
    y=np.convolve(x,FILTER)[3::4]
    offset=CUT//4+T*12
    levels=[]
    for delay in (0,60):
        buf=y[(offset[:,None]-delay*12)+np.arange(-N,0)]
        z=np.fft.rfft(buf*W,1024)
        k=np.rint(H*F*1024/12000).astype(int)
        mag=np.max(abs(z[:,k[:,None]+np.arange(-1,2)]),axis=2)
        levels.append(mag)
    a,b=levels
    records=[]
    for label,mask in (("lower",(H%q!=0)&(H<=11)),("upper",(H%q==0)&(H>q)&(H<=10*q))):
        active=(b>=.0007)&mask
        prev=(b**2*active).sum(axis=1)
        drop=(a<.28*b)&active
        records.append(dict(voice=label,new=np.sqrt((a[:,mask]**2).sum(axis=1)).tolist(),
            prior=np.sqrt(prev).tolist(),lost=drop.sum(axis=1).tolist(),
            remaining=(active&~drop).sum(axis=1).tolist(),
            share=((b*b*drop).sum(axis=1)/np.maximum(prev,1.e-16)).tolist(),
            ratio=(np.sqrt((a*a*active).sum(axis=1)/np.maximum(prev,1.e-16))).tolist()))
    return records


def main():
    root=OUT/"MuteSignals"
    root.mkdir()
    info=dict(start=stamp(),times=T.tolist(),script=sha(Path(__file__)),rows=[])
    for group in ("pairs","plain","quiet","other"):
        for i,case in enumerate(cases(group)):
            x,r=mixture(*case)
            info["rows"].append(dict(group=group,index=i,config=case,signals=measures(x,case[1])))
        print(group,flush=True)
    for j,cut in enumerate(("bass-first","upper-first")):
        for group in ("pairs","plain","quiet","other"):
            subset=[v for v in info["rows"] if v["group"]==group]
            def hits(v,mask):
                s=v["signals"][j]
                return any(k>=2 and q>=.48 and a<.65 for k,q,a,y in zip(
                   s["lost"],s["share"],s["ratio"],mask,strict=True) if y)
            valid=[v for v in subset if v["config"][6]==cut]
            other=[v for v in subset if v["config"][6]!=cut]
            print(j,group,len(valid),sum(hits(v,(T>=22)&(T<=72)) for v in valid),
                  "cost",sum(hits(v,T<=0) for v in subset),sum(hits(v,T>0) for v in other))
    info["end"]=stamp()
    write(root/"run.json",info)


if __name__=="__main__":
    main()
