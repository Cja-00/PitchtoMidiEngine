"""Attribute long upper-note endings to actual logged engine decisions.

Use the exact 48 kHz natural-bass packets only. Require the complete
public event list to match before inspecting any private log. Separate
onset misses from early Offs. No plugin or driver access.
"""
import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import statistics

from focus_context import ARMS, encode, producer
from focus_witness import MIX, OUT, controls, verify as witnesses
from v06_compare import need
from v06_eval import MS, RATE, REASONS, read, replay, sha, stamp, write
from v06_sustain import compress

ROOT = OUT/'ContextReasons'
HERE = Path('bench/focus_losses.py')


def reasons(diag, expected, score):
    match = score['matched'][1]
    if not match['hit']:
        return dict(on='Miss',off='No match',early=False)
    voice = match['voice']
    seq = match['seq']
    on = expected[seq]
    need(on[1]==0 and on[5]==voice and on[2]==match['ch'], 'Unexpected attack ID')
    last, = [r for r in expected if r[1]==1 and r[5]==voice]
    need(last[2:4]==on[2:4] and last[0]>on[0], 'Unexpected release ID')
    def label(event):
        t, = [s for s in diag if int(s[0])==event[0] and int(s[2])==voice and int(s[3])==event[2]]
        return REASONS[int(t[1])]
    return dict(on=label(on),off=label(last),early=match['early'],late=match['late'],
                release=match['release'],age=(last[0]-on[0])/MS,voice=voice,
                onIndex=on[0],offIndex=last[0])


def run():
    previous = witnesses()
    meta = read(MIX/'run.json')
    need(producer()==meta['source'], 'Different replay')
    trusted = {tuple(t['key']):t for t in previous if t['rate']==RATE}
    summary = dict(start=stamp(),parent=sha(MIX/'run.json'),source=producer(),
                   script=sha(HERE),rows=[],files={})
    ROOT.mkdir()
    for i in range(15):
        f=f'{i}-48000.json.gz'
        need(sha(MIX/f)==meta['files'][f],'Unknown packets')
        prior = {tuple(r['key']):r for r in json.loads(gzip.decompress((MIX/f).read_bytes()))
                 if r['condition']=='plain'}
        logs=[]
        for key, x, ref, _, _ in controls(i):
            pair=prior[tuple(key)]
            need(encode(x)==trusted[tuple(key)]['mix'] and pair['reference']==ref,'Wrong input')
            line=dict(key=key,mix=encode(x))
            record=dict(key=key)
            for arm, exe in ARMS.items():
                packet,log=replay(exe,x,debug=True)
                need(packet['events']==pair[arm]['events'],'Non-identical debug trial')
                entries=[s for s in csv.reader(log.decode('ascii').splitlines()) if s]
                line[arm]=reasons(entries,packet['events'],pair[arm]['result'])
                record[arm]=entries
            logs.append(record)
            summary['rows'].append(line)
        compress(ROOT/f,logs)
        summary['files'][f]=sha(ROOT/f)
        write(ROOT/'run.json',summary)
        print(stamp(),i,len(summary['rows']),flush=True)
    need(len(summary['rows'])==120 and producer()==summary['source'] and
         sha(HERE)==summary['script'], 'Different protocol')
    summary['end']=stamp()
    write(ROOT/'run.json',summary)


def verify():
    x=read(ROOT/'run.json')
    need(x.get('end') and x['parent']==sha(MIX/'run.json') and x['script']==sha(HERE)
         and x['source']==read(MIX/'run.json')['source'] and len(x['files'])==15,
         'Wrong diagnostic')
    for f,value in x['files'].items():
        need(sha(ROOT/f)==value, 'Different log')
    expected={tuple(r['key']):r['mix'] for r in witnesses() if r['rate']==RATE}
    actual={tuple(r['key']):r['mix'] for r in x['rows']}
    need(len(actual)==len(x['rows'])==120 and actual==expected, 'Different trials')
    return x['rows']


def report():
    rows=verify()
    for h in (2,3):
        for db in (-6,-15):
            for name in ARMS:
                block=[r[name] for r in rows if r['key'][1:3]==[h,db]]
                print(h,db,name, len(block), 'Ons',dict(Counter(t['on'] for t in block)),
                      'early',dict(Counter(r['off'] for r in block if r['early'])),
                      'median length of matches',statistics.median(t['age'] for t in block if 'age' in t))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode', choices=('run','verify','report'))
    args=ap.parse_args()
    if args.mode=='run':
        run()
    if args.mode=='verify':
        print('Verified',len(verify()),'upper-note explanations')
    else:
        report()
