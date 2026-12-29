"""Fixed development comparison using the same DI, scorer and clocks as v0.5."""
import argparse
from pathlib import Path
import re
from v03_eval import (FAST, CONTROL, DEV, MS, RATE, OUT as OLDER, source, replay, annotate,
                      delivered, collect, digest, read, sha, stamp, write, decode,
                      display, metrics, WORK)

PREVIOUS = OLDER.parent/'v05-candidate-evidence'
OUT = OLDER.parent/'v06'
BUILD = OUT.parent/'v06-focus'
CLARITY = (1 << 31) - 1
REASONS = ('Period', 'Spectrum fit', 'Articulation', 'Wave pair', 'Damping',
           'Pair end', 'Replaced', 'Chord', 'Short period', 'Fast stop',
           'Rising partials', 'Re-pick', 'Repeated pitch', 'Change',
           'Old note ended', 'Overlapping pick', 'Low period', 'Over bass',
           'New period', 'Chord mute', 'Pluck', 'Decay', 'Low attack', 'Soft group', 'Resolution', 'New series', 'Superposed', 'Prediction', 'Settled end', 'Isolated end', 'Post-contact strike', 'Contact check', 'Upper probe', 'Unmasked')
ON = {0, 1, 2, 3, 7, 8, 10, 11, 12, 13, 15, 16, 17, 18, 20, 22, 23, 24, 25, 26, 30, 33}


def folder(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', name):
        raise ValueError("Use a new experiment name")
    root = OUT/name
    root.mkdir(parents=True)
    return root


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--flags',type=lambda v:None if v=='default' else int(v),nargs='+',default=[CLARITY,None])
    ap.add_argument('--cards',nargs='+',choices=DEV,default=FAST)
    ap.add_argument('--all',action='store_true')
    ap.add_argument('--prefix',type=int,nargs='+',default=[0])
    ap.add_argument('--width',type=int,choices=[32,64,128,256],default=64)
    ap.add_argument('--clock',choices=['block','requested','ideal'],default='ideal')
    ap.add_argument('--sensitivity',type=int,choices=range(-12,13),default=0)
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--reasons',action='store_true')
    args=ap.parse_args()
    if args.all:
        args.cards=list(FAST+CONTROL)
    if (not re.fullmatch('v06-[A-Za-z0-9-]+',args.build) or not all(0<=p<48000 for p in args.prefix)
            or any(len(set(a))!=len(a) for a in (args.cards,args.flags,args.prefix))):
        ap.error("Duplicate or invalid condition")
    if any(f is not None and not (0 <= f <= 0xffffffff) for f in args.flags):
        ap.error("Expected 32-bit unsigned flags or default")
    path=OUT.parent/args.build
    exe=path/'replay-native.exe'
    root=folder(args.name)
    meta=dict(begin=stamp(),setup=vars(args),binary=sha(exe),sources=read(path/'sources.json'),
              scorer=sha(Path('bench/phase6_score.py')),script=sha(Path(__file__)),base=sha(Path('bench/v03_eval.py')),results={})
    for f in args.flags:
        (root/str(f)).mkdir()
    write(root/'run.json',meta)
    print('arm/card-offset n by20/30/50/80 clean20/30 extra merge median/p95 id% early late hang filled good neighbours/chords')
    for c in args.cards:
        ref,audio,frozen=source(c)
        for p in args.prefix:
            for f in args.flags:
                if sha(exe)!=meta['binary']:
                    raise ValueError('Build changed')
                row=collect(root/str(f),c,ref,audio,frozen,exe,f,p,args)
                if f==CLARITY and not p and not args.sensitivity:
                    baseline=read(PREVIOUS/'PlayerTakes/None'/f'{c}-0.json')
                    if baseline['eventHash']!=row['raw']:
                        raise ValueError(f"Clarity reference drift on {c}")
                meta['results'][f'{f}/{c}-{p}']=row
                write(root/'run.json',meta)
    if sha(exe)!=meta['binary']:
        raise ValueError('Build changed')
    meta['end']=stamp()
    write(root/'run.json',meta)


if __name__=='__main__':
    main()
