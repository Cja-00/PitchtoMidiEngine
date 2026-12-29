"""Single-instance paced comparison of the assembled local releases.

Use the same whole development takes and 64-frame clock as the archived
comparison. No ASIO, Live or synth. Avoid other test activity while paced.
"""
import argparse
import gzip
import json
from pathlib import Path
import sys
import numpy as np

import phase6_capture as pc
from phase6_score import captured, decode, summary
from v04_eval import (FAST, CONTROL, OUT, RATE, annotate, delivered, folder, source,
                      read, write, digest, sha, stamp, metrics, display)

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native.v04.stage import MODULE

INSTALL=Path.home()/'AppData/Local/Programs/Common/VST3'
CLOCK='c3678e64946647a8f6854cf31740168962dcfb918d3bddbc8b0d778ffb104d96'
RAPID='61984fd59f16615d363cd3b4d14f7d257431e0c299b9a30e32cb42960a30c075'


def checked_module():
    package=OUT.parent/'v04-package'
    expected=(package/'validated-module.sha256').read_text(encoding='ascii').strip().lower()
    if (len(expected)!=64 or sha(package/'unpacked'/MODULE)!=expected
            or sha(OUT.parent/'v04-articulate'/MODULE)!=expected):
        raise ValueError("Package verification failed")
    return expected


def event_key(row):
    # Bend word belongs to the MIDI channel and carries no VST note ID.
    sample,_,kind,ch,key,val,ident,tuning=row
    return sample,kind,ch,key,val,ident if kind!=2 else -1,tuning


def verify_wire(card,frames,rows,flags,reference):
    name=f'{flags}/{card}-0'
    entry=read(reference/'run.json')['results'][name]
    pack=reference/(name+'.events.gz')
    data=gzip.decompress(pack.read_bytes())
    if sha(pack)!=entry['compressed'] or digest(data)!=entry['raw']:
        raise ValueError('Changed replay')
    expected=delivered(json.loads(data),frames)
    for i,(direct,observed) in enumerate(zip(expected,rows,strict=True)):
        if event_key(direct)!=event_key(observed):
            raise ValueError(f'Wire mismatch {card} {i} {direct} {observed}')


def combined(scores):
    matched=[n for s in scores for n in s['matched']]
    extras=[e for s in scores for e in s['extras']]
    # summary() reads the active flag on an extra, not its position relative
    # to other takes. Separate clocks never enter one association problem.
    z=summary(matched,extras)
    for t in (20,30):
        z['range'+str(t)]=[sum(m['hit'] and m['beforeOff'] and m['bounds'][i]<=t
                              for m in matched) for i in (1,0)]
    z['swaps']=sum(s['swaps'] for s in scores)
    z['open']=sum(s['open'] for s in scores)
    return z


def analyze(directory,dest,cards,reference,module):
    meta=read(directory/'run.json')
    plugin=meta['plugin']
    if (plugin!='v04' or not meta.get('end') or meta['host']!=CLOCK or meta['binary']!=module):
        raise ValueError('Unexpected or incomplete run')
    dest.mkdir()
    scores=[]
    hashes={}
    for card in cards:
        ref,audio,frozen=source(card)
        rec=meta['cards'][card]
        if rec['input']!=digest(audio.astype('<f4',copy=False).tobytes()):
            raise ValueError('Different input')
        rows=list(captured(directory,card,ref,'scheduled'))
        verify_wire(card,ref['frames'],rows,None,reference)
        parsed=decode(rows)
        s=annotate(ref,parsed)
        s.update(reference=frozen['reference'],source=ref['source'],cost=rec['costs'])
        display(f'{directory.name}/{card}',metrics(s))
        scores.append(s)
        path=dest/(card+'.json')
        write(path,s)
        hashes[card]=sha(path)
    report=dict(path=str(directory),manifest=sha(directory/'run.json'),plugin=plugin,
                files=hashes,fast=combined([s for s in scores if s['card'] in FAST]),
                allCards=combined(scores))
    for name,selection in [('fastClock',FAST),('clock',cards)]:
        ts=[]
        for c in cards:
            if c in selection:
                t=pc.clock(directory/(c+'.clock'),meta['cards'][c]['frames']).copy()
                if ts:
                    t[:,0]+=ts[-1][-1,0]
                ts.append(t)
        report[name]=pc.measure(np.vstack(ts))
    print(directory,report['fast'],report['fastClock'],flush=True)
    write(dest/'summary.json',report)
    return report


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--reference',default='PlayerTakes')
    ap.add_argument('--capture',help='Recheck a finished local capture, without replay')
    args=ap.parse_args()
    if not args.reference.isalnum() or (args.capture is not None and not args.capture.isalnum()):
        ap.error('Use local alphanumeric trial names')
    reference=OUT/args.reference
    dest=folder(args.name)
    plan=[('first',FAST+CONTROL),('repeat',FAST)]
    module=checked_module()
    if sha(INSTALL/MODULE)!=module:
        raise ValueError('Wrong installed version')
    pc.ENGINES.update(v04=INSTALL/MODULE)
    pc.PINNED.update(v04=module)
    run=dict(start=stamp(),args=vars(args),plan=plan,script=sha(Path(__file__)),
             replay=sha(reference/'run.json'),module=module,results={})
    write(dest/'run.json',run)
    for name,cards in plan:
        root=(OUT/args.capture if args.capture else dest)/name
        if not args.capture:
            frozen=pc.artifacts('v04')
            if frozen['host']!=CLOCK:
                raise ValueError('Clock host drift')
            pc.capture(root,'v04',cards,lambda c:source(c)[1],frozen)
        run['results'][name]=analyze(root,dest/(name+'-score'),cards,reference,module)
        write(dest/'run.json',run)
    run['end']=stamp()
    write(dest/'run.json',run)


if __name__=='__main__':
    main()
