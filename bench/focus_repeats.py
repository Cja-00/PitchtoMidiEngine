"""Check all three picked notes in each Balance group, including misses.

These are three separate recorded attacks. A merge can be scored only
when the new attack misses. Report the comparison on all repeats before
looking at the subset where both versions matched the preceding note.
"""
from collections import Counter
import gzip
from itertools import product
import json

from v06_compare import need
from v06_eval import CLARITY, read, sha
from v06_release import OUT, REPLAY

ROOT=OUT/'PlayerBalance'
STEPS=(62,78,94)
LEVELS=(0,-6,-12,-18)
RATES=(48000,44100)


def groups():
    run=read(ROOT/'run.json')
    need(run.get('end') and run['binary']==REPLAY and len(run['rows'])==48,'Incomplete Balance')
    lookup={(r['interval'],r['level'],r['rate'],r['flags']):r for r in run['rows']}
    for interval,level,rate in product(STEPS,LEVELS,RATES):
        arms=[]
        shared=None
        for flags in (CLARITY,None):
            r=lookup[interval,level,rate,flags]
            path=ROOT/f'{interval}-{level}-{rate}-{flags}.json.gz'
            need(sha(path)==r['trace'],'Different events')
            z=json.loads(gzip.decompress(path.read_bytes()))
            ref=z['reference']
            if shared is None:
                shared=ref,r['pcm']
            need(shared==(ref,r['pcm']) and ref['bass'] and len(ref['notes'])==91
                 and ref['notes'][0]['key']==36,'Different mixture')
            entries=[]
            for note,mark,events in zip(ref['notes'][1:],z['notes'],z['score']['matched'][1:],strict=True):
                need(note['id']==mark['id']==events['id'] and note['key']==events['key']
                     and mark['repeat']==(note['copy']>0) and mark['hit']==events['hit']
                     and mark['merged']==events['merged'] and not (mark['hit'] and mark['merged']),
                     'Unpaired note')
                entries.append(mark)
            for key in ('by30','clean','merged','kept'):
                need(r[key]==sum(t[key] for t in entries),'Mismatched '+key)
            arms.append(entries)
        for i in range(0,90,3):
            ref=shared[0]['notes'][1+i:4+i]
            need([n['copy'] for n in ref]==[0,1,2] and len({n['key'] for n in ref})==1
                 and len({n['id'] for n in ref})==3, 'Different group')
            yield dict(interval=interval,level=level,rate=rate,key=ref[0]['key'],
                       source=tuple(sorted(n['id'] for n in ref)),
                       notes=list(zip(arms[0][i:i+3],arms[1][i:i+3],strict=True)))


def count(pairs):
    x=Counter(pairs)
    win=x[False,True]
    loss=x[True,False]
    return x[True,True]+loss,x[True,True]+win,win,loss


def totals(block):
    return {key:count(tuple(all(n[a][key] for n in g['notes']) for a in (0,1))
                      for g in block)
            for key in ('hit','by30','clean')}


def report():
    all_groups=list(groups())
    need(len(all_groups)==720, 'Missing groups')
    print('All three, Clarity / Focus / gained / lost')
    print('all',len(all_groups),totals(all_groups))
    for key,cases in [('interval',STEPS),('level',LEVELS),('rate',RATES),('key',(44,46,47))]:
        for value in cases:
            part=[g for g in all_groups if g[key]==value]
            print(key,value,len(part),totals(part))
    notes=[z for g in all_groups for z in g['notes']]
    repeats=[(g['notes'][i-1],g['notes'][i]) for g in all_groups for i in (1,2)]
    for name,z in [('all',notes),('repeats',[m for _,m in repeats]),
                   ('both previous',[m for last,m in repeats if all(n['hit'] for n in last)])]:
        print(name,len(z),{k:count((a[k],b[k]) for a,b in z) for k in ('hit','by30','clean','merged')})
    added=[a for a,b in notes if b['merged'] and not a['merged']]
    print('New merges',len(added),'of which Clarity missed',sum(not x['hit'] for x in added),
          'and Clarity clean',sum(x['clean'] for x in added))
    used=Counter(g['source'] for g in all_groups)
    need(len(used)==30 and set(used.values())=={24},'Changed source pairing')
    left=[]
    for source in used:
        a,b,_,_=totals([g for g in all_groups if g['source']!=source])['clean']
        left.append(b-a)
    print('Omit one recorded trio, range of differences over 696',min(left),max(left))


if __name__=='__main__':
    report()
