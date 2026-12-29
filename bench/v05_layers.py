"""Different damping times for four independent, held development tones.

Use the individual recordings only to set times and check the output.
The engine receives one ordinary mono buffer per trial. Check real F2
and A2 as alternate low attacks so an unconditional C2 cannot win.
"""
import argparse
import re
import struct

import numpy as np
from phase6_score import at, until, validate, pitch_at
from phase6_surge import convert
from v05_eval import (ARTICULATE, BUILD, MS, RATE, annotate, decode, delivered,
                      digest, source)
from v05_texture import ringing, run_trials


LAYERS = (
    (158, (('N02',0,48),('N02',1,55),('P05',2,64),('P01',23,81))),
    (77, (('P01',94,81),('P05',2,64),('N02',3,55),('N02',2,48))),
    (22, (('P05',0,48),('P05',1,55),('P05',2,64),('P01',23,81))),
)
ROOTS = {'room':None, 'low':('N01',0,36), 'strong':('N01',4,36),
         'light':('N01',8,36), 'F2':('P01',0,41), 'A2':('P01',2,45)}
OTHER = {'F2b':('P01',70,41), 'B2':('P01',3,47), 'shortF':('P01',25,41),
         'shortG':('P01',69,43), 'shortA':('P01',27,45), 'shortB':('P01',67,47)}
ADDITIONAL = {f'n{i+1}':('N01',i,36) for i in range(10,15)}
PLAYED = {**ROOTS, **OTHER, **ADDITIONAL}
MUTES = ('ring','48','55','64','81','below','all')
KEYS = (48,55,64,81)
# Retain every possible subset, including a single contributor exactly
# one or two partials above the bass. Keep the original seven cases as
# a fixed comparison with the earlier development trials.
ADDITIONAL_MUTES = {
    'keep48': (48,), 'keep55': (55,), 'keep64': (64,),
    'keep48-55': (48,55), 'keep48-64': (48,64), 'keep48-81': (48,81),
    'keep55-64': (55,64), 'keep55-81': (55,81), 'keep64-81': (64,81),
}
ALL_MUTES = MUTES+tuple(ADDITIONAL_MUTES)


def muted(mute, key):
    if mute not in ALL_MUTES or key not in KEYS:
        raise ValueError('Unknown damping combination')
    if mute in ADDITIONAL_MUTES:
        return key not in ADDITIONAL_MUTES[mute]
    return mute in ('all',str(key)) or (mute=='below' and key<81)


def add_note(data, signal, part, time, stop):
    name, index, key = part
    ref,x,_ = data[name]
    n = ref['notes'][index]
    shift = time-n['on']
    a = min(time-18*MS,n['lo']+shift-6*MS)
    lo,hi = a-shift, stop-shift
    if (name!=ref['card'] or ref['split']!='development' or n['key']!=key or
        a<0 or lo<0 or n['lo']<lo+6*MS or n['hi']>=hi-8*MS or hi>n['offLo'] or
        (index and ref['notes'][index-1]['off']>lo)):
        raise ValueError('Contaminated or mislabelled sustained source')
    part = x[lo:hi].copy()
    part[:6*MS] *= np.linspace(0,1,6*MS)
    part[-8*MS:] *= np.linspace(1,0,8*MS)
    signal[a:stop] += part
    return dict(id=n['id'], key=key, initial=n['initial'], lo=n['lo']+shift,
                on=time, hi=n['hi']+shift, offLo=stop-8*MS, off=stop, offHi=stop,
                endType='gate', confidence='imposed', style='held', excerpt=[lo,hi],
                curve=[[t+shift,p] for t,p in n.get('curve',[]) if t<hi])


def layers(data, group, root, mute, gate_ms=156):
    if gate_ms not in (117,156,226,293):
        raise ValueError('Invalid development gate')
    if group not in (1,2,3) or root not in ROOTS or mute not in ALL_MUTES:
        raise ValueError('Unknown test')
    spacing, voices = LAYERS[group-1]
    start = 200*MS+13
    t = start+(spacing*3+228)*MS
    early, gate, stop = t+gate_ms*MS, t+372*MS, t+532*MS
    signal = np.zeros(stop+220*MS, dtype='<f4')
    marks = []
    for i,part in enumerate(voices):
        cut = muted(mute,part[2])
        marks.append(add_note(data,signal,part,start+i*spacing*MS,early if cut else stop))
    if ROOTS[root]:
        marks.append(add_note(data,signal,ROOTS[root],t,gate))
    signal *= np.float32(.55)
    ref = dict(card='N02', split='development-derivative', rate=RATE, frames=len(signal),
               notes=marks, group=group, root=root, mute=mute, target=t,
               early=early, gate=gate, stop=stop, gain=.55)
    validate(ref)
    return signal, ref


def recorded(data, group, root, mute):
    if group not in range(1,7) or root not in PLAYED or mute not in ('all','ring'):
        raise ValueError('Unknown recorded test')
    signal, r = ringing(data['P02'],group)
    t = r['target']
    r.update(root=root,mute=mute,gain=.62,early=t+145*MS)
    if mute=='all':
        end = r['early']
        signal[end-8*MS:end] *= np.linspace(1,0,8*MS)
        signal[end:] = 0
        for n in r['notes']:
            n.update(off=end, offLo=end-8*MS, offHi=end,
                     curve=[[a,p] for a,p in n['curve'] if a<end],
                     excerpt=[n['excerpt'][0], n['excerpt'][0]+end])
    if root.startswith('short'):
        r['gate'] = t+120*MS
    if PLAYED[root]:
        r['notes'].append(add_note(data,signal,PLAYED[root],t,r['gate']))
    signal *= np.float32(r['gain'])
    validate(r)
    return signal,r


def continuous(ref, matched, voices):
    # The sparse checkpoints test identity and independent releases. Also
    # measure excursions between checkpoints, including lost or absent IDs.
    by_key = []
    correct = points = 0
    for n,m in zip(ref['notes'][:4],matched[:4],strict=True):
        ticks = np.arange(ref['target']-20*MS,n['off']-15*MS+1,5*MS)
        stable = np.zeros(len(ticks),dtype=bool)
        if m['hit']:
            v = voices[m['seq']]
            active = (ticks>=v['on']) & (ticks<until(v))
            stable = active & (np.abs(pitch_at(v['points'],ticks)-n['key'])<=.5)
        breaks = np.flatnonzero(np.r_[True,stable,True])
        longest = int((np.diff(breaks)-1).max(initial=0))
        right = int(stable.sum())
        correct += right
        points += len(ticks)
        by_key.append(dict(key=n['key'],n=len(ticks),correct=right,longest=longest))
    return dict(correct=correct, points=points, uninterrupted=sum(x['longest']==0 for x in by_key),
                steady=by_key)


def evaluate(ref, events, frames, rate):
    def tick(t):
        return (t*RATE+rate-1)//rate
    decoded = decode((tick(a),tick(d),*v) for a,d,*v in delivered(events,frames))
    score = annotate(ref, decoded)
    voices = {v['seq']:v for v in decoded[0]}
    t = ref['target']
    prior = kept = ended = ringing = changed = 0
    hits = timely = low_stop = 0
    for j,(match,n) in enumerate(zip(score['matched'],ref['notes'],strict=True)):
        if not match['hit']:
            continue
        v = voices[match['seq']]
        def here(u):
            return v['on'] <= u < until(v) and abs(at(v,u)-n['key'])<=.5
        end = n['off']
        stopped = here(end-15*MS) and until(v)<=end+80*MS
        if j==4:
            hits = int(match['ms']<=80 and match['beforeOff'] and not match['wrong'])
            timely = int(hits and match['ms']<=40)
            low_stop = int(hits and stopped)
            continue
        before = here(t-20*MS)
        prior += before
        points = (t+55*MS, t+125*MS, t+262*MS, t+335*MS, t+460*MS, end-15*MS)
        held = bool(before and all(here(u) for u in points if u<=end-15*MS))
        kept += held
        ended += int(held and stopped)
        if before:
            if end==ref['early']:
                changed += int(not stopped)
            else:
                ringing += int(not held)
    wanted = int(len(ref['notes'])==5)
    false_c = int((not wanted or ref['notes'][-1]['key']!=36) and
                  any(v['key']==36 for v in decoded[0]))
    clean = ended==4 and low_stop==wanted and not score['fp'] and not score['open']
    tracking = continuous(ref,score['matched'],voices)
    return dict(**tracking, prior=prior, kept=kept, ended=ended, ringing=ringing, changed=changed,
                hits=hits, n=wanted, timely=timely, stop=low_stop, fp=score['fp'],
                falseC=false_c, clean=bool(clean), open=score['open']), score


def trials(data,args):
    def mix(data,group,root,mute):
        if args.played:
            return recorded(data,group,root,mute)
        return layers(data,group,root,mute,args.gate_ms)
    for group in args.groups:
        for root in args.roots:
            control, ref = mix(data,group,root,'ring')
            for mute in args.mutes:
                audio,r = mix(data,group,root,mute)
                at = ref['early']-8*MS
                if not np.array_equal(control[:at],audio[:at]):
                    raise ValueError('Different sound before the mute')
                for rate in args.rates:
                    x = convert(audio,rate)
                    if not np.isfinite(x).all() or np.max(abs(x))>=1:
                        raise ValueError('Bad resampled input')
                    info = dict(group=group, root=root, mute=mute, rate=rate, frames=len(x),
                                pcm=digest(x.tobytes()))
                    packet = struct.pack('<4i',rate,len(x),13,64)+x.astype('<f8').tobytes()
                    yield info,r,packet


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default=BUILD.name)
    ap.add_argument('--rates', nargs='+', type=int, choices=(RATE,44100), default=[RATE,44100])
    ap.add_argument('--played', action='store_true')
    ap.add_argument('--groups', nargs='+', type=int, choices=range(1,7))
    ap.add_argument('--roots', nargs='+', choices=tuple(PLAYED))
    ap.add_argument('--mutes', nargs='+', choices=ALL_MUTES)
    ap.add_argument('--gate-ms', type=int, choices=(117,156,226,293), default=156)
    ap.add_argument('--flags', nargs='+', type=lambda v:None if v=='default' else int(v),
                    default=[ARTICULATE,None])
    args = ap.parse_args()
    if args.played and args.gate_ms!=156:
        ap.error('The played chords use their own release times')
    groups = range(1,7 if args.played else 4)
    roots = PLAYED if args.played else ROOTS
    mutes = ('ring','all') if args.played else MUTES
    args.groups = args.groups or list(groups)
    args.roots = args.roots or list(roots)
    args.mutes = args.mutes or list(mutes)
    if not args.played:
        mutes = ALL_MUTES
    if not (set(args.groups)<=set(groups) and set(args.roots)<=set(roots) and set(args.mutes)<=set(mutes)):
        ap.error('Incompatible set of sources')
    if (not re.fullmatch('v05-[A-Za-z0-9-]+',args.build) or
            any(f is not None and not 0<=f<=0x7fffffff for f in args.flags) or
            any(len(set(a))!=len(a) for a in (args.flags,args.rates,args.groups,args.roots,args.mutes))):
        ap.error('Invalid settings')
    data = {name:source(name) for name in ('P01','P05','N01','N02')}
    if args.played:
        data['P02'] = source('P02')
    run_trials(data,args,trials,evaluate,__file__)


if __name__ == '__main__':
    main()
