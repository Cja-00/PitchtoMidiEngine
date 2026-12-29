"""Measure event invariance at the laptop's larger block size.

Use the existing isolated VST3 test host with a larger declared buffer
capacity. Feed exactly the development DI used by ShippingWire. Check
every event against the sealed short-block stream before projecting a
separate output-boundary cost. No audio device, port or DAW is opened.
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np

from phase6_surge import convert
from v05_eval import (BUILD, FAST, OUT, PREVIOUS, RATE, annotate, decode, digest,
                      folder, metrics, read, sha, source, stamp, write)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from native.v05.stage import MODULE, prior, replace


SMALL = (32, 64, 128, 256)
LARGE = (480, 512, 1024)
CARDS = (*FAST, 'P02', 'P05')
ROOT = OUT.parent
SETUPS = (
    ('Articulate', PREVIOUS, ROOT / 'v04-package/unpacked' / prior.MODULE),
    ('Clarity', OUT, ROOT / 'v05-candidate-package/unpacked' / MODULE),
)


def build_host(dest, build, name):
    parent = build / 'src/host-test.cpp'
    header = parent.with_name('test-host.hpp')
    manifest = read(build / 'sources.json')['generated']
    if (manifest[parent.name] != sha(parent) or manifest[header.name] != sha(header)
            or 'float input[2][1024]{},output[2][1024]' not in header.read_text()):
        raise ValueError('Unexpected host or buffer capacity')
    src = parent.read_text(encoding='utf8')
    src = replace(src, 'width>=-1&&width<=256', 'width>=-1&&width<=1024')
    src = replace(src, 'Host h(f,rate,2,0,muted);',
                  'Host h(f,rate,2,0,muted,std::max(256,width));')
    path = dest / f'wide-{name}.cpp'
    path.write_text(src, encoding='utf8', newline='\n')
    host = dest / f'wide-{name}.exe'
    tools = Path.home() / 'AppData/Local/PitchtoMidiEngine/tools'
    cmd = [tools / 'compiler/bin/clang++.exe', '-std=gnu++20', '-O3', '-DNDEBUG',
           '-DPME_PHASE6=1', '-DNOMINMAX', '-DUNICODE', '-DWIN32_LEAN_AND_MEAN',
           '-D_UNICODE', '-Wall', '-Wextra', '-ffp-contract=off', '-Wl,--no-insert-timestamp',
           '-static', '-I', build / 'src', '-I', build, '-isystem', tools / 'interfaces',
           path, build / 'libanalysis.a', '-lgdi32', '-luser32', '-lpsapi', '-o', host]
    subprocess.run(cmd, check=True)
    return host, {p.name: sha(p) for p in (parent, header, path, host, build / 'libanalysis.a')}


def unpack(stdout):
    result = json.loads(stdout)
    events = []
    for t, kind, ch, key, vel, voice in result.pop('events'):
        if kind == 2:
            if key != 129 or not (0 <= vel <= 127 and 0 <= voice <= 127):
                raise ValueError('Invalid bend message')
            key, vel, voice = vel + 128*voice, 0, -1
        events.append([t, kind, ch+1, key, vel, voice])
    return result, events


def check(host, module, frames, pcm, rate, mode, width, expected):
    packet = struct.pack('<4i', rate, frames, mode, width) + pcm
    out = subprocess.run([host, module, '--timing'], input=packet, check=True,
                         stdout=subprocess.PIPE, timeout=240)
    timing, wire = unpack(out.stdout)
    if (timing['samples'] != frames or timing['blocks'] != (frames+width-1)//width
            or wire != expected):
        raise ValueError(f'Event or process drift {module.name} {rate} {width} {mode}')
    # These are unpaced functional checks. The shipping clock measures cost.
    return dict(width=width, mode=mode, blocks=timing['blocks'], events=len(wire))


def scheduled(events, rate, width):
    """Round to the next input boundary plus a full output block.

    Measure timestamps in 48 kHz reference ticks. Width 0 is the plugin's
    requested offset alone. Count a sample on a boundary in the new block.
    """
    def tick(t):
        return (t*RATE+rate-1)//rate
    for t, *message in events:
        delivery = (t//width+2)*width if width else t
        yield tick(t), tick(delivery), *message, 0.


def target(base, meta, card, rate, pcm, ref):
    r, = [r for r in meta['rows'] if r['card'] == card and r['rate'] == rate]
    fp = base / 'ShippingWire' / f'{card}-{rate}.json.gz'
    if sha(fp) != r['target'] or digest(pcm) != r['input'] or ref != r['reference']:
        raise ValueError('Changed source, labels or events')
    seen = {x['width'] for x in r['cases'] if x['mode'] == 0}
    wire = json.loads(gzip.decompress(fp.read_bytes()))
    if len(wire) != r['events'] or not set(SMALL) <= seen:
        raise ValueError('Incomplete short-block record')
    return wire, r['target']


def inspect(dest):
    manifests = {}
    parent = read(PREVIOUS / 'release.json')
    for name, base, module in SETUPS:
        path = base / 'ShippingWire/run.json'
        run = read(path)
        if base == PREVIOUS and sha(path) != parent['v04-evidence/ShippingWire/run.json']:
            raise ValueError('Old control drift')
        if not run.get('end') or sha(module) != run['files']['plugin']:
            raise ValueError('Unverified module')
        manifests[name] = run
    start = stamp()
    hosts, build = {}, {}
    for name, base in [('Articulate', ROOT / 'v04-articulate'), ('Clarity', BUILD)]:
        hosts[name], build[name] = build_host(dest, base, name)
    results = dict(start=start, files=build, script=sha(Path(__file__)), rows=[],
                   manifests={n: sha(b / 'ShippingWire/run.json') for n, b, _ in SETUPS})
    for rate in (48000, 44100):
        for card in CARDS:
            ref, audio, frozen = source(card)
            pcm = convert(audio, rate).astype('<f4', copy=False).tobytes()
            for name, base, module in SETUPS:
                expected, target_hash = target(base, manifests[name], card, rate, pcm,
                                               frozen['reference'])
                host = hosts[name]
                checks = []
                for width in LARGE:
                    checks.append(check(host, module, len(pcm)//4, pcm, rate, 0, width, expected))
                # Include unity Pass and in-place ramped changes while capturing.
                for mode in (2, 28):
                    checks.append(check(host, module, len(pcm)//4, pcm, rate, mode, 480, expected))
                if name == 'Articulate':
                    # Dynamic side-by-side selector in the new VST3 vs the previous one.
                    checks.append(check(hosts['Clarity'], SETUPS[1][2], len(pcm)//4, pcm, rate, 1, 480, expected))
                scores = {}
                for width in (0, *SMALL, *LARGE):
                    score = annotate(ref, decode(scheduled(expected, rate, width)))
                    if score['open'] or score['swaps']:
                        raise ValueError('Open or reassigned voice')
                    scores[str(width)] = metrics(score)
                results['rows'].append(dict(rate=rate, card=card, version=name, target=target_hash,
                                            pcm=digest(pcm), checks=checks, scores=scores))
                print(rate, card, name, len(expected), [s['by'][4] for s in scores.values()], flush=True)
                if (any(sha(h) != build[label][h.name] for label, h in hosts.items()) or
                        any(sha(m) != manifests[n]['files']['plugin'] for n, b, m in SETUPS)):
                    raise ValueError('Changed binary')
                write(dest / 'run.json', results)
    results['end'] = stamp()
    write(dest / 'run.json', results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    inspect(folder(parser.parse_args().name))
