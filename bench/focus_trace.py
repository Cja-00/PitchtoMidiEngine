"""Trace changes on the actual development takes and every tested placement.

Read saved event packets only. Verify v0.5 separately from the in-device
selector, compare exact Ons at the source sample, and measure earlier
releases separately from newly shortened notes and newly available rests.
"""
import argparse
import gzip
import json
import statistics

from focus_audit import FIRST, FINAL, load
from v06_eval import CLARITY, FAST, MS, PREVIOUS, read, digest, sha
from v06_compare import need, PIN

NAMES = ('PlayerTakes','PlayerOffsets','PlayerLiveAlign')


def unpack(folder, results, key):
    entry=results[key]
    packets=folder/(key+'.events.gz')
    score=folder/(key+'.json')
    need(sha(score)==entry['sha'] and sha(packets)==entry['compressed'],'Changed traces')
    raw=gzip.decompress(packets.read_bytes())
    meta=read(score)
    need(meta['eventHash']==digest(raw)==entry['raw'],'Different event stream')
    return meta,json.loads(raw)


def matched(before,after):
    need(all(before[k]==after[k] for k in ('card','source','reference','frames','prefix')),
         'Unmatched conditions')
    need([(m['id'],m['on'],m['off']) for m in before['matched']] ==
         [(m['id'],m['on'],m['off']) for m in after['matched']], 'Different labels')
    counts=dict(n=len(before['matched']),changedEnds=0,earlier=0,later=0,startedEarly=0,
                fixedEarly=0,newLate=0,fixedLate=0)
    delta=[]
    for old,new in zip(before['matched'],after['matched'],strict=True):
        if not old['hit'] or not new['hit']:
            continue
        x,y=old['actualOff'],new['actualOff']
        if x is not None and y is not None and x!=y:
            counts['changedEnds']+=1
            counts['earlier' if y<x else 'later']+=1
            delta.append(dict(id=old['id'],midi=old['key'],ms=(y-x)/MS,
                              old=old['release'],new=new['release']))
        for field,gained,lost in [('early','fixedEarly','startedEarly'),('late','fixedLate','newLate')]:
            if old[field]!=new[field]:
                counts[gained if old[field] else lost]+=1
    for name,k in [('extra','fp'),('missed','fn'),('early','early'),('late','late'),('hung','hanging')]:
        counts[name]=[before[k],after[k]]
    for f in ('by','clean'):
        for i,t in ((3,20),(4,30),(6,80)):
            counts[f+str(t)]=[m[f][i] for m in (before,after)]
    gaps=before['gaps'],after['gaps']
    need([g['id'] for g in gaps[0]]==[g['id'] for g in gaps[1]],'Different gaps')
    def rests(gaps):
        return [sum(g['uncut'] and g['quiet']>=n for g in gaps) for n in (3,10)]
    q,r=map(rests,gaps)
    counts.update(gaps=len(gaps[0]),quiet3=[q[0],r[0]],quiet10=[q[1],r[1]])
    return counts,delta


def inspect(root):
    need(sha(PREVIOUS/'candidate.json')==PIN,'Wrong earlier release')
    pin=read(PREVIOUS/'candidate.json')
    all_rows={}
    for test in NAMES:
        prev=PREVIOUS/test
        path=prev/'run.json'
        need(sha(path)==pin[path.as_posix()], 'Wrong comparison')
        a,b=read(path),load(root,test)
        for field in ('cards','prefix','width','clock','sensitivity'):
            need(a['setup'][field]==b['setup'][field],'Different input setup')
        clean={k for k in a['results'] if k.startswith('None/')}
        need(clean=={k for k in b['results'] if k.startswith('None/')},'Missing trial')
        items={}
        for key in sorted(clean):
            old, first=unpack(prev,a['results'],key)
            modern, second=unpack(root/test,b['results'],key)
            if test!='PlayerOffsets':
                mode=str(CLARITY)+'/'+key[5:]
                current, reference=unpack(root/test,b['results'],mode)
                need(first==reference and current['eventHash']==old['eventHash'] and
                     current['source']==old['source'], 'Different Clarity mode')
            counts,ends=matched(old,modern)
            a_on,b_on=([e for e in x if e[1]==0] for x in (first,second))
            diffs = []
            if len(a_on)==len(b_on):
                for start,new in zip(a_on,b_on,strict=True):
                    if start!=new:
                        diffs.append(dict(before=start,after=new,shift=(new[0]-start[0])/MS))
            items[key[5:]]=dict(stats=counts,ends=ends,prefix=old['prefix'],
                         same=first==second,onSame=a_on==b_on,ons=[len(a_on),len(b_on)],diffs=diffs)
        all_rows[test]=items
    return all_rows


def report(rows):
    for family,group in rows.items():
        print(family,'files',len(group),'same',sum(g['same'] for g in group.values()),
              'same Ons',sum(g['onSame'] for g in group.values()))
        for key,row in group.items():
            if not row['onSame']:
                print(key,'On counts',row['ons'],'changed rows',len(row['diffs']),
                      'timing deltas',[d['shift'] for d in row['diffs'] if d['shift']])
        if family=='PlayerTakes':
            for card,r in group.items():
                if r['same']:
                    continue
                print(card,'different', {k:v for k,v in r['stats'].items() if (
                    v[0]!=v[1] if isinstance(v,list) else v>0)},'same Ons', r['onSame'])
            d=[v['ms'] for r in group.values() for v in r['ends']]
            if d:
                print('changed matched ends',len(d),'min,median,max',min(d),statistics.median(d),max(d))
        else:
            arm=[]
            for p in sorted({q['prefix'] for q in group.values()}):
                block=[z['stats'] for name,z in group.items()
                       if name.split('-')[0] in FAST and z['prefix']==p]
                arm.append({k:tuple(sum(t[k][j] for t in block) for j in range(2))
                            for k in ('clean30','by80','extra','early','late','quiet10')})
            for k in arm[0]:
                x,y=zip(*(t[k] for t in arm),strict=True)
                print(k, (min(x),max(x)),(min(y),max(y)),
                      'paired differences',[b-a for a,b in zip(x,y,strict=True)])


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--release',action='store_true')
    ap.add_argument('--json',action='store_true')
    args=ap.parse_args()
    result=inspect(FINAL if args.release else FIRST)
    if args.json:
        print(json.dumps(result))
    else:
        report(result)
