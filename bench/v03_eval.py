"""Fast-playing study on existing development DI. No reserve route.

The ideal clock charges one output block after collection. The separate
paced host measures actual scheduling for the final build. Save raw traces
(inclusive sample u), matched IDs, extras and gaps to reproduce any claim.
"""
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import numpy as np
from phase6_capture import DEV, WORK, read, write, sha, digest, stamp
from phase6_score import MS, score, summary, decode, quantiles, until
from phase6_follow import longest_silence
from session_b import RATE, load_card

OUT = Path('bench-out/v03')
BUILD = OUT.parent/'v03-native'
FAST = ('P01','P03','P04')
CONTROL = ('P02','P05','Z01','N01','N02','N06')


def folder(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', name):
        raise ValueError("Use a new experiment name")
    root = OUT/name
    root.mkdir(parents=True)
    return root


def source(card):
    if card not in DEV:
        raise ValueError('Development only')
    p = WORK/'ref/development'/(card+'.json')
    ref = read(p)
    frozen = read(WORK/'finalSettings/13_0'/(card+'.json'))
    samples = load_card(card)
    if (ref['split']!='development' or ref['card']!=card or ref['rate']!=RATE
            or len(samples)!=ref['frames'] or sha(p)!=frozen['reference']
            or digest(samples.astype('<f4',copy=False).tobytes())!=
            read(WORK/'Built/1p6/run.json')['cards'][card]['input']):
        raise ValueError("Unrecognized label packet or input")
    return ref, samples, frozen


def replay(exe, audio, flags=None, sensitivity=0, width=64, rate=RATE, debug=False):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('PITCH_', 'RAPID_'))}
    if flags is not None:
        env['RAPID_FLAGS'] = str(flags)
    if debug:
        env['PITCH_DECISIONS'] = '1'
    packet = struct.pack('<4i', rate,len(audio),13,width) + audio.astype('<f8',copy=False).tobytes()
    run = subprocess.run([str(exe),'--sensitivity',str(sensitivity)],input=packet,env=env,
                         capture_output=True,check=True,timeout=180)
    return json.loads(run.stdout),run.stderr


def delivered(events, frames, prefix=0, width=64, clock='ideal'):
    """Remove only the known silent prefix after charging boundary alignment."""
    if width<=0 or clock not in ('ideal','block','requested'):
        raise ValueError("Use a fixed positive width and known clock")
    for u, kind, ch, key, val, ident in events:
        t = u+1
        if t>=frames:
            continue
        if t<prefix:
            raise ValueError("Event in silence before input")
        end = min(frames, (t//width+1)*width)
        d = t if clock=='requested' else (end//width+1)*width if clock=='ideal' else end
        yield t-prefix,d-prefix,kind,ch,key,val,ident,0.


def held(m, t):
    return m['hit'] and m['d']<=t and (m['actualOff'] is None or m['actualOff']>t)


def annotate(ref, decoded):
    s = score(ref,decoded)
    if s['issues'] or s['setup']:
        raise ValueError(f"Wire violations {s['issues']} {s['setup']}")
    ms = s['matched']
    ns = ref['notes']
    spans = sorted((v['on'],until(v)) for v in decoded[0])
    styles = {}
    for style in dict.fromkeys(n['style'] for n in ns):
        ii = [i for i,n in enumerate(ns) if n['style']==style]
        a,b = min(ns[i]['lo'] for i in ii),max(ns[i]['offHi'] for i in ii)
        styles[style] = summary([ms[i] for i in ii], [e for e in s['extras'] if a<=e['on']<b])
    s['styles'] = styles
    gaps = []
    if ref['card'] in ('P01','P04'):
        for i,(old,new) in enumerate(zip(ns,ns[1:])):
            a,b = old['off'],new['on']
            if a>=b or old['style']!=new['style']:
                continue
            silence = longest_silence(a,b,spans)
            m,n = ms[i],ms[i+1]
            both = m['hit'] and n['hit'] and m['beforeOff'] and n['beforeOff']
            gaps.append(dict(id=old['id'],start=a,end=b,ms=(b-a)/MS,quiet=silence/MS,
                             both=both,uncut=both and not m['early'],certain=old['offHi']<new['lo']))
    s['gaps'] = gaps
    if ref['card']=='P03':
        pairs = []
        for i,new in enumerate(ns):
            t = new['on']
            for j,old in enumerate(ns[:i]):
                if old['role']==new['role'] or old['off']<=t+30*MS:
                    continue
                m,n = ms[j],ms[i]
                prior = held(m,t-1)
                kept = prior and held(m,t+30*MS)
                incoming = n['hit'] and n['beforeOff'] and n['ms']<=30
                pairs.append(dict(old=old['id'],new=new['id'],prior=prior,kept=kept,
                                  separate=kept and incoming and m['ch']!=n['ch']))
        s['neighbours'] = dict(n=len(pairs),**{k:sum(p[k] for p in pairs)
                                               for k in ('prior','kept','separate')})
    delays = [m['release'] for m in ms if m['release'] is not None and m['kind']=='drop']
    s['drop'] = quantiles(delays)
    s['earlyTone'] = sum(m['hit'] and not m['wrong'] and held(m,m['on']+30*MS) for m in ms)
    return s


def metrics(s):
    gaps=s['gaps']
    return dict(n=s['attacks'],by=s['by'],clean=s['clean'],held30=s['earlyTone'],fp=s['fp'],tp=s['tp'],
                delay=s['delay'],merged=s['merged'],wrong=s['wrong'],bound=s['correct'],
                early=s['early'],late=s['late'],hanging=s['hanging'],drop=s['drop'],open=s['open'],
                gaps=len(gaps),filled=sum(not g['quiet'] for g in gaps),
                uncutQuiet=sum(g['quiet']>=10 and g['uncut'] for g in gaps),
                neighbours=s.get('neighbours'),chords=sum(bool(g['80']) for g in s['groups']))


def display(name,x):
    print(name,x['n'],x['by'][3:],x['clean'][3:5],x['fp'],x['merged'],
          '/'.join(f'{v:.1f}' if v is not None else '-' for v in x['delay']),
          f"{100*(x['bound'] or 0):.1f}%",x['early'],x['late'],x['hanging'],
          x['filled'],x['uncutQuiet'],x['neighbours'] or x['chords'],flush=True)


def collect(dest,card,ref,audio,frozen,exe,flags,prefix,cfg):
    tag=f'{card}-{prefix}'
    packet=np.pad(audio,(prefix,0)) if prefix else audio
    raw,log=replay(exe,packet,flags,cfg.sensitivity,cfg.width,debug=cfg.reasons)
    events=raw.pop('events')
    text=json.dumps(events,separators=(',',':')).encode()
    if flags==0 and not prefix and not cfg.sensitivity and digest(text)!=frozen['eventHash']:
        raise ValueError('Ensemble reference drift')
    h=dest/(tag+'.events.gz')
    h.write_bytes(gzip.compress(text,mtime=0,compresslevel=3))
    if log:
        (dest/(tag+'.log')).write_bytes(log)
    decoded=decode(delivered(events,len(packet),prefix,cfg.width,cfg.clock))
    s=annotate(ref,decoded)
    s.update(cost=raw,prefix=prefix,eventHash=digest(text),reference=frozen['reference'],source=ref['source'])
    path=dest/(tag+'.json')
    write(path,s)
    row=metrics(s)
    display(f'{dest.name}/{tag}',row)
    return dict(sha=sha(path),compressed=sha(h),raw=digest(text),log=digest(log),metrics=row)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--flags',type=int,nargs='+',default=[None])
    ap.add_argument('--cards',nargs='+',choices=DEV,default=FAST)
    ap.add_argument('--all',action='store_true')
    ap.add_argument('--prefix',type=int,nargs='+',default=[0])
    ap.add_argument('--width',type=int,choices=[32,64,128,256],default=64)
    ap.add_argument('--clock',choices=['block','requested','ideal'],default='ideal')
    ap.add_argument('--sensitivity',type=int,choices=range(-12,13),default=0)
    ap.add_argument('--build',default='v03-native')
    ap.add_argument('--reasons',action='store_true')
    args=ap.parse_args()
    if args.all:
        args.cards=list(FAST+CONTROL)
    if (not re.fullmatch('v03-[A-Za-z0-9-]+',args.build) or not all(0<=p<48000 for p in args.prefix)
            or any(len(set(a))!=len(a) for a in (args.cards,args.flags,args.prefix))):
        ap.error("Duplicate or invalid condition")
    path=OUT.parent/args.build
    exe=path/'replay-native.exe'
    root=folder(args.name)
    meta=dict(begin=stamp(),setup=vars(args),binary=sha(exe),sources=read(path/'sources.json'),
              scorer=sha(Path('bench/phase6_score.py')),script=sha(Path(__file__)),results={})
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
                meta['results'][f'{f}/{c}-{p}']=row
                write(root/'run.json',meta)
    if sha(exe)!=meta['binary']:
        raise ValueError('Build changed')
    meta['end']=stamp()
    write(root/'run.json',meta)


if __name__=='__main__':
    main()
