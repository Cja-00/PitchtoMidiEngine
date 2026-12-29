"""Isolate disappearing G3 in the existing five-minute response test.

Instrument a private copy of the exact staged source. The probe has no
audio device, plugin or release use. Keep the original generator intact.
"""
from pathlib import Path
import os
import subprocess

from v06_eval import BUILD, OUT, read, sha, write, stamp
from v06_freeze import verify
from v06_compare import need

TOOLS = Path.home()/'AppData/Local/PitchtoMidiEngine/tools'
ROOT = OUT/'DriftProbe'
LOCATION = 'if(v.id==high && fading>=2 && s.now-through<s.samples(9)) {'
INSPECT = """
            for(auto& lower:s.held) if(lower.id==low) {
                std::fprintf(stderr,"Drop sample=%lld hi=%d lo=%d links=%d/%d losses=%lld/%lld "
                  "levels=%.5g/%.5g peaks=%.5g/%.5g pitch=%.6g/%.6g "
                  "shared=%lld through=%lld ratio=%.4g err=%.4g lag=%.4g\\n",
                  (long long)s.now, v.id, lower.id, v.link, lower.link,
                  (long long)v.loss,(long long)lower.loss,v.level,lower.level,
                  v.peak,lower.peak,v.pitch,lower.pitch,(long long)(s.now-lastUpper),
                  (long long)(s.now-through),ratio,s.lag.err,s.lag.note);
            }"""


def compile_test(root):
    compiler = TOOLS/'compiler/bin/clang++.exe'
    env = dict(os.environ, PATH=str(compiler.parent)+os.pathsep+os.environ['PATH'])
    args = [str(compiler),'-std=gnu++20','-O3','-DNDEBUG','-DPME_PHASE6=1','-DUNICODE','-D_UNICODE',
            '-DWIN32_LEAN_AND_MEAN','-DNOMINMAX','-ffp-contract=off','-Wall','-Wextra','-static',
            '-Wl,--no-insert-timestamp','-isystem', str(TOOLS/'interfaces'),'-I',str(BUILD.resolve()),
            'engine.cpp','hold-test.cpp','-o','probe.exe']
    subprocess.run(args, cwd=root, env=env, check=True, timeout=360)
    return root/'probe.exe'


def probe():
    seal = verify()
    ROOT.mkdir()
    log = dict(start=stamp(), selection=sha(OUT/'selection.json'), script=sha(Path(__file__)), results={})
    for key, value in read(BUILD/'sources.json')['generated'].items():
        p = BUILD/'src'/key
        need(sha(p) == value, 'Changed file ' + key)
        if p.suffix not in ('.hpp','.h') and key not in ('engine.cpp','hold-test.cpp'):
            continue
        data = p.read_bytes()
        if key == 'dyad.hpp':
            needle = LOCATION.encode()
            need(data.count(needle) == 1, 'Different dyad rule')
            data = b'#include <cstdio>\n' + data.replace(needle, needle+INSPECT.encode())
        if key == 'hold-test.cpp':
            data = data.replace(b'for(auto test:{Constant,Drift,Colour,Dispersive})for(int key:{48,55})',
                                b'for(auto test:{Drift})for(int key:{55})')
        (ROOT/key).write_bytes(data)
    exe = compile_test(ROOT)
    log['binary'] = sha(exe)
    for sr in (48000,44100):
        p = subprocess.run([exe,'13','9',str(sr),'--pairs'], capture_output=True, check=True)
        log['results'][str(sr)]=dict(events=p.stdout.decode(), trace=p.stderr.decode())
        print(p.stderr.decode().splitlines()[:2], flush=True)
    log['end'] = stamp()
    need(verify()==seal, 'Selection drift')
    write(ROOT/'run.json',log)


if __name__ == '__main__':
    probe()
