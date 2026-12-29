"""Build a private, silent, local comparison of all main edited conditions.

No DI or audio renderer is opened. These are measured event ranges. The
reference is the intended phrase with imposed mutes. Program state, real
audio, bend curves and original note IDs are omitted from the HTML.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess

from focus_audit import ARMS, FIRST, FINAL, align, load
from v06_compare import need
from v06_eval import read, sha, digest, MS

HERE = Path('bench')
MAP = Path('bench-out/v06-inspector')
TEMPLATE = HERE/'focus-map.html'
CHECK = HERE/'focus-map-check.mjs'
COUNT = dict(solo=480, upper=768, entry=192, overlap=208, longSolo=120, longPair=960)


def chunks(root, names):
    for name,expected in names.items():
        path = root/name
        need(sha(path)==expected, 'Changed trace packet')
        for t in json.loads(gzip.decompress(path.read_bytes())):
            yield t


def stamp(t):
    return None if t is None else round(t/MS,2)


def row(kind, rate, caption, arm_scores, outcomes, token):
    a,b = arm_scores
    def targets(score):
        return [[m['key'],stamp(m['on']),stamp(m['off'])] for m in score['matched']]
    def tracker(score, metrics):
        matched = [[stamp(m['d']),stamp(m['actualOff']),m['ch']] if m['hit'] else None
                   for m in score['matched']]
        extra = [[round(e['pitch'],2),stamp(e['on']),stamp(e['off'])] for e in score['extras']]
        need(len(extra)==score['fp'] and len(extra)+sum(bool(m) for m in matched)==score['starts'],
             'Inconsistent score')
        need(len(extra)==metrics['extras'], 'Unexpected count')
        return dict(h=matched,x=extra,s=metrics)
    ta = targets(a)
    need(ta==targets(b) and a['frames']==b['frames'], 'Unpaired labels')
    return [kind,rate,caption,stamp(a['frames']),ta,tracker(a,outcomes[0]),tracker(b,outcomes[1]),token[:12]]


def bass(kind, r, t, text):
    def scores(a):
        d = r[a]
        return dict(kept=int(d['kept']), extras=d['extras'], clean=int(d['clean']),
                    high80=int(d['high80']), upper=int(d['upper']))
    return row(kind,r['rate'],text,[t[a]['result'] for a in ARMS],[scores(a) for a in ARMS],r['pcm'])


def short(root):
    log = load(root,'Challenge')['groups']
    for group,name in [('solo','solo'),('pairs','upper')]:
        part = log[group]
        for r,t in zip(part['rows'],chunks(root/'Challenge',part['traces']),strict=True):
            index,h,family,ramp,high,level,order,_ = r['key']
            which = 'series' if family else 'single band'
            label = f'C2 strike {index+1} · H{h} {which} · {ramp} change'
            if high:
                pitch = 'C3' if h==2 else 'G3'
                label += f' · {pitch} {level} dB · {order.split("-")[0]} muted first'
            yield bass(name,r,t,label)


def ringing(root):
    for trial,name in [('CheckEntries','entry'),('AvailableStrings','overlap')]:
        log = load(root,trial)
        packets = {}
        num = 0
        # Records are in the same order as append-only trace packets.
        for r,t in zip(log['rows'],chunks(root/trial,log['traces']),strict=True):
            num += 1
            key = r['rate'],r['pcm'],r['flags']
            need(key not in packets, 'Repeated case')
            need(t['score']['fp'] == r.get('fp',r.get('extras')), 'Wrong extra count')
            packets[key] = t['score']
        need(num==COUNT[name]*2,'Missing traces')
        for pair in align(log['rows']):
            arms = [pair[a] for a in ARMS]
            a = arms[0]
            if name=='entry':
                label = (f"Chord {a['group']} · {a['root']} · {a['card']} pick {a['start']+1}"
                         f" · first pick {-a['gap']} ms before mute")
                scores = [dict(first=r['first'],first80=r['first80'],clean=int(r['clean']),
                               extras=r['fp']) for r in arms]
            else:
                i,j,gap,db,ring = a['key']
                label = (f'C2 strike {j+1} · P04 picks {i+1}–{i+2} · {gap} ms apart · {db} dB · '
                         + ('58 ms overlap' if ring else 'muted at next pick'))
                scores = [dict(prior=int(r['kept46' if ring else 'free46']), hit=int(r['hit']),
                               clean=int(r['clean46']), extras=r['extras']) for r in arms]
            events = [packets[r['rate'],r['pcm'],r['flags']] for r in arms]
            yield row(name,pair['rate'],label,events,scores,pair['pcm'])


def longer(root):
    log = load(root,'LongChangesFull')
    def compare(log, trial, files):
        for r,t in zip(log['rows'],chunks(root/trial,log[files]),strict=True):
            i,h,db,order = r['key']
            name = 'longSolo' if order=='solo' else 'longPair'
            if name=='longSolo':
                label = 'natural bass' if h==0 else f'H{h} · strong change'
            else:
                condition=r.get('condition','matching')
                change={'matching':f'H{h} strong', 'moderate': f'H{h} moderate',
                        'opposite': f'H{5-h} strong', 'plain':'natural bass'}[condition]
                pitch = 'C3' if h==2 else 'G3'
                label = f'{change} · {pitch} {db} dB · {order.split("-")[0]} muted first'
            yield bass(name,r,t,f'C2 strike {i+1} · {label}')
    yield from compare(log,'LongChangesFull','traces')
    if root == FINAL:
        import focus_context
        focus_context.verify()
        yield from compare(read(root/'Context/run.json'),'Context','files')


def data(root):
    records = [*short(root), *ringing(root), *longer(root)]
    counts = Counter(t[0] for t in records)
    need(counts==(COUNT if root==FINAL else dict(COUNT,longPair=240)), 'Wrong trial count')
    for family,n in counts.items():
        need(Counter(t[1] for t in records if t[0]==family)=={44100:n//2,48000:n//2},
             'Rate imbalance')
    return records


def page(records):
    encoded = json.dumps(records,separators=(',',':'),allow_nan=False,ensure_ascii=False)
    template=TEMPLATE.read_text(encoding='utf8')
    need('<' not in encoded and template.count('__ROWS__')==1, 'Unsafe data marker')
    return template.replace('__ROWS__',encoded).encode('utf8')


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('task',choices=('preview','build','verify'))
    args = cli.parse_args()
    root = FIRST if args.task=='preview' else FINAL
    records = data(root)
    if args.task=='preview':
        subprocess.run(['node',str(CHECK),'-'],input=page(records),check=True)
        print('Earliest selection only',len(records),'private records')
        return
    content = page(records)
    name=MAP/'index.html'
    if args.task=='build':
        MAP.mkdir()
        with name.open('xb') as stream:
            stream.write(content)
    need(content==name.read_bytes(),'Changed inspector')
    subprocess.run(['node',str(CHECK),str(name)],check=True)
    print('Verified',len(records),name,digest(content))


if __name__=='__main__':
    main()
