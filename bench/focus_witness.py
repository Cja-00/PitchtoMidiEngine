"""Remove just the low string from the 240 natural-bass Context pairs.

Both signals are generated offline from the previously authorized N01 and
N02 development takes. Verify each reconstructed mixed input and the labels
first. Each independent replay receives a single channel, no oracle data.
"""
import argparse
import gzip
import json
from pathlib import Path
import statistics
import struct
from unittest.mock import patch

import numpy as np

from focus_context import ARMS, OUT, ROOT as MIX, encode, producer
from v04_initial import replay_batch
from v06_eval import delivered, decode, read, sha, stamp, write
import v06_long as long
from v06_release import matched_builds
from v06_sustain import (MS, RATE, START, at, bed, compress, convert, data,
                         grade, need, until, validate)

ROOT = OUT/'ContextAlone'
SCRIPT = Path('bench/focus_witness.py')


def actual(record, slot, rate, frames):
    def tick(t):
        return (t*RATE+rate-1)//rate
    voices, issues, setup = decode((tick(u),tick(d),*e) for u,d,*e in delivered(record['events'],frames))
    need(not issues and not setup, 'Invalid voice ownership')
    m = record['result']['matched'][slot]
    v = next((v for v in voices if v['seq']==m.get('seq')),None)
    need(bool(v)==m['hit'], 'Missing ID')
    if v:
        need(v['on']==m['d'] and v['off']==m['actualOff'] and v['id']==m['voice'],
             'Voice alignment')
    def held(t):
        return bool(v and v['on']<=t<until(v) and abs(at(v,t)-m['key'])<=.5)
    z=m['off']-20*MS
    tight=held(z) and m['release'] is not None and -16<=m['release']<=80
    return dict(hit=m['hit'],tune=m['inTune'],valid=m['valid'],held=held(z),tight=tight,
                after=[held(m['on']+k*MS) for k in (500,1000,2000,3000)],
                release=m.get('release'),duration=((v['off']-v['on'])/MS if v and v['off'] else None))


def level(x,stop):
    rms=float(np.sqrt(np.mean(x[stop-100*MS:stop].astype(np.float64)**2)))
    return round(20*np.log10(max(rms,1.e-12)),3)


def controls(i):
    with patch.object(long,'change_band',lambda x,h:x.astype(float)):
        for key, x, ref in long.trials(i):
            _,h,db,timing=key
            if timing=='solo':
                continue
            tone=ref['notes'][1]
            start=tone['on']-START
            end=tone['off']
            high, note=bed(data('N02'),2*(i%6)+h-2,False,end-start)
            need(tone==long.move(note,start,end,note['id']), 'Wrong upper label')
            y=np.zeros_like(x)
            y[start:end]=high*np.float32(10**(db/20))
            y*=np.float32(.5)
            target=dict(ref,notes=[tone])
            validate(target)
            need(tone['on']+3000*MS < end-20*MS and abs(y).max()<1, 'Reference too short')
            yield key,x,ref,y,target


def run():
    before=matched_builds()
    meta=read(MIX/'run.json')
    need(meta['end'] and meta['source']==producer(), 'Wrong context')
    existing={(r['rate'],tuple(r['key'])):r for r in meta['rows'] if r['condition']=='plain'}
    need(len(existing)==240,'Expected all 240 control rows')
    result=dict(start=stamp(),parent=sha(MIX/'run.json'),source=producer(),script=sha(SCRIPT),
                rows=[],files={})
    ROOT.mkdir()
    for i in range(15):
        inputs=list(controls(i))
        for rate in (48000,44100):
            file=f'{i}-{rate}.json.gz'
            need(sha(MIX/file)==meta['files'][file], 'Different mixed results')
            prior={tuple(r['key']):r for r in json.loads(gzip.decompress((MIX/file).read_bytes()))
                   if r['condition']=='plain'}
            traces=[]
            for key,x,ref,y,target in inputs:
                pair=existing[rate,tuple(key)]
                source=prior[tuple(key)]
                paired=convert(x,rate)
                need(pair['pcm']==encode(paired) and source['reference']==ref,'Wrong source')
                mono=convert(y,rate)
                packet=struct.pack('<4i',rate,len(mono),13,64)+mono.astype('<f8').tobytes()
                note=target['notes'][0]
                row=dict(key=key,rate=rate,mix=pair['pcm'],alone=encode(mono),parent=note['id'],
                         startRms=level(y,note['on']+100*MS),endRms=level(y,note['off']-20*MS))
                trace=dict(key=key,reference=target)
                for arm,exe in ARMS.items():
                    events,=replay_batch(exe,packet,None)
                    clean,score=grade(target,events,rate,len(mono))
                    trace[arm]=dict(events=events,result=score)
                    row[arm]=dict(alone=actual(trace[arm],0,rate,len(mono)),
                                  mixed=actual(source[arm],1,rate,len(paired)))
                    a,m=row[arm]['alone'],row[arm]['mixed']
                    need(a['tight']==clean['stopped'] and m['tight']==pair[arm]['upper'] and
                         a['hit']==clean['low'] and m['hit']==pair[arm]['high80'], 'Grade changed')
                result['rows'].append(row)
                traces.append(trace)
            compress(ROOT/file,traces)
            result['files'][file]=sha(ROOT/file)
            print(stamp(),i,rate,len(result['rows']),flush=True)
        write(ROOT/'run.json',result)
    need(result['source']==producer() and matched_builds()==before and
         result['script']==sha(SCRIPT) and len(result['rows'])==240, 'Changed sources')
    result['end']=stamp()
    write(ROOT/'run.json',result)


def verify():
    x=read(ROOT/'run.json')
    original=read(MIX/'run.json')
    need(x.get('end') and x['parent']==sha(MIX/'run.json') and x['script']==sha(SCRIPT)
         and x['source']==original['source'] and len(x['files'])==30, 'Setup changed')
    for file,value in x['files'].items():
        need(sha(ROOT/file)==value, 'Different event packet')
    wanted={(r['rate'],tuple(r['key'])):r['pcm'] for r in original['rows'] if r['condition']=='plain'}
    present={(r['rate'],tuple(r['key'])):r['mix'] for r in x['rows']}
    need(len(x['rows'])==len(present)==240 and present==wanted, 'Incomplete pairing')
    return x['rows']


def report(rows):
    for h in (2,3):
        for db in (-6,-15):
            z=[r for r in rows if r['key'][1:3]==[h,db]]
            print(h,db,len(z),'median dBFS',*[round(statistics.median(t[k] for t in z),2)
                                              for k in ('startRms','endRms')])
            for arm in ARMS:
                for stage in ('alone','mixed'):
                    events=[r[arm][stage] for r in z]
                    print(arm,stage,sum(t['hit'] for t in events),
                          *[sum(t['after'][j] for t in events) for j in range(4)],
                          sum(t['held'] for t in events),sum(t['tight'] for t in events),
                          round(100*sum(t['tune'] for t in events)/sum(t['valid'] for t in events),1))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('task', choices=('run','verify','report'))
    args=cli.parse_args()
    if args.task=='run':
        run()
    done=verify()
    if args.task=='report':
        report(done)
    else:
        print('Verified',len(done),'paired exposures')
