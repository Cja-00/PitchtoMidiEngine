"""Private listening sheet from already captured player audio, never a synth run.

Use only cropped excerpts of the user's existing P01/P03/P04 DI and the
paired local short/long receiver files. One shared gain for all synth
crops. No network, player launch, new performance or added sound.
"""
import argparse
from pathlib import Path
import json
import random
import subprocess
import wave

import numpy as np

from phase6_listen import levels, save_wav
from v06_compare import need, PIN
from v06_eval import PREVIOUS, RATE, digest, read, sha, source, write
from focus_audit import FINAL

TARGET=FINAL.parent/'v06-audition'
SCRIPT=Path('bench/focus_listen.py')
TEMPLATE=Path('bench/focus-listen.html')
CHECK=Path('bench/focus-listen-check.mjs')
SHORT='e368cd59032b91af9c930afd3d29d68fe5efd52913a434e0047a34c83e13d10a'
LONG='ade93ce2b55191c200c46c14c78da45a2104daaa8f3233d2db1523fe0fdc6f08'
SEED=6251206
# The first four windows cover specific changes on the original DI. The
# two remaining windows separate release and receiver variation.
CASES=(
    ('P01',23.65,26.80,'Scale','Clarity','Focus'),
    ('P01',26.95,29.60,'Fret changes','Clarity','Focus'),
    ('P04',11.72,14.10,'Short stops','Clarity','Focus'),
    ('P04',33.15,38.69,'Riff ending','Clarity','Focus'),
    ('P04',18.21,22.94,'Fast group','Focus','Original'),
    ('P03',32.83,37.63,'String skips','Clarity','Focus'),
)


def check_wav(path, samples, gain):
    with wave.open(str(path),'rb') as f:
        need(f.getparams()[:4]==(1,2,RATE,len(samples)), 'Wrong format')
        y=np.frombuffer(f.readframes(len(samples)), '<i2')
    a=samples.astype(float)*gain
    edge=.5-.5*np.cos(np.linspace(0,np.pi,144))
    a[:144]*=edge
    a[-144:]*=edge[::-1]
    need(np.array_equal(y, np.rint(a*32767)) and abs(a).max()<.2401, 'Different source samples')


def recordings():
    newer=FINAL/'ShippingSound'
    before=PREVIOUS/'ShippingSound'
    frozen=read(FINAL/'selection.json')['artifacts']
    need(sha(PREVIOUS/'candidate.json')==PIN,'Different Clarity release')
    prior=read(PREVIOUS/'candidate.json')
    old=read(before/'report.json')
    current=read(newer/'report.json')
    archive=read(newer/'storage.json')
    need(sha(before/'report.json')==prior[(before/'report.json').as_posix()] and
         current.get('end') and not current['config']['install'] and
         current['files']['PitchtoMidiEngine v0.6.vst3']==frozen['module'] and
         current['files']['Surge XT.vst3']==old['files']['Surge XT.vst3'],
         'Unexpected receiver')
    clips, hashes={},{}
    for card in ('P01','P03','P04'):
        _,di,_=source(card)
        raw=digest(di.astype('<f4').tobytes())
        clips[card]=dict(DI=di)
        def logged(report,arm):
            a,=[r for r in report['rows'] if (r['card'],r['rate'],r['width'],r['trial'],r['arm'])
                == (card,RATE,64,1,arm)]
            need(a['input']==raw and a['state']==(LONG if arm=='Original' else SHORT),'Wrong capture')
            return a
        a,b=logged(current,'Clarity'),logged(current,'Focus')
        need(a['wire']==logged(old,'Clarity')['wire'],'Different v0.5 stream')
        need((a['wire']==b['wire'])==(card=='P03'),'Expected matched-wire control')
        for arm in (('Clarity','Focus','Original') if card=='P04' else ('Clarity','Focus')):
            rec=logged(current,arm)
            tag=rec['key']
            item=archive['files'][tag]
            path=newer/(tag+'.f32')
            need(item['raw'] and sha(path)==item['sampleHash']==rec['output'] and
                 sha(newer/(tag+'.csv'))==item['midiHash']==rec['wire'],'Missing render')
            if arm=='Original':
                need(rec['wire']==b['wire'],'Changed MIDI on release comparison')
            clips[card][arm]=np.fromfile(path,'<f4')
            hashes[tag]={k:rec[k] for k in ('wire','input','output','state')}
    return clips,hashes


def ordered():
    rng=random.Random(SEED)
    flip=[True,False,True,False]
    rng.shuffle(flip)
    flip.extend([False,True] if rng.getrandbits(1) else [True,False])
    keys=list(zip(CASES,flip,strict=True))
    rng.shuffle(keys)
    return [(*r[:4],*((r[5],r[4]) if reverse else r[4:])) for r,reverse in keys]


def put(write_new):
    clips,hashes=recordings()
    samples=[]
    pairs=ordered()
    for card,start,end,_,a,b in pairs:
        left,right=round(start*RATE),round(end*RATE)
        part={k:clips[card][k][left:right] for k in ('DI',a,b)}
        need(all(len(q)==right-left and np.isfinite(q).all() for q in part.values()), 'Bad edit')
        samples.append(part)
    gain=levels([dict(di=c['DI'],synth=np.concatenate([c[a],c[b]]))
                 for c,(*_,a,b) in zip(samples,pairs,strict=True)])
    owner=TARGET/'audit'
    if write_new:
        TARGET.mkdir()
        owner.mkdir()
    run=dict(files=hashes, gain=gain, seed=SEED, clips=[], source={p.as_posix():sha(p) for p in
             (TEMPLATE, CHECK, SCRIPT, Path('bench/phase6_listen.py'), FINAL/'ShippingSound/report.json')})
    trials=[]
    for i,(part,(card,start,end,title,a,b)) in enumerate(zip(samples,pairs,strict=True),1):
        key={}
        for letter,arm in [('R','DI'),('A',a),('B',b)]:
            level=gain['di' if letter=='R' else 'synth']['gain']
            path=TARGET/f'{i}-{letter}.wav'
            if write_new:
                save_wav(path,part[arm],level)
            check_wav(path,part[arm],level)
            key[letter]=sha(path)
        trial=dict(title=title,card=card,start=start,end=end,A=a,B=b,identical=key['A']==key['B'])
        trials.append(trial)
        run['clips'].append(dict(**trial,hashes=key))
    encoded=json.dumps(trials,separators=(',',':'))
    html=TEMPLATE.read_text(encoding='utf8')
    need('<' not in encoded and html.count('__TRIALS__')==1, 'Page data')
    body=html.replace('__TRIALS__',encoded).encode('utf8')
    fp=TARGET/'index.html'
    run['index']=digest(body)
    if write_new:
        with fp.open('xb') as f:
            f.write(body)
        write(owner/'audit.json',run)
    need(body==fp.read_bytes() and run==read(owner/'audit.json'),'Listening records changed')
    subprocess.run(['node',str(CHECK),str(fp)],check=True)
    print('Verified all 18 crops, levels and trial mapping',run['index'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('task',choices=('build','verify'))
    put(cli.parse_args().task=='build')
