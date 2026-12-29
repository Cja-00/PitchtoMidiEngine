"""Check a live bass estimate against the ideal cancellation probe.

The per-frame log is only enabled in replay. Offline diagnostics check
onset-time sensitivity. No reference data enter the native tracker.
"""
import argparse
import gzip
import json
import os
import struct
import subprocess
from pathlib import Path

import numpy as np
from v04_varied import results
from v05_balance import mixtures
from v06_compare import need
from v06_eval import OUT, folder, RATE, digest, sha, source, stamp, write
from v06_sustain import compress

COLUMNS=['time','action','id','other','key','lines','low','pitch','level','bass',
         'one','onefit','age','fit','contrast1','slope','oneslope','contrast','depth','crest']


def main(args):
    exe=OUT.parent/args.build/'replay-native.exe'
    root=folder(args.name)
    env={k:v for k,v in os.environ.items() if not k.startswith(('PITCH_', 'RAPID_'))}
    env.update(PITCH_INNOVATION='1',PITCH_DECISIONS='1')
    meta=dict(start=stamp(),binary=sha(exe),script=sha(Path(__file__)),cases={},columns=COLUMNS)
    high,bass=source('P04'),source('N01')
    for interval in (62,78,94):
        for level,x,r in mixtures(high,bass,interval,(0,-6,-12,-18)):
            tag=f"{interval}_{level}"
            data=struct.pack('<4i',RATE,len(x),13,64)+x.astype('<f8').tobytes()
            run=subprocess.run([str(exe)],input=data,env=env,capture_output=True,check=True,timeout=90)
            raw,trace=json.loads(run.stdout),run.stderr
            detail=[]
            for line in trace.splitlines():
                values=[float(s) for s in line.split(b',')]
                need(len(values)==len(COLUMNS),'Diagnostic shape')
                if int(values[1])==32:
                    detail.append(values)
            need(len(detail)>0,'No live measurements')
            row,score=results(r,raw['events'],48000,len(x))
            path=root/(tag+'.json.gz')
            compress(path,dict(measured=detail,reference=r,evaluation=score,trace=trace.decode()))
            meta['cases'][tag]=dict(input=digest(x.tobytes()),trace=sha(path),scores=row)
            print(tag, len(detail),row['by30'],row['clean'],row['fp'],flush=True)
            need(meta['binary']==sha(exe),'Detector changed')
    meta['end']=stamp()
    write(root/'run.json',meta)


def collect(name):
    path=OUT/name
    meta=json.loads((path/'run.json').read_bytes())
    for k,case in meta['cases'].items():
        src=path/(k+'.json.gz')
        need(case['trace']==sha(src),'Trace changed')
        doc=json.loads(gzip.decompress(src.read_bytes()))
        n=doc['reference']['notes'][1:]
        audits=doc['evaluation']['notes']
        frames=np.array(doc['measured'])
        need(len(n)==len(audits)==90 and len(frames)>0,'Missing observations')
        yield k,n,audits,frames


def profile(name):
    rows=[]
    for k,n,s,f in collect(name):
        onset=np.array([z['on'] for z in n])
        ids=np.searchsorted(onset,f[:,0]+7*48,side='right')-1
        delay=(f[:,0]-onset[ids])/48.
        pitch=np.array([v['key'] for v in n])[ids]
        rows.append(np.column_stack((f,ids,delay,pitch,
            np.array([a['hit'] for a in s])[ids],np.array([a['by30'] for a in s])[ids])))
    return rows


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default='v06-lab')
    main(ap.parse_args())
