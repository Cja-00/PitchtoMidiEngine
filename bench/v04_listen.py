"""Local blind listening page made only from existing development audio.

Crops the original DI and three verified, whole-take receiver captures.
No playback, new synthesis, held-back performances, upload or vendor state.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import numpy as np

from phase6_listen import levels, order, save_wav
from v04_eval import OUT, RATE, digest, read, sha, source, write

SEED=426124
CONDITIONS=('Rapid','Articulate','Original')
TRIALS=(
    ('P04',5.90,14.35,'Stopped riff','Are the short notes distinct? Listen for tiny gaps, doubles and notes that keep ringing.'),
    ('P01',37.65,45.15,'Fast scale','Follow the first pick and the last few high notes. Does every step have a clear start?'),
    ('P03',9.34,20.34,'String skips','Can you hear the repeating upper note each time without losing the lower part?'),
    ('P03',28.25,40.00,'Later skips','Listen for a repeated pitch that merges into one long note or starts twice.'),
    ('P02',21.25,29.35,'Rolled chord','Listen for the bass, the order of the four entries and what remains after the stop.'),
    ('P05',3.60,22.30,'Sustain and mute','Check for a second attack during the hold and a clean end when the string is damped.'),
)


def replace(src,old,new):
    if src.count(old)!=1:
        raise ValueError('Listening template changed')
    return src.replace(old,new)


def page(template,data):
    html=template.read_text(encoding='utf8')
    for a,b in (
        ('PitchtoMidiEngine P6','PitchtoMidiEngine v0.4'),
        ('Which take feels playable?','Which version follows the pick?'),
        ('Compare each guitar passage with four versions through the same Surge XT sound.',
         'Play the guitar reference, then A–D. Two trackers use the same short release. A third version lets the sound ring longer. One of the four is an exact repeat.'),
        ('Reveal all trackers and repeats','Reveal the settings and exact repeats'),
        ('These excerpts use existing recordings and first-pass delivery times. Each combination of tracker and sound uses one gain across all excerpts.',
         'The three versions come from whole-take captures at 48 kHz. Each has one level adjustment across the six excerpts.'),
        ('const names={p6:"P6 Ensemble",mg3:"MIDI Guitar 3",v01:"v0.1 Joint"};',
         'const names={Rapid:"Rapid · short",Articulate:"Articulate · short",Original:"Articulate · long"};'),
        ('const sounds={short:"Short release",pad:"Sustained pad"};','const sounds={saw:"Surge XT"};'),
        ('byId("plan").textContent=dual?"The first six trials cover all passages. The next six repeat them with a different envelope and a new order.":"";',
         'byId("plan").textContent="Start with the riff and scale for a quick check. Each passage has its own order. Open the key below to reveal the settings.";'),
        ('["Late","Stray","Miss","Cut","Pick"]','["Late","Stray","Miss","Cut","Blur","Pick"]'),
        ('55px 1fr minmax(200px,320px)','45px 1fr minmax(320px,390px)'),
        ('max-width:760px','max-width:860px'),
        ('<!--LISTEN_JSON-->',json.dumps(data,allow_nan=False).replace('<',r'\u003c'))
    ):
        html=replace(html,a,b)
    return html


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--source',default='ShippingSound')
    args=ap.parse_args()
    if not re.fullmatch('v04-[A-Za-z0-9-]+',args.name) or not args.source.isalnum():
        ap.error('Use a new v04- directory and an audited local run')
    root=OUT.parent/args.name
    sound=OUT/args.source
    report=read(sound/'report.json')
    if not report.get('end') or not report['config']['install']:
        raise ValueError('Need completed installed captures')
    raw={}
    for card in dict.fromkeys(x[0] for x in TRIALS):
        _,di,_=source(card)
        takes=raw[card]=dict(di=di)
        rows=[row for row in report['rows'] if row['card']==card and row['rate']==RATE
              and row['width']==64 and row['trial']==1]
        track={row['arm']:row for row in rows}
        if len(rows)!=3 or track['Articulate']['wire']!=track['Original']['wire']:
            raise ValueError('Need the same tracker events across envelope settings')
        for arm in CONDITIONS:
            rec=track[arm]
            path=sound/f'{RATE}-64-{card}-{arm}-1.f32'
            if sha(path)!=rec['output'] or digest(di.astype('<f4').tobytes())!=rec['input']:
                raise ValueError('Changed audio')
            takes[arm]=np.fromfile(path,'<f4')
    clips=[{k:v[round(a*RATE):round(b*RATE)] for k,v in raw[c].items()} for c,a,b,*_ in TRIALS]
    gain=levels(clips)
    template=Path(__file__).with_name('phase6-listen.html')
    root.mkdir()
    audit=root/'audit'
    audit.mkdir()
    log=dict(script=sha(Path(__file__)),template=sha(template),report=sha(sound/'report.json'),
             levels=gain,seed=SEED,trials=[])
    # Retain the existing balanced anonymous layout, map positions to this trial.
    labels=dict(zip(('v01','mg3','p6'),CONDITIONS,strict=True))
    for i,(row,crop,sequence) in enumerate(zip(TRIALS,clips,order(SEED),strict=True),1):
        c,a,b,title,hint=row
        key={letter:labels[tag] for letter,tag in zip('ABCD',sequence,strict=True)}
        hashes={letter:save_wav(root/f'{i}-{letter}.wav',crop[v],gain[v]['gain'])
                for letter,v in {'R':'di',**key}.items()}
        if len(set(hashes.values()))!=4:
            raise ValueError('Expect one exact repeat')
        log['trials'].append(dict(card=c,start=a,end=b,title=title,hint=hint,patch='saw',key=key,hashes=hashes))
    show=[{k:v for k,v in r.items() if k!='hashes'} for r in log['trials']]
    (root/'index.html').write_text(page(template,show),encoding='utf8',newline='\n')
    log['index']=sha(root/'index.html')
    write(audit/'audit.json',log)
    check=Path(__file__).with_name('phase6-check-listen.mjs').read_text(encoding='utf8')
    check=replace(check,'/^p6-','/^v04-')
    harness=audit/'check.mjs'
    harness.write_text(check,encoding='utf8')
    subprocess.run(['node',str(harness),args.name],check=True)
    print('Private listening page',root/'index.html')


if __name__=='__main__':
    main()
