"""Fast gate stress screen from authorized P01/P04 development attacks only.

Keep the original ordering and pitch. Shorten tails and gaps, or repeat the
same attack excerpt to probe recovery. This is a signal-processing stress
test, not another independent performance. Never save the derived audio.
"""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from v03_eval import BUILD, RATE, MS, annotate, delivered, folder, replay, sha, source, stamp, write, digest
from phase6_score import decode, until, at
from phase6_surge import convert


def excerpt(ref, audio, style, interval, gap, copies):
    subset=[n for n in ref['notes'] if n['style']==style]
    if (ref['split']!='development' or (ref['card'],style) not in
            [('P01','fast'),('P04','riff1'),('P04','riff2'),('P04','riff3')]):
        raise ValueError("Only the development lines")
    if interval not in (120,95,75,60) or gap not in (0,4,18) or copies not in (1,3):
        raise ValueError("Unexpected gate")
    # Zero requests a 4 ms crossfade ending 2 ms before the marked
    # attack, with no inserted silence. Use enough source for the join.
    if not gap and interval>95:
        raise ValueError('Join exceeds the shortest note')
    pre,fade=(7*MS,2*MS) if gap else (6*MS,4*MS)
    step=interval*MS
    n=len(subset)*copies
    start=201*MS+11
    x=np.zeros(start+n*step+300*MS,dtype=np.float32)
    notes=[]
    for j,r in enumerate(subset):
        length=min(step-gap*MS-pre,r['off']-r['on']) if gap else step-pre+fade
        if length>r['off']-r['on']:
            raise ValueError('Insufficient source')
        if length<=30*MS or r['on']<pre or r['on']+length>len(audio):
            raise ValueError("Excerpt shorter than analysis checkpoint")
        clip=audio[r['on']-pre:r['on']+length].copy()
        clip[:fade]*=np.linspace(0,1,fade)
        clip[-fade:]*=np.linspace(1,0,fade)
        for i in range(copies):
            onset=start+(j*copies+i)*step
            end=onset+length
            x[onset-pre:end]+=clip
            notes.append(dict(id=r['id']+'-'+str(i),key=r['key'],initial=r['initial'],
                          on=onset,lo=onset-pre,hi=onset+pre,off=end,offLo=end-fade,
                          offHi=end,endType='gate',style=style,confidence='imposed',
                          excerpt=[r['on']-pre,r['on']+length],copy=i))
    return x,dict(card=ref['card'],rate=RATE,frames=len(x),split='development-derivative',
                  notes=notes,interval=interval,gap=gap,copies=copies,style=style,original=ref['source'])


def diagnostics(ref, raw, frames, rate):
    def to_source(v):
        return (v*RATE+rate-1)//rate
    rows=((to_source(u),to_source(d),*rest) for u,d,*rest in delivered(raw,frames))
    decoded=decode(rows)
    s=annotate(ref,decoded)
    vs=decoded[0]
    values=[]
    for n,m in zip(ref['notes'],s['matched'],strict=True):
        t=n['on']+30*MS
        live=[v for v in vs if v['on']<=t<until(v)]
        right=bool(m['hit'] and len(live)==1 and live[0]['seq']==m['seq']
                   and abs(at(live[0],t)-n['initial'])<=.5 and not m['wrong'])
        values.append(dict(id=n['id'],copy=n['copy'],hit=m['hit'],clean=right,lateTail=len(live)>1,
                           by20=m['hit'] and m['ms']<=20 and m['beforeOff'],
                           by30=m['hit'] and m['ms']<=30 and m['beforeOff'],
                           before=m['hit'] and m['beforeOff'],merged=m['merged'],early=m['early']))
    return s,values


def total(tests):
    values=[n for s in tests for n in s['notes']]
    return dict(n=len(values),**{k:sum(n[k] for n in values) for k in
                ('by20','by30','clean','before','hit','merged','lateTail','early')},
                extra=sum(t['fp'] for t in tests),open=sum(t['open'] for t in tests),
                repeated=sum(n['copy']!=0 for n in values),
                repeatedClean=sum(n['copy']!=0 and n['clean'] for n in values))


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--flags',type=int,nargs='+',default=[None])
    ap.add_argument('--rates',type=int,nargs='+',default=[48000,44100],choices=[48000,44100])
    ap.add_argument('--intervals',type=int,nargs='+',default=[120,95,75,60],choices=[120,95,75,60])
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--joined',action='store_true',help='Crossfade into the next attack, no zero gap. Up to 95 ms.')
    ap.add_argument('--short',action='store_true',help='Only the fastest scale and first riff')
    args=ap.parse_args()
    if not args.build.startswith('v03-') or not args.build.replace('-','').isalnum():
        ap.error('Use a v03- build name')
    if args.joined:
        args.intervals=[i for i in args.intervals if i<=95]
        if not args.intervals:
            ap.error('Join needs an interval of at most 95 ms')
    out=folder(args.name)
    exe=BUILD.parent/args.build/'replay-native.exe'
    meta=dict(begin=stamp(),config=vars(args),script=sha(Path(__file__)),binary=sha(exe),
              clock='first complete output block after input collection, 64 frames',rows=[])
    write(out/'run.json',meta)
    for rate in args.rates:
        for card,styles in [('P01',['fast']),('P04',['riff1'] if args.short else ['riff1','riff2','riff3'])]:
            ref,audio,_=source(card)
            for style in styles:
                for spacing in args.intervals:
                    for gap in ([0] if args.joined else [4,18]):
                        for copies in (1,3):
                            data,r=excerpt(ref,audio,style,spacing,gap,copies)
                            x=convert(data,rate)
                            for f in args.flags:
                                if sha(exe)!=meta['binary']:
                                    raise ValueError("Build changed")
                                tag=f'{f}-{rate}-{card}-{style}-{spacing}-{gap}-{copies}'
                                record,_=replay(exe,x,f,rate=rate)
                                s,v=diagnostics(r,record['events'],len(x),rate)
                                path=out/(tag+'.json.gz')
                                payload=json.dumps(dict(reference=r,raw=record,score=s),allow_nan=False).encode()
                                path.write_bytes(gzip.compress(payload,compresslevel=2,mtime=0))
                                meta['rows'].append(dict(tag=tag,rate=rate,card=card,style=style,interval=spacing,gap=gap,
                                    copies=copies,flags=f,hash=sha(path),pcm=digest(x.tobytes()),notes=v,fp=s['fp'],open=s['open']))
                print(rate,style,len(meta['rows']),flush=True)
                write(out/'run.json',meta)
        for f in args.flags:
            for k in (1,3):
                print(rate,f,k,total([z for z in meta['rows'] if z['rate']==rate and z['flags']==f and z['copies']==k]),flush=True)
    meta['end']=stamp()
    write(out/'run.json',meta)


if __name__=='__main__':
    main()
