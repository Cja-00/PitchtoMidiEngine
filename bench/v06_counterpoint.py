"""Conditional upper-pitch probes during rapid changes above a ringing bass.

This diagnostic is given time and an idealized previous pitch. Measure
whether to try a causal method in the detector before spending callback
work. The labels, marks and isolated controls stay exclusively off line.
"""
from pathlib import Path
import numpy as np
from v05_balance import mixtures
from v06_eval import source, OUT, sha, stamp, write, digest, read
from v06_novelty import identify, variants, frame, FILTER, RATE4
from v06_compare import need

DELAY=(14,18,22,26,30,38)
GROUPS=("all","low","repeat","change","missing")


def measures():
    hi,lo=source('P04'),source('N01')
    for interval in (62,78,94):
        for gain,x,r in mixtures(hi,lo,interval,(0,-6,-12,-18)):
            n=r['notes'][1:]
            y=np.convolve(x,FILTER)[3::4]
            block=np.array([(m['on']+48*d)//192*48 for m in n for d in DELAY])
            need(block[-1]<len(y) and block[0]>1400, 'Window outside file')
            tag=f"{interval}-{gain}-48000-None"
            import gzip,json
            base=OUT.parent/'v05-candidate-evidence/PlayerBalance'
            stats=read(base/'run.json')
            row=next(a for a in stats['rows'] if a['tag']==tag)
            need(row['pcm']==digest(x.tobytes()), 'Control mix')
            packed=base/(tag+'.json.gz')
            need(row['trace']==sha(packed),'Control result')
            result=json.loads(gzip.decompress(packed.read_bytes()))
            notes=result['notes']
            need(all(t['id']==m['id'] for t,m in zip(notes,n,strict=True)), 'Control order')
            yield tag,y,block,[dict(id=m['id'],actual=m['key'],repeat=t['repeat'],
                missed=not t['hit'],by30=t['by30']) for m,t in zip(n,notes)]


def probe(y,block):
    def views(v,lag=336):
        return np.stack([[frame(v,block-i*lag-back) for i in range(3)]
                           for back in (0,48)])
    frames=views(y)
    for label,values in variants(frames):
        if label in ('mix','increase','conservative'):
            yield label,values
    # Suppress one isolated low string by one cycle, irrespective of its
    # harmonic balance. Apply the identical ranking to the filtered signal.
    for cents in (0,30):
        gap=RATE4/(440.*2**((36-69+cents/100.)/12.))
        i=int(gap)
        d=gap-i
        diff=y-(np.roll(y,i)*(1-d)+np.roll(y,i+1)*d)
        z=views(diff)
        for label,values in variants(z):
            if label in ('mix','conservative'):
                yield f'cycle{cents}-{label}',values
    for lag in (192,240):
        data=dict(variants(views(y,lag)))
        yield f'forecast{lag//12}',data['conservative']


def report(rows):
    for group in GROUPS:
        subset=[t for t in rows if group=='all' or (group=='low' and t['actual']<=48) or
                (group=='repeat' and t['repeat']) or (group=='change' and not t['repeat']) or
                (group=='missing' and t['missed'])]
        print(group,len(subset),sum(t['by30'] for t in subset),'by 30 in v0.5',flush=True)
        for key in rows[0]['estimates']:
            good=np.array([[abs(x[4]-t['actual'])<=.5 for x in t['estimates'][key]] for t in subset])
            print(key,good.sum(axis=0).tolist(),int((good[:,3]&good[:,4]).sum()))


def main():
    dst=OUT/'UnderBass'
    dst.mkdir()
    doc=dict(start=stamp(),delay=DELAY,script=sha(Path(__file__)),
             ranking=sha(Path('bench/v06_novelty.py')),rows=[])
    for tag,y,ends,rows in measures():
        for q in rows:
            q.update(tag=tag,estimates={})
        for name,(a,b) in probe(y,ends):
            records=identify(a,b)
            for i,q in enumerate(rows):
                q['estimates'][name]=records[i*len(DELAY):(i+1)*len(DELAY)]
        doc['rows'].extend(rows)
        print(tag,flush=True)
    doc['end']=stamp()
    write(dst/'run.json',doc)
    report(doc['rows'])


if __name__=='__main__':
    main()
