"""Trap undefined operations in a separate, offline instrumented replay.

Check the 58-file corrected source manifest. Compare every returned event
to the shipping optimization level. No injected musical material, audio
playback, driver, reserve recordings or VST3 loading.
"""
from pathlib import Path
import json
import os
import struct
import subprocess

import numpy as np

from v04_initial import replay_batch
from v05_balance import mixtures
from v06_compare import need
from v06_release import BUILD, REPLAY, OUT, matched_builds
from v06_eval import CLARITY, digest, sha, source, stamp, write
from v06_sustain import convert, mixture
from v06_entries import entries, sources
from v06_strings import tests

ROOT = OUT/'guard'
TOOLS = Path.home()/'AppData/Local/PitchtoMidiEngine/tools'
CXX = TOOLS/'compiler/bin/clang++.exe'
FLAGS = ['-std=gnu++20','-O2','-DNDEBUG','-DNOMINMAX','-DUNICODE','-D_UNICODE',
         '-DWIN32_LEAN_AND_MEAN','-DPME_PHASE6=1','-Wall','-Wextra','-ffp-contract=off',
         '-static','-Wl,--no-insert-timestamp','-fsanitize=undefined,bounds',
         '-fsanitize-trap=all','-fno-sanitize-recover=all']


def build():
    env = dict(os.environ, PATH=str(CXX.parent)+os.pathsep+os.environ['PATH'])
    program = ROOT/'checked.exe'
    common = [str(CXX), *FLAGS,'-isystem', str(TOOLS/'interfaces'), '-I', str(BUILD)]
    subprocess.run([*common, str(BUILD/'src/engine.cpp'),str(BUILD/'src/replay.cpp'),'-o',str(program)],
                   env=env, check=True, timeout=400)
    src = Path('native/v05/check-lag.cpp')
    need(sha(src.with_name('lag-grid.hpp')) == sha(BUILD/'src/lag-grid.hpp'), 'Different lag probe')
    lag = ROOT/'lag.exe'
    subprocess.run([*common, str(src),'-o',str(lag)],env=env,check=True,timeout=180)
    check = subprocess.check_output([lag],text=True).strip()
    print(check, flush=True)
    return program, check


def samples():
    yield 'quiet', np.zeros(48000, dtype='<f4')
    for name in ('P01','P03','P04','P05','P02','N01','N02','N06','Z01'):
        ref, x, _ = source(name)
        pos = ref['notes'][0]['on']
        yield name, x[max(0,pos-48000):pos+5*48000]
    first = sources()
    for ix, (key,x,r) in enumerate(entries(first,'check')):
        if ix in (0,21,48,71,88):
            yield 'chord-'+str(ix), x
        if ix == 88:
            break
    del first
    for ix,(key,x,r) in enumerate(tests(False)):
        if ix in (0,3,24,51,58):
            yield 'strings-'+str(ix),x
        if ix==58:
            break
    for order in range(2,6):
        for family in (True,False):
            x,r = mixture(6,order,family,'bright')
            yield 'bass-'+str(order)+'-'+str(family),x
    for order in (2,3):
        for timing in ('upper-first','bass-first'):
            x,r = mixture(2,order,False,'quick',('N02',order-2),-12,timing)
            yield f'pair-{order}-{timing}',x
    for speed in (62,94):
        for level,x,r in mixtures(source('P04'),source('N01'),speed,[0,-12]):
            yield f'repeated-{speed}-{level}',x


def run():
    images = matched_builds()
    ROOT.mkdir()
    exe, check = build()
    record = dict(start=stamp(), source=sha(BUILD/'sources.json'), tool=sha(CXX), flags=FLAGS,
                  replay=REPLAY, binary=sha(exe), script=sha(Path(__file__)), lag=check, rows=[])
    for i, (key,x) in enumerate(samples()):
        for rate in (44100,48000):
            a = convert(x,rate)
            width = (0,32,64,128,256)[i%5]
            payload = struct.pack('<4i',rate,len(a),13,width)+a.astype('<f8').tobytes()
            for mode in (CLARITY,None):
                baseline, = replay_batch(BUILD/'replay-native.exe',payload,mode)
                actual, = replay_batch(exe,payload,mode)
                need(actual==baseline, 'Wire mismatch ' + key)
                record['rows'].append(dict(test=key, rate=rate, width=width, mode=mode,
                       inputs=digest(payload), events=len(actual),
                       wire=digest(json.dumps(actual,separators=(',',':')).encode())))
        print(stamp(),key,len(record['rows']),flush=True)
    need(len(record['rows'])==144 and matched_builds()==images and sha(exe)==record['binary']
         and record['script']==sha(Path(__file__)), 'Guard verification incomplete')
    record['end']=stamp()
    write(ROOT/'run.json',record)


if __name__ == '__main__':
    run()
