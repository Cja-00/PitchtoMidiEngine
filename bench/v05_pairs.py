"""Replay date-A simultaneous and staggered interval cuts on the mono input.

Unreviewed cues support a fixed snapshot check. No event timing, onset
quality or release claim is made from these coarse guide times.
"""
import argparse
import base64
import gzip
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from phase6_score import at, until
from phase6_surge import convert
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, decode, delivered, digest, folder,
                      replay, sha, stamp, write)


READ = """
import {cards} from './bench/cards.mjs'
for (const {audio,meta} of cards()) {
  if (!['N03','N04','N05'].includes(meta.card)) continue
  const data=Buffer.from(Float32Array.from(audio).buffer).toString('base64')
  console.log(JSON.stringify({meta,data}))
}
"""


def recorded():
    here = Path(__file__).resolve().parents[1]
    proc = subprocess.run(['node','--input-type=module','-e',READ],cwd=here,
                          timeout=150,capture_output=True,check=True)
    seen = set()
    for line in proc.stdout.splitlines():
        item = json.loads(line)
        meta = item['meta']
        if (meta['session']!='date-A' or meta['split']!='dev' or meta['rate']!=RATE
                or meta['card'] not in ('N03','N04','N05') or meta['id'] in seen
                or meta['labelState']!='unreviewed' or len(meta['cues'])!=2):
            raise ValueError('Unexpected source')
        seen.add(meta['id'])
        samples = np.frombuffer(base64.b64decode(item['data'],validate=True),'<f4')
        if len(samples)!=meta['frames']:
            raise ValueError('Incomplete excerpt')
        yield meta, samples
    if len(seen)!=30:
        raise ValueError('Missing cuts')


def assess(meta, events, rate, frames):
    def tick(t):
        return (t*RATE+rate-1)//rate
    vs,issues,rpn = decode((tick(a),tick(b),*rest) for a,b,*rest in delivered(events,frames))
    if issues or rpn:
        raise ValueError('Wire mismatch')
    keys = sorted(c['key'] for c in meta['cues'])
    if keys not in ([36,48],[36,55]):
        raise ValueError('Different interval')
    last = max(c['at'] for c in meta['cues'])
    moments = [last+dt*MS for dt in (100,200,450)]
    if moments[-1]>=meta['frames']:
        raise ValueError('Incomplete interval')
    seen = []
    for t in moments:
        active = [v for v in vs if v['on']<=t<until(v)]
        pitches = sorted((at(v,t),v['id']) for v in active)
        correct = len(pitches)==2 and all(abs(p-k)<=.5 for (p,_),k in zip(pitches,keys))
        seen.append(dict(when=t,sounding=pitches,both=correct))
    same = all(p['both'] for p in seen) and len({tuple(v[1] for v in p['sounding']) for p in seen})==1
    return dict(upper=keys[1],first=seen[0]['both'],both=seen[1]['both'],later=seen[2]['both'],
                same=same,onsets=len(vs),open=sum(v['off'] is None for v in vs)),seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates',type=int,nargs='+',choices=(48000,44100),default=[RATE,44100])
    ap.add_argument('--flags',type=lambda v: None if v=='default' else int(v),nargs='+',
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build)
            or any(f is not None and not 0<=f<=0x7fffffff for f in args.flags)
            or any(len(set(x))!=len(x) for x in [args.rates,args.flags])):
        ap.error('Invalid settings')
    dest = folder(args.name)
    player = OUT.parent/args.build/'replay-native.exe'
    control = OUT.parent/'v04-articulate'/'replay-native.exe'
    header = dict(begin=stamp(),setup=vars(args),binary=sha(player),control=sha(control),
                  script=sha(Path(__file__)),reader=sha(Path(__file__).with_name('cards.mjs')),rows=[])
    for meta,samples in recorded():
        for rate in args.rates:
            x = convert(samples,rate)
            if not np.isfinite(x).all() or np.max(abs(x))>=1:
                raise ValueError('Invalid PCM')
            for flag in args.flags:
                raw,_ = replay(control if flag==ARTICULATE else player,x,flag,rate=rate)
                if sha(player)!=header['binary'] or sha(control)!=header['control']:
                    raise ValueError('Changed binary')
                row,details = assess(meta,raw['events'],rate,len(x))
                path = dest/f"{meta['id']}-{rate}-{flag}.json.gz"
                doc = json.dumps(dict(meta=meta,raw=raw,details=details),allow_nan=False).encode()
                path.write_bytes(gzip.compress(doc,compresslevel=2,mtime=0))
                header['rows'].append(dict(id=meta['id'],rate=rate,flags=flag,pcm=digest(x.tobytes()),
                                           name=path.name,trace=sha(path),**row))
                print(meta['id'],rate,flag,row,flush=True)
        write(dest/'run.json',header)
    header['end'] = stamp()
    write(dest/'run.json',header)


if __name__ == '__main__':
    main()
