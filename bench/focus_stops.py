"""Distinguish actual responses to a mute from coincident spontaneous loss.

Compare each edited early upper mute with an existing natural-bass trial
in which the upper was left untouched at that time. One mono stream per
replay. No threshold or tracker changes. Retain complete event packets.
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
from unittest.mock import patch

import numpy as np

import v06_long as long
from focus_context import ARMS, encode, producer
from focus_witness import MIX, OUT, controls, verify as witnesses
from v04_initial import replay_batch
from v06_compare import need
from v06_eval import MS, RATE, delivered, decode, read, sha, write, stamp
from v06_sustain import at, until, grade, compress, convert
from v06_release import matched_builds

STOPS=(500,1200,2100)
ROOT=OUT/'ContextStops'
HERE=Path('bench/focus_stops.py')


def trials(i):
    uncut={tuple(key):(samples,ref) for key,samples,ref,_,_ in controls(i) if key[3]=='upper-first'}
    for delay in STOPS:
        gate=long.PICK+i*107+delay*MS
        with patch.object(long,'change_band',lambda x,h:x.astype(float)), patch.object(long,'MUTE',gate):
            for k,x,r in long.trials(i):
                if k[3]!='upper-first':
                    continue
                y,z=uncut[tuple(k)]
                need(r['notes'][0]==z['notes'][0] and r['notes'][1]['off']==gate
                     and z['notes'][1]['off']>gate+80*MS and
                     r['notes'][1]['on']==z['notes'][1]['on']==gate-delay*MS
                     and np.array_equal(x[:gate-8*MS],y[:gate-8*MS]),'Changed pre-mute input')
                yield delay,k,gate,x,r,y,z


def state(events,score,rate,frames):
    def ticks(t):
        return (t*RATE+rate-1)//rate
    vs,issues,setup=decode((ticks(u),ticks(d),*tail) for u,d,*tail in delivered(events,frames))
    need(not issues and not setup, 'Wire issue')
    ids={v['seq']:v for v in vs}
    def lookup(m):
        if m['hit']:
            v=ids[m['seq']]
            need(v['id']==m['voice'] and v['ch']==m['ch'] and v['on']==m['d'] and
                 v['off']==m['actualOff'],'Incorrect voice')
            return v
    return [lookup(m) for m in score['matched']]


def assess(old,events,score,rate,frames,gate,common):
    def prefix(t):
        return [e for e in t if e[0]+1<common]
    need(prefix(old['events'])==prefix(events),'Different pre-mute events')
    previous=state(old['events'],old['result'],rate,frames)
    now=state(events,score,rate,frames)
    lower,upper=[m['key'] for m in score['matched']]
    def active(v,key,t):
        return bool(v and v['on']<=t<until(v) and abs(at(v,t)-key)<=.5)
    bass,high=now
    before=active(high,upper,gate-20*MS)
    ref=active(previous[1],upper,gate+80*MS)
    if before:
        need(previous[1] and high['id']==previous[1]['id'] and high['on']==previous[1]['on']
             and high['ch']==previous[1]['ch'], 'Changed matched upper')
    off=(high['off']-gate)/MS if high and high['off'] else None
    prompt=before and off is not None and -8<=off<=80
    continued=active(bass,lower,gate+150*MS)
    clean=prompt and ref and continued and not score['fp'] and not score['open']
    return dict(hit=bool(high),before=before,control=ref,eligible=before and ref,
                prompt=prompt,responsive=prompt and ref,bass=continued,clean=clean,
                release=off,extras=score['fp'],open=score['open'])


def run():
    images=matched_builds()
    meta=read(MIX/'run.json')
    need(meta['source']==producer(),'Different engine or source')
    expected={(t['rate'],tuple(t['key'])):t['mix'] for t in witnesses()}
    doc=dict(start=stamp(),script=sha(HERE),source=producer(),parent=sha(MIX/'run.json'),
             rows=[],files={})
    ROOT.mkdir()
    for i in range(15):
        batch=list(trials(i))
        need(len(batch)==12,'Wrong batch')
        for rate in (48000,44100):
            f=f'{i}-{rate}.json.gz'
            need(sha(MIX/f)==meta['files'][f], 'Unrecognised comparison')
            prior={tuple(r['key']):r for r in json.loads(gzip.decompress((MIX/f).read_bytes()))
                   if r['condition']=='plain'}
            traces=[]
            cache={}
            for delay,k,gate,x,r,y,z in batch:
                a=convert(x,rate)
                key=tuple(k)
                if key not in cache:
                    cache[key]=convert(y,rate)
                b=cache[key]
                paired=expected[rate,key]
                need(paired==encode(b) and prior[key]['reference']==z and np.isfinite(a).all()
                     and abs(a).max()<1,'Unknown source')
                common=(gate-(8 if rate==RATE else 18)*MS)*rate//RATE
                need(np.array_equal(a[:common],b[:common]) and not np.array_equal(a,b),
                     'Non-causal control')
                record=dict(delay=delay,key=k,rate=rate,original=paired,pcm=encode(a),common=common)
                trace=dict(delay=delay,key=k,reference=r)
                packet=struct.pack('<4i',rate,len(a),13,64)+a.astype('<f8').tobytes()
                for name,exe in ARMS.items():
                    events,=replay_batch(exe,packet,None)
                    _,score=grade(r,events,rate,len(a))
                    record[name]=assess(prior[key][name],events,score,rate,len(a),gate,common)
                    trace[name]=dict(events=events,result=score)
                traces.append(trace)
                doc['rows'].append(record)
            compress(ROOT/f,traces)
            doc['files'][f]=sha(ROOT/f)
            write(ROOT/'run.json',doc)
            print(stamp(),i,rate,len(doc['rows']),flush=True)
    need(len(doc['rows'])==360 and images==matched_builds() and producer()==doc['source']
         and doc['script']==sha(HERE),'Different inputs or protocol')
    doc['end']=stamp()
    write(ROOT/'run.json',doc)


def verify():
    x=read(ROOT/'run.json')
    expected={(r['rate'],tuple(r['key']),ms):r['mix'] for r in witnesses()
              if r['key'][3]=='upper-first' for ms in STOPS}
    actual={(r['rate'],tuple(r['key']),r['delay']):r['original'] for r in x['rows']}
    need(x.get('end') and x['source']==read(MIX/'run.json')['source'] and x['parent']==sha(MIX/'run.json')
         and x['script']==sha(HERE) and len(x['rows'])==len(actual)==360 and expected==actual
         and len(x['files'])==30,'Incomplete mute evidence')
    for f,d in x['files'].items():
        need(sha(ROOT/f)==d, 'Unknown mute trace')
    return x['rows']


def report(rows):
    fields='hit before control eligible prompt responsive bass clean extras open'.split()
    print(*fields)
    for delay in STOPS:
        for pitch in (2,3):
            for name in ARMS:
                z=[r[name] for r in rows if r['delay']==delay and r['key'][1]==pitch]
                print(delay,pitch,name,len(z),*[sum(t[k] for t in z) for k in fields])


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('task',choices=('run','report','verify'))
    mode=ap.parse_args().task
    if mode=='run':
        run()
    rows=verify()
    if mode=='verify':
        print('Verified',len(rows),'mute controls')
    else:
        report(rows)
