"""Test separate takes of the same pick, irregular spacing and a ringing neighbour.

Only the user's P04 development attacks and a continuous N01 excerpt. No
pitch shifting or stored derivatives. Compare paired inputs only. Source
labels never cross the replay interface.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import numpy as np

from v04_eval import (BUILD, MS, RATE, RAPID, annotate, delivered, digest, folder,
                      read, replay, sha, source, stamp, write)
from phase6_score import at, decode, until
from phase6_surge import convert


def varied(line, bass, interval, mixed):
    ref, audio, _ = line
    low, drone, _ = bass
    if (ref['card']!='P04' or low['card']!='N01' or ref['split']!='development'
            or low['split']!='development' or interval not in (62,78,94)):
        raise ValueError('Only the paired development controls')
    ns = ref['notes']
    if len(ns)!=90 or [n['key'] for n in ns[:30]]*3!=[n['key'] for n in ns]:
        raise ValueError('Unexpected source ordering')
    # Rotate the three existing passes. Keep successive different pitches
    # in the original order. Change alignment, gap and level naturally.
    rng = np.random.default_rng(1729+interval)
    step = rng.integers((interval-7)*MS,(interval+7)*MS+1,90)
    t = 751*MS + 19
    end = t + int(step.sum()) + 360*MS
    x = np.zeros(end+350*MS,dtype='<f4')
    notes = []
    start = low['notes'][0]
    if mixed:
        offset = start['on']-200*MS
        if offset<0 or offset+end>=start['offLo']:
            raise ValueError('Outside sounding bass')
        x[:end] = drone[offset:offset+end]
        x[:8*MS] *= np.linspace(0,1,8*MS)
        x[end-8*MS:end] *= np.linspace(1,0,8*MS)
        notes.append(dict(id=start['id'],key=start['key'],initial=start['initial'],
                          on=start['on']-offset,lo=start['lo']-offset,hi=start['hi']-offset,
                          off=end,offLo=end-8*MS,offHi=end,endType='gate',style='held',
                          confidence='imposed',excerpt=[offset,offset+end],copy=-1))
    pre = 7*MS
    widths = [int(s) for s in rng.integers(2*MS,6*MS+1,len(step)+1)]
    for i,duration in enumerate(step):
        j,c = divmod(i,3)
        n = ns[j+30*((j+c+interval)%3)]
        a = n['on']-pre
        b = a + int(duration) + widths[i+1]
        if a<0 or b>n['off'] or b-a<40*MS:
            raise ValueError("Bad source window")
        clip = audio[a:b].copy()
        clip[:widths[i]] *= np.linspace(0,1,widths[i])
        clip[-widths[i+1]:] *= np.linspace(1,0,widths[i+1])
        off = t-pre+len(clip)
        x[t-pre:off] += clip
        notes.append(dict(id=n['id'],key=n['key'],initial=n['initial'],on=t,lo=t-pre,hi=t+pre,
                          off=off,offLo=off-widths[i+1],offHi=off,endType='gate',
                          style='alternating',confidence='imposed',excerpt=[a,b],copy=c))
        t += int(duration)
    if not np.isfinite(x).all() or np.max(np.abs(x))>=1:
        raise ValueError("Clipped mixture")
    return x,dict(card='P04',rate=RATE,frames=len(x),split='development-derivative',
                  notes=notes,interval=interval,bass=mixed,
                  original=[ref['source']]+([low['source']] if mixed else []))


def results(ref, events, rate, length):
    def src(v):
        return (v*RATE+rate-1)//rate
    voices = decode((src(u),src(d),*other) for u,d,*other in delivered(events,length))
    s = annotate(ref,voices)
    bass = s['matched'][0] if ref['bass'] else None
    observed = []
    for n,m in zip(ref['notes'],s['matched'],strict=True):
        if n['copy']==-1:
            continue
        t = n['on']+30*MS
        live = [v for v in voices[0] if v['on']<=t<until(v)]
        def kept(note,expected):
            return note['hit'] and any(v['seq']==note['seq'] and abs(at(v,t)-expected)<=.5 for v in live)
        lower = bass is None or kept(bass,ref['notes'][0]['initial'])
        timely = m['hit'] and m['ms']<=30 and m['beforeOff']
        clear = timely and not m['wrong'] and kept(m,n['initial']) and lower and len(live)==1+int(ref['bass'])
        observed.append(dict(id=n['id'],repeat=n['copy']>0,by30=timely,clean=clear,
                             kept=lower,merged=m['merged'],hit=m['hit']))
    row = dict(n=len(observed),fp=s['fp'],open=s['open'],early=s['early'],
               by30=sum(n['by30'] for n in observed),merged=sum(n['merged'] for n in observed),
               clean=sum(n['clean'] for n in observed),kept=sum(n['kept'] for n in observed),
               repeats=sum(n['clean'] and n['repeat'] for n in observed))
    return row, dict(score=s,notes=observed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates',type=int,nargs='+',choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument('--flags',type=int,nargs='+',default=[RAPID,None])
    args = ap.parse_args()
    if not re.fullmatch('v04-[A-Za-z0-9-]+',args.build):
        ap.error('Expected private build')
    exe = BUILD.parent/args.build/'replay-native.exe'
    dest = folder(args.name)
    meta = dict(begin=stamp(),script=sha(Path(__file__)),setup=vars(args),binary=sha(exe),rows=[])
    line,bass = source('P04'),source('N01')
    for rate in args.rates:
        for mixed in (False,True):
            for interval in (62,78,94):
                x,ref = varied(line,bass,interval,mixed)
                audio = convert(x,rate)
                for f in args.flags:
                    if sha(exe)!=meta['binary']:
                        raise ValueError('Build changed')
                    raw,_ = replay(exe,audio,f,rate=rate)
                    row,detail = results(ref,raw['events'],rate,len(audio))
                    tag = f'{rate}-{int(mixed)}-{interval}-{f}'
                    path = dest/(tag+'.json.gz')
                    data = dict(reference=ref,raw=raw,**detail)
                    path.write_bytes(gzip.compress(json.dumps(data,allow_nan=False).encode(),mtime=0))
                    meta['rows'].append(dict(rate=rate,mixed=mixed,interval=interval,flags=f,tag=tag,
                                         pcm=digest(audio.tobytes()),sha=sha(path),**row))
                    write(dest/'run.json',meta)
            for f in args.flags:
                rows = [r for r in meta['rows'] if (r['rate'],r['mixed'],r['flags'])==(rate,mixed,f)]
                print(rate,'bass' if mixed else 'solo',f,{k:sum(r[k] for r in rows) for k in row},flush=True)
    meta['end'] = stamp()
    write(dest/'run.json',meta)


if __name__=='__main__':
    main()
