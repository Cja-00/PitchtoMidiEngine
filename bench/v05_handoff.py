"""Can a ringing chord and a bass note both give way to the next real DI excerpt?

Append existing development attacks in their original order, level relationship
and spacing, with controlled overlaps or gaps. Label imposed gates explicitly.
Count stale voices from every earlier attack, including erroneous assignments.
"""
import argparse
import re
import struct

import numpy as np
from phase6_score import at, until, validate
from phase6_surge import convert
from v05_eval import (ARTICULATE, BUILD, MS, RATE, annotate, decode, delivered,
                      digest, source)
from v05_layers import recorded
from v05_texture import run_trials

EXCERPTS = {'P01':(71,6),'P03':(0,8),'P04':(0,6)}
GAPS = (-48,0,56)
OVERLAP = -132
ROOTS = ('room','low','strong','light')


def passage(data,group,root,card,gap,keep=False):
    if (root not in ROOTS or gap not in (*GAPS,OVERLAP) or card not in EXCERPTS or
            (gap==OVERLAP and card=='P01') or (keep and gap<0)):
        raise ValueError('Unknown development combination')
    prefix, r = recorded(data,group,root,'ring')
    join = r['gate']
    prefix = prefix[:r['stop'] if keep else join].copy()
    # Replace just the final taper of the bass, keeping a single
    # common eight-millisecond fade on the outgoing voices.
    if root!='room' and not keep:
        bass = r['notes'][4]
        start,end = bass['excerpt']
        if end-start>join or end-start<8*MS:
            raise ValueError('Unexpected outgoing note')
        fade = np.linspace(1,0,8*MS)
        prefix[-8*MS:] += (data['N01'][1][end-8*MS:end] * np.float32(r['gain']) * (1-fade))
    if not keep:
        prefix[-8*MS:] *= np.linspace(1,0,8*MS)
    notes = []
    for n in r['notes']:
        if keep:
            notes.append(n)
            continue
        notes.append(dict(n, off=join, offLo=join-8*MS, offHi=join,
                          excerpt=[n['excerpt'][0],n['excerpt'][1]-(n['off']-join)],
                          curve=[[t,p] for t,p in n.get('curve',[]) if t<join]))

    src,x,_ = data[card]
    begin,count = EXCERPTS[card]
    marked = src['notes']
    first = marked[begin]['on']
    a,b = first-18*MS, marked[begin+count]['lo']-16*MS
    if (src['split']!='development' or src['card']!=card or a<0 or
            (begin and marked[begin-1]['off']>a) or a+6*MS>marked[begin]['lo'] or
            not marked[begin+count-1]['hi']<b-8*MS):
        raise ValueError('Cannot isolate the chosen attacks')
    enter = join+gap*MS
    shift = enter-first
    end = b+shift
    audio = np.zeros(end+300*MS,dtype='<f4')
    audio[:len(prefix)] = prefix
    run = x[a:b].copy()
    run[:6*MS] *= np.linspace(0,1,6*MS)
    run[-8*MS:] *= np.linspace(1,0,8*MS)
    audio[a+shift:end] += run*np.float32(r['gain'])
    if np.max(abs(audio))>=1:
        raise ValueError('Clipped input')
    for n in marked[begin:begin+count]:
        note = dict(n)
        for k in ('lo','on','hi','offLo','off','offHi'):
            note[k] += shift
        if note['offHi']>end-8*MS:
            note.update(offLo=end-8*MS,off=end,offHi=end,endType='gate',confidence='imposed')
        note.update(excerpt=[a,b],
                    curve=[[t+shift,p] for t,p in n.get('curve',[]) if t+shift<note['off']])
        notes.append(note)
    ref = dict(card='handoff',split='development-derivative',rate=RATE,frames=len(audio),
               notes=notes,group=group,root=root,incoming=card,gap=gap,enter=enter,
               join=join,count=count,target=r['target'],gain=r['gain'],keep=keep)
    validate(ref)
    return audio,ref


def evaluate(ref,events,frames,rate):
    def tick(t):
        return (t*RATE+rate-1)//rate
    decoded = decode((tick(a),tick(d),*v) for a,d,*v in delivered(events,frames))
    score = annotate(ref,decoded)
    vs = {v['seq']:v for v in decoded[0]}
    count = ref['count']
    older, incoming = score['matched'][:-count],score['matched'][-count:]
    join,enter = ref['join'],ref['enter']
    old_ids = {m['seq'] for m in older if m['hit']}
    ids = {m['seq'] for m in incoming if m['hit']}
    earlier = [v for v in vs.values() if v['seq'] in old_ids or
               (v['seq'] not in ids and v['on']<enter)]
    expected = {m['seq']:n['off'] for m,n in zip(older,ref['notes']) if m['hit']}
    late = [until(v)-expected.get(v['seq'],join) for v in earlier]
    last = max(late,default=0)
    # An onset outside the matching window can still be a previous
    # upper voice. Keep its penalty and its conservative latency from
    # the bass gate. Also report what survived the entire outgoing part.
    final_gate = max(n['off'] for n in ref['notes'][:-count])
    after = [until(v)-final_gate for v in earlier]

    def kept(m,n):
        if not m['hit']:
            return False
        v = vs[m['seq']]
        check = n['off']-15*MS
        return bool(v['on']<=check<until(v) and abs(at(v,check)-n['key'])<=.5)

    def hit(m,ms):
        return bool(m['hit'] and m['ms']<=ms and m['beforeOff'] and not m['wrong'])

    row = dict(prior=len(older),kept=sum(kept(m,n) for m,n in zip(older,ref['notes'])),
               by30=sum(hit(m,30) for m in incoming),by80=sum(hit(m,80) for m in incoming),
               first=int(hit(incoming[0],30)),n=count,fp=score['fp'],open=score['open'],
               stale80=sum(d>80*MS for d in late),
               stale160=sum(d>160*MS for d in late),
               after80=sum(d>80*MS for d in after),after160=sum(d>160*MS for d in after),
               lastAfter=max(after,default=0)/MS,
               bass160=sum(v['key']==36 and until(v)>join+160*MS for v in earlier),
               falseBass=sum(v['key']==36 and v['on']>=enter for v in vs.values()),
               last=last/MS)
    row['clean'] = bool(row['kept']==len(older) and not row['stale80'] and
                        row['by80']==count and not row['fp'] and not row['open'])
    return row,score


def trials(data,args):
    for group in args.groups:
        for root in args.roots:
            for card in args.cards:
                for gap in args.gaps:
                    audio,r = passage(data,group,root,card,gap,args.keep)
                    for rate in args.rates:
                        x = convert(audio,rate)
                        if not np.isfinite(x).all() or np.max(abs(x))>=1:
                            raise ValueError('Invalid resampling')
                        info = dict(group=group,root=root,card=card,gap=gap,
                                    rate=rate,frames=len(x),pcm=digest(x.tobytes()))
                        packet = struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                        yield info,r,packet


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default=BUILD.name)
    ap.add_argument('--rates',nargs='+',type=int,choices=(RATE,44100),default=[RATE,44100])
    ap.add_argument('--groups',nargs='+',type=int,choices=range(1,7),default=[1,3,5])
    ap.add_argument('--roots',nargs='+',choices=ROOTS,default=list(ROOTS))
    ap.add_argument('--cards',nargs='+',choices=tuple(EXCERPTS),default=list(EXCERPTS))
    ap.add_argument('--gaps',nargs='+',type=int,choices=(*GAPS,OVERLAP),default=list(GAPS))
    ap.add_argument('--keep',action='store_true',help='Let upper notes ring for another 175 ms')
    ap.add_argument('--flags',nargs='+',type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build) or
            any(f is not None and not 0<=f<=0x7fffffff for f in args.flags) or
            any(len(set(a))!=len(a) for a in (args.flags,args.rates,args.groups,args.roots,
                                               args.cards,args.gaps))):
        ap.error('Invalid settings')
    data = {name:source(name) for name in ('P02','N01',*args.cards)}
    run_trials(data,args,trials,evaluate,__file__)


if __name__ == '__main__':
    main()
