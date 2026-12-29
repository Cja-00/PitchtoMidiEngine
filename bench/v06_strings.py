"""Protect a genuinely continuing upper string while testing rapid replacements.

Gate actual adjacent P04 strokes and the N01 low bed under two hypotheses.
The same earlier string either keeps sounding for 58 ms after the next
entry or is muted at that entry. Compare actual voiced IDs 30 ms into the
new pick and again at 46 ms. Labels are separate from the mixed Float32 DI.
"""
import argparse
import struct
from functools import lru_cache
from pathlib import Path
import numpy as np

from v04_initial import replay_batch
from v06_eval import BUILD, CLARITY, OUT, RATE, digest, folder, sha, source, stamp, write
from v06_sustain import (MS, ROOTS, START, at, bed, compress, convert, decode,
                        delivered, annotate, need, until, validate)


@lru_cache(maxsize=2)
def material(card):
    return source(card)


def tests(check):
    p,x,_=material('P04')
    grid=(71,93) if check else (63,86)
    levels=(-4,-13) if check else (0,-9)
    for i in range(0 if check else 1,29,2):
        index=i+(60 if check else 0)
        n=p['notes'][index]
        m=p['notes'][index+1]
        for space in grid:
            for change in levels:
                t=742*MS+25
                entry=t+space*MS
                last=entry+125*MS
                end=last+235*MS
                root=ROOTS[(i+space)%len(ROOTS)]
                b,low=bed(material('N01'),root,False,end)
                for ring in (False,True):
                    y=np.zeros(end+272*MS,dtype='<f4')
                    y[:end]=b
                    y[end-8*MS:end]*=np.linspace(1,0,8*MS)
                    notes=[dict(low,off=end,offLo=end-8*MS,offHi=end)]
                    for src,on,off,db in ((n,t,entry+int(ring)*58*MS,0),(m,entry,last,change)):
                        start=src['on']-7*MS
                        stop=src['on']+off-on
                        need(start>=0 and stop<=src['offLo'],'Stroke too short')
                        clip=x[start:stop].copy()
                        clip[:5*MS]*=np.linspace(0,1,5*MS)
                        clip[-6*MS:]*=np.linspace(1,0,6*MS)
                        y[on-7*MS:off]+=clip*10**(db/20)
                        notes.append(dict(id=src['id'],key=src['key'],initial=src['initial'],
                            on=on,lo=on-7*MS,hi=on+7*MS,off=off,offLo=off-6*MS,offHi=off,
                            endType='gate',style='alternating',confidence='imposed',excerpt=[start,stop]))
                    y*=np.float32(.70)
                    need(abs(y).max()<1 and np.isfinite(y).all(),'Clipped mixture')
                    r=dict(card='P04',rate=RATE,frames=len(y),split='development-derivative',
                           notes=notes)
                    validate(r)
                    yield (index,root,space,change,ring),y,r


def score(r,events,rate,length):
    def local(t):
        return (t*RATE+rate-1)//rate
    obs=decode((local(t),local(d),*more) for t,d,*more in delivered(events,length))
    s=annotate(r,obs)
    low,old,new=s['matched']
    def check(m,ms):
        t=new['on']+ms*MS
        return m['hit'] and any(v['seq']==m['seq'] and v['on']<=t<until(v) and
                abs(at(v,t)-m['key'])<=.5 for v in obs[0])
    row=dict(low=check(low,46),prior=check(old,-9),by30=check(new,30),
             present=check(new,46),extras=s['fp'],open=s['open'],hit=new['hit'])
    ring=old['off']>new['on']
    for ms in (30,46):
        t=new['on']+ms*MS
        staying=check(old,ms)
        free=old['hit'] and old['actualOff'] is not None and old['actualOff']<=t
        voices=sum(v['on']<=t<until(v) for v in obs[0])
        row['kept'+str(ms)]=staying
        row['free'+str(ms)]=free
        row['clean'+str(ms)]=(row['prior'] and check(low,ms) and check(new,ms) and
            (staying if ring else free) and voices==2+int(ring) and not s['fp'] and not s['open'])
    return row,s


def main(a):
    if a.check:
        from v06_freeze import verify
        need(a.build==BUILD.name and verify()['replay']==sha(BUILD/'replay-native.exe'),
             'Use the sealed build')
    exe=OUT.parent/a.build/'replay-native.exe'
    root=folder(a.name)
    doc=dict(start=stamp(),setup=vars(a),script=sha(Path(__file__)),binary=sha(exe),rows=[],
             cards={k:material(k)[2] for k in ('P04','N01')},traces={})
    batch=[]
    def flush():
        buf=b''.join(struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                     for k,rate,x,r in batch)
        dest=root/(str(len(doc['rows']))+'.json.gz')
        packets=[]
        for flags in a.flags:
            for (k,rate,x,r),events in zip(batch,replay_batch(exe,buf,flags),strict=True):
                row,s=score(r,events,rate,len(x))
                doc['rows'].append(dict(flags=flags,rate=rate,key=k,pcm=digest(x.tobytes()),**row))
                packets.append(dict(raw=events,reference=r,score=s))
        need(doc['binary']==sha(exe),'Changed binary')
        compress(dest,packets)
        doc['traces'][dest.name]=sha(dest)
        write(root/'run.json',doc)
        print(len(doc['rows']),flush=True)
        batch.clear()
    for k,y,r in tests(a.check):
        for rate in a.rates:
            batch.append((k,rate,convert(y,rate),r))
            if len(batch)==24:
                flush()
    if batch:
        flush()
    doc['end']=stamp()
    write(root/'run.json',doc)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--flags',nargs='+',type=lambda x:None if x=='default' else int(x),default=[CLARITY,None])
    ap.add_argument('--rates',nargs='+',type=int,default=[48000,44100],choices=(48000,44100))
    args=ap.parse_args()
    need(args.build.startswith('v06-') and Path(args.build).name==args.build and
         all(v is None or 0<=v<=0xffffffff for v in args.flags),'Invalid build')
    main(args)
