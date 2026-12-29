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
from phase6_score import captured, decode, score, summary
from v03_eval import (FAST, CONTROL, OUT, RATE, annotate, delivered, folder, source,
                      read, write, digest, sha, stamp, metrics, display)

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'native/v03'))
from stage import MODULE

INSTALL=Path.home()/'AppData/Local/Programs/Common/VST3'
P6=Path(pc.MODULE.parent.parent.parent.name)/'Contents/x86_64-win'/pc.MODULE.name
CLOCK='c3678e64946647a8f6854cf31740168962dcfb918d3bddbc8b0d778ffb104d96'
FIRST_PACKAGE='4b9811be431a26cedd1cd23db8394528cc09a190c27bd1c5ce4327db14da11d6'
RAPID='61984fd59f16615d363cd3b4d14f7d257431e0c299b9a30e32cb42960a30c075'
OLD='fa7d4c215edd49354e0c850b8c4f58f259e112d7e2420afdb30e962ef9f75dd8'
ARCHIVE=['Built/1p6','Built/2p6','Controls/2v01','Controls/3v01','Controls/1mg3','Controls/4mg3']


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


def analyze(directory,dest,cards,reference,rapid=RAPID):
    meta=read(directory/'run.json')
    plugin=meta['plugin']
    expected={**pc.PINNED,'v03':rapid,'p6':OLD}
    if (not meta.get('end') or meta['host']!=CLOCK or meta['binary']!=expected[plugin]
            or (plugin=='mg3' and meta['preset']!=expected['state'])):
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
        if plugin in ('p6','v03'):
            verify_wire(card,ref['frames'],rows,127 if plugin=='v03' else 0,reference)
        parsed=decode(rows)
        # Keep competitor RPN settings, member state and cleanup diagnostics.
        s=score(ref,parsed) if plugin=='mg3' else annotate(ref,parsed)
        s.update(reference=frozen['reference'],source=ref['source'],cost=rec['costs'])
        if plugin!='mg3':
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
    ap.add_argument('--mode',choices=['paced','archive','read','rapid'],default='paced')
    ap.add_argument('--capture',help='For read mode only, existing v03 run name')
    ap.add_argument('--reference',default='Shipping')
    args=ap.parse_args()
    if not args.reference.isalnum() or (args.mode=='read' and not (args.capture or '').isalnum()):
        ap.error('Use local alphanumeric trial names')
    reference=OUT/args.reference
    dest=folder(args.name)
    plan=[('first','v03',FAST+CONTROL),('paired','p6',FAST),('repeat','v03',FAST)]
    rapid=RAPID
    if args.mode=='rapid':
        plan=[('first','v03',FAST),('repeat','v03',FAST)]
    elif args.mode=='read':
        original=read(OUT/args.capture/'run.json')
        if original['args']['mode']=='rapid':
            plan=[('first','v03',FAST),('repeat','v03',FAST)]
        elif original['args']['mode']!='paced':
            ap.error('Expected a paced capture')
        if args.reference=='CompareSelected':
            rapid=FIRST_PACKAGE
    if args.mode=='archive':
        plan=[(p,read(pc.WORK/p/'run.json')['plugin'],FAST) for p in ARCHIVE]
    else:
        pc.ENGINES.update(v03=INSTALL/MODULE,p6=INSTALL/P6)
        pc.PINNED.update(v03=RAPID,p6=OLD)
    run=dict(start=stamp(),args=vars(args),plan=plan,script=sha(Path(__file__)),
             replay=sha(reference/'run.json'),results={})
    write(dest/'run.json',run)
    for key,plugin,cards in plan:
        if args.mode in ('paced','rapid'):
            root=dest/key
            frozen=pc.artifacts(plugin)
            if frozen['host']!=CLOCK:
                raise ValueError('Clock host drift')
            pc.capture(root,plugin,cards,lambda c:source(c)[1],frozen)
        else:
            root=pc.WORK/key if args.mode=='archive' else OUT/args.capture/key
        name=Path(key).name
        run['results'][name]=analyze(root,dest/(name+'-score'),cards,reference,rapid)
        write(dest/'run.json',run)
    run['end']=stamp()
    write(dest/'run.json',run)


if __name__=='__main__':
    main()
