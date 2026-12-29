"""Early low-string octave and noise check on verified date-A development cuts.

Cues are unreviewed. This diagnoses the first audible pitch, independently
of the full unshifted screen and Session B development scoring. Preserve
the lead-in and sample offset, and avoid classifying the click by ear here.
"""
import argparse
import base64
import gzip
import json
from pathlib import Path
import re
import struct
import subprocess

import numpy as np
from phase6_surge import convert
from v04_initial import OFFSETS, first, replay_batch
from v05_eval import (ARTICULATE, BUILD, MS, OUT, RATE, digest, folder, sha, stamp, write)


SCRIPT = """
import {cards} from './bench/cards.mjs'
for (const {audio,meta} of cards()) {
  if (!['N01','N02','N06','Z01'].includes(meta.card)) continue
  const start = meta.card === 'Z01' ? 0 : Math.max(0,meta.cues[0].at - 250*48)
  const end = Math.min(audio.length,meta.card === 'Z01' ? 750*48 : meta.cues[0].at + 170*48)
  const b = Buffer.from(Float32Array.from(audio.slice(start,end)).buffer)
  console.log(JSON.stringify({meta,start,end,data:b.toString('base64')}))
}
"""


def clips():
    root = Path(__file__).resolve().parents[1]
    raw = subprocess.run(['node','--input-type=module','-e',SCRIPT],cwd=root,
                         check=True,timeout=120,capture_output=True).stdout
    seen = set()
    for line in raw.splitlines():
        item = json.loads(line)
        meta = item['meta']
        if (meta['session']!='date-A' or meta['split']!='dev' or meta['id'] in seen or
                meta['card'] not in ('N01','N02','N06','Z01') or meta['rate']!=RATE):
            raise ValueError('Unexpected source')
        seen.add(meta['id'])
        sound = np.frombuffer(base64.b64decode(item.pop('data'), validate=True), '<f4')
        if len(sound)!=item['end']-item['start'] or not len(sound):
            raise ValueError('Incomplete cut')
        key = 0 if meta['card']=='Z01' else meta['cues'][0]['key']
        yield item, key, sound
    if len(seen)!=49:
        raise ValueError('Missing verified date-A sources')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--flags',nargs='+',type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build)
            or any(f is not None and not 0<=f<=0x7fffffff for f in args.flags)
            or len(set(args.flags))!=len(args.flags)):
        ap.error('Invalid condition')
    exe = OUT.parent/args.build/'replay-native.exe'
    control = OUT.parent/'v04-articulate'/'replay-native.exe'
    dest = folder(args.name)
    result = dict(begin=stamp(), setup=vars(args), control=sha(control), binary=sha(exe),
                  script=sha(Path(__file__)), reader=sha(Path(__file__).with_name('cards.mjs')),
                  inputs=[], rows=[], traces={})
    records = []
    for item, key, sound in clips():
        result['inputs'].append(item)
        for rate in (RATE,44100):
            y = convert(sound, rate)
            for prefix in OFFSETS:
                x = np.pad(y,(prefix,0))
                if not np.isfinite(x).all() or np.max(abs(x))>=1:
                    raise ValueError('Clipped or non-finite input')
                info = dict(id=item['meta']['id'], pitch=key, rate=rate, offset=prefix,frames=len(x),
                            pcm=digest(x.tobytes()))
                packet = struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                records.append((info,packet))
    for i in range(0,len(records),80):
        batch = records[i:i+80]
        for f in args.flags:
            player = control if f == ARTICULATE else exe
            trace = replay_batch(player,b''.join(p for info,p in batch),f)
            if sha(exe)!=result['binary'] or sha(control)!=result['control']:
                raise ValueError('Changed replay')
            path = dest/f'{i}-{f}.json.gz'
            path.write_bytes(gzip.compress(json.dumps(trace,allow_nan=False).encode(),mtime=0))
            result['traces'][path.name] = sha(path)
            for index,((info,_),events) in enumerate(zip(batch,trace,strict=True)):
                observed = first(events,info)['observed']
                low = sum(e[1]==0 and e[3]==36 for e in events)
                result['rows'].append(dict(**info,trace=path.name,index=index,flags=f,
                                           first=observed,c2=low))
        print('through',i+len(batch),flush=True)
        write(dest/'run.json',result)
    result['end'] = stamp()
    write(dest/'run.json',result)


if __name__ == '__main__':
    main()
