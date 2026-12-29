"""Paired spacing test on development DI. Preserve the v0.3 derivative and scorer."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from v04_eval import BUILD, RATE, MS, folder, replay, sha, source, stamp, write, digest
from v03_spacing import excerpt, diagnostics, total
from phase6_surge import convert


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--flags',type=int,nargs='+',default=[127,None])
    ap.add_argument('--rates',type=int,nargs='+',default=[48000,44100],choices=[48000,44100])
    ap.add_argument('--intervals',type=int,nargs='+',default=[120,95,75,60],choices=[120,95,75,60])
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--joined',action='store_true',help='Crossfade into the next attack, no zero gap. Up to 95 ms.')
    ap.add_argument('--short',action='store_true',help='Only the fastest scale and first riff')
    args=ap.parse_args()
    if not args.build.startswith('v04-') or not args.build.replace('-','').isalnum():
        ap.error('Use a v04- build name')
    if args.joined:
        args.intervals=[i for i in args.intervals if i<=95]
        if not args.intervals:
            ap.error('Join needs an interval of at most 95 ms')
    out=folder(args.name)
    exe=BUILD.parent/args.build/'replay-native.exe'
    meta=dict(begin=stamp(),config=vars(args),script=sha(Path(__file__)),base=sha(Path('bench/v03_spacing.py')),binary=sha(exe),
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
