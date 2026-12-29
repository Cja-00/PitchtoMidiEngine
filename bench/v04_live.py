"""Check two silent, isolated Live Sets, using only the active internal clips.

The saved MIDI clip gives note IDs, velocities and per-note pitch points.
It does not record the actual VST3 channel or the audio driver's timing.
When possible also cross-check the original sender using the running clock.
"""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np

import phase6_live_midi as midi
import phase6_live_replay as rebuild
from phase6_live_sound import START, wav, region, probe
from phase6_surge import stable_peak
from v04_eval import (OUT, RATE, annotate, digest, display, folder, metrics,
                      read, sha, source, stamp, write)
from v04_clock import CLOCK, INSTALL, MODULE, checked_module, combined
from v04_sound import live, rests, dominant


def voices(notes,seconds,frames):
    """Greedily allocate nonoverlapping rows for the score's pitch grid.

    A row has no hardware or MIDI channel meaning. Preserve the Live ID,
    absolute time and the signed 14-bit points in a 48-semitone range.
    """
    prior=[0]*16
    result=[]
    start=seconds*RATE
    for n in notes:
        a=round(n['on']*RATE/1000)-start
        b=round(n['off']*RATE/1000)-start
        if a<0 or a>=frames:
            continue
        points=n['cc'].get('-2',[])
        if (not a<b<=frames or not points or points[0][0]!=0 or
            any(abs(v)>8192 for _,v in points)):
            raise ValueError('Expected complete Live On/Off and pitch lane')
        i=next(i for i,t in enumerate(prior) if t<=a)
        prior[i]=b
        pitches=[[round((n['on']+u)*RATE/1000)-start,n['key']+v*48/8192] for u,v in points]
        if any(x[0]>y[0] for x,y in zip(pitches,pitches[1:])):
            raise ValueError('Reordered pitch lane')
        result.append(dict(on=a,off=b,key=n['key'],id=n['note'],ch=i+1,seq=len(result),
            velocity=n['velocity'],initial=pitches[0][1],tuning=0.,offset=a,points=pitches))
    return result


def audio(session):
    path=(midi.PROJECT/session['take']).resolve()
    if not path.is_relative_to((midi.PROJECT/'Samples/Recorded').resolve()):
        raise ValueError("Wrong private recording")
    x,meta=wav(path)
    if meta['rail']:
        raise ValueError('Rail in render')
    return x,dict(meta,hash=sha(path))


def set_name(base, kind):
    if base not in ('v0.3', 'v0.4') or kind not in ('DI', 'Route'):
        raise ValueError('Only the two private comparison Sets')
    return f'{base} {kind} Paired' + (' Final' if base == 'v0.4' else '')


def route(base):
    session=midi.arrangement(set_name(base, 'Route'))
    if session['sources']:
        raise ValueError('Unexpected physical or file input on probe')
    checks=midi.probe(session)
    x,meta=audio(session)
    sound=probe(x,meta['rate'])
    print(base,'MIDI',checks,'peaks',sound['passed'],len(sound['points']),
          'worst cents',sound['worstCents'],'tail',sound.get('tail'))
    return dict(session=session,audio=meta,sound=sound,checks=checks)


def score_session(dest,base):
    session=midi.arrangement(set_name(base, 'DI'))
    if session['sources']!=START or session['duration']<277:
        raise ValueError("Incomplete arrangement")
    y,meta=audio(session)
    rate=meta['rate']
    notes=session['notes']
    label=base.replace('.','')
    packet=dest/label
    packet.mkdir()
    write(packet/'clip.json',session)
    summary={}
    scores=[]
    renders=read(OUT/'ShippingSound/report.json')['rows']
    for c,t in START.items():
        ref,_,frozen=source(c)
        vs=voices(notes,t,ref['frames'])
        s=annotate(ref,(vs,{},{}))
        s['reference']=frozen['reference']
        scores.append(s)
        display(f'{base}/{c}',metrics(s))
        v=y[rate*t:rate*t+round(rate*ref['frames']/RATE)+rate//2]
        if not len(v) or len(v)<round(rate*ref['frames']/RATE):
            raise ValueError('Missing audio')
        report=region(v,rate)
        if report['first'] is None:
            raise ValueError('Silent clip')
        gaps=rests(v,ref,s,rate)
        peaks=dominant(v,ref,s,rate)
        stable=[]
        # Same nominal instant across builds. This spectral test alone
        # cannot distinguish a fundamental from another note's overtone.
        arm = 'Articulate' if base == 'v0.4' else 'Rapid'
        fixture=next(row for row in renders if row['arm']==arm and row['rate']==rate and row['card']==c)
        for point in fixture['points']:
            if 'expected' not in point:
                continue
            probe=stable_peak(v,rate,point['sample'],point['expected'])
            passed=abs(probe['cents'])<=(15 if c=='P05' else 20) and probe['levelDb']>-65
            stable.append(dict(id=point['id'],time=point['sample'],passed=passed,**probe))
        write(packet/(c+'.json'),dict(score=s,audio=report,gaps=gaps,peaks=peaks,stable=stable))
        summary[c]=dict(score=metrics(s),rest10=gaps.get('uncut10'),peak30=peaks.get('passed'),
            tail=report.get('tail'),checks=len(stable),passed=sum(p['passed'] for p in stable),
            details=sha(packet/(c+'.json')))
        print('regions',c,'10 ms quiet',gaps.get('uncut10'),'early peak',peaks.get('passed'),
              'steady',summary[c]['passed'],len(stable),'tail',report.get('tail'))
    if sum(s['starts'] for s in scores)!=len(notes):
        raise ValueError('Notes outside regions')
    return dict(clip=sha(packet/'clip.json'),audio=meta,notes=len(notes),stats=summary,
                fast=combined([s for s in scores if s['card'] in ('P01','P03','P04')])),notes


def reconcile(dest,notes):
    # The old host works at 48 kHz. No parameter optimization. A repeated
    # analysis phase and phase zero distinguish timing from MIDI corruption.
    rebuild.MODULE=INSTALL/MODULE
    if sha(rebuild.MODULE)!=checked_module() or sha(rebuild.HOST)!=CLOCK:
        raise ValueError("Wrong build")
    timeline=np.zeros(rebuild.TIMELINE*RATE,dtype='<f4')
    for c,t in START.items():
        x=source(c)[1]
        timeline[t*RATE:t*RATE+len(x)]=x
    residues=Counter(round(n['on']*48)%96 for n in notes)
    if len(residues)!=1:
        print('Nonuniform recorded phase',residues)
        return dict(residues=residues)
    first=(-next(iter(residues)))%96
    output=dict(residues=residues,pcm=digest(timeline.tobytes()),trials={})
    for prefix in dict.fromkeys([0,first,first+96,first+192]):
        size=len(timeline)+prefix
        raw,log=rebuild.render(np.pad(timeline,(prefix,0)))
        (dest/f'phase-{prefix}.csv').write_bytes(raw)
        (dest/f'phase-{prefix}.txt').write_bytes(log)
        events,vs=rebuild.wire(raw,prefix,size)
        details=rebuild.match(notes,vs)
        write(dest/f'phase-{prefix}.json',dict(match=details,cards=rebuild.parts(events)))
        row={k:v for k,v in details.items() if k!='pairs'}
        row.update(packet=digest(raw),events=len(events),fingerprint=digest(str(events).encode()))
        print(prefix,row,flush=True)
        output['trials'][prefix]=row
    return output


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--earlier',action='store_true')
    ap.add_argument('--probe-only',action='store_true')
    ap.add_argument('--reconcile',action='store_true')
    args=ap.parse_args()
    dest=folder(args.name)
    manifest=dict(begin=stamp(),script=sha(Path(__file__)),results={})
    for base in (['v0.3','v0.4'] if args.earlier else ['v0.4']):
        if base=='v0.4':
            midi.PROJECT=live.PROJECT
        else:
            midi.PROJECT=live.PROJECT.parent/'PitchtoMidiEngine v0.3 Project'
        report=dict(probe=route(base))
        if not args.probe_only:
            report['recording'],notes=score_session(dest,base)
        manifest['results'][base]=report
        write(dest/'report.json',manifest)
        if (args.reconcile and not args.probe_only and base=='v0.4'
                and report['recording']['audio']['rate']==RATE):
            report['replay']=reconcile(dest,notes)
    manifest['end']=stamp()
    write(dest/'report.json',manifest)


if __name__=='__main__':
    main()
