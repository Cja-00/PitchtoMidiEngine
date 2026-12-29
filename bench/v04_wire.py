"""Exact installed VST3 wire and dry parity on picking, chords and sustain.

Score at input-block end for the block-size comparison. A separate paced
experiment charges another block and any measured lateness. No ASIO here.
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess

import numpy as np

from phase6_surge import convert
from v04_eval import (FAST, OUT, RATE, annotate, decode, digest, folder, metrics, replay, sha,
                      source, stamp, write)
from v04_clock import INSTALL, MODULE, checked_module

WIDTHS=(32,64,128,256,0,-1)
CARDS=FAST+('P02','P05')
HOST=OUT.parent/'v04-articulate/host-test.exe'
EXE=HOST.parent/'replay-native.exe'


def ends(n,width):
    if width not in WIDTHS or n<1:
        raise ValueError("Unsupported schedule")
    if width>0:
        return np.minimum(np.arange(width,n+width,width),n)
    pattern=[32,128,64,256,48,96,192]
    seed=0x504d4506
    u=0
    out=[]
    while u<n:
        if width<0:
            for j in range(6,0,-1):
                seed=(1664525*seed+1013904223)&0xffffffff
                k=seed%(j+1)
                pattern[k],pattern[j]=pattern[j],pattern[k]
        for step in pattern:
            u=min(n,u+step)
            out.append(u)
            if u==n:
                break
    return np.array(out)


def invoke(x,rate,mode,width):
    payload=struct.pack('<4i',rate,len(x),mode,width)+x.astype('<f4',copy=False).tobytes()
    proc=subprocess.run([HOST,INSTALL/MODULE,'--timing'],input=payload,capture_output=True,timeout=180)
    if proc.returncode:
        raise RuntimeError(str(proc.returncode)+' '+proc.stderr.decode(errors='replace')[-1000:])
    obj=json.loads(proc.stdout)
    if obj['samples']!=len(x) or obj['blocks']!=len(ends(len(x),width)):
        raise ValueError('Incomplete process')
    result=[]
    for t,k,ch,a,b,c in obj.pop('events'):
        if k==2:
            if a!=129 or not (0<=b<128 and 0<=c<128):
                raise ValueError("Malformed bend")
            a,b,c=b+128*c,0,-1
        result.append([t,k,ch+1,a,b,c])
    return obj,result


def at_end(wire,boundaries,rate):
    def tick(u):
        return (u*RATE+rate-1)//rate
    ix=0
    for u,*event in wire:
        while u>=boundaries[ix]:
            ix+=1
        yield tick(u),tick(int(boundaries[ix])),*event,0.


def check_case(path,card,rate):
    ref,src,frozen=source(card)
    x=convert(src,rate)
    direct,_=replay(EXE,x,rate=rate)
    target=[[u+1,k,ch,a,b,c if k!=2 else -1] for u,k,ch,a,b,c in direct['events'] if u+1<len(x)]
    packed=gzip.compress(json.dumps(target,separators=(',',':')).encode(),mtime=0)
    (path/f'{card}-{rate}.json.gz').write_bytes(packed)
    cases=[]
    for width in WIDTHS:
        # All widths use the same input. Also check a fully dry render and
        # in-place repeated mute transitions with the capture ring active.
        modes=(0,2,28) if width in (64,-1) else (0,)
        for mode in modes:
            host,wire=invoke(x,rate,mode,width)
            if wire!=target:
                raise ValueError(f'Wire mismatch {card} {rate} {mode} {width}')
            row=dict(width=width,mode=mode,host=host)
            if mode==0:
                decoded=decode(at_end(wire,ends(len(x),width),rate))
                s=annotate(ref,decoded)
                row['score']=metrics(s)
                if s['open'] or s['swaps']:
                    raise ValueError("Unexpected swaps or open voices")
            cases.append(row)
        print(card,rate,width,cases[-len(modes)]['score']['by'][3:],flush=True)
    # Probe either side of a new On in the middle of the file.
    ons=[t for t,k,*_ in target if k==0]
    t=ons[len(ons)//2]
    prefixes=[]
    for cut in (t,t+1):
        for pad in (0,rate//4):
            y=np.pad(x[:cut],(0,pad))
            _,wire=invoke(y,rate,28,0)
            if [e for e in wire if e[0]<cut]!=[e for e in target if e[0]<cut]:
                raise ValueError("Source prefix depends on the future")
            prefixes.append(dict(cut=cut,pad=pad))
    return dict(card=card,rate=rate,input=digest(x.tobytes()),reference=frozen['reference'],
                target=digest(packed),events=len(target),cases=cases,prefixes=prefixes)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    args=ap.parse_args()
    dest=folder(args.name)
    def hashes():
        return dict(plugin=sha(INSTALL/MODULE),host=sha(HOST),direct=sha(EXE),script=sha(Path(__file__)))
    files=hashes()
    if files['plugin']!=checked_module():
        raise ValueError('Changed installed plugin')
    run=dict(begin=stamp(),files=files,rows=[])
    write(dest/'run.json',run)
    for rate in (48000,44100):
        for card in CARDS:
            run['rows'].append(check_case(dest,card,rate))
            if hashes()!=files:
                raise ValueError('Changed files')
            write(dest/'run.json',run)
    run['end']=stamp()
    write(dest/'run.json',run)


if __name__=='__main__':
    main()
