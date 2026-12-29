"""At the one censored end, test the same modules with one second of digital silence.

The mute is artificial. Do not credit it as a release in the performance.
No new audio file is written. Check the entire preceding MIDI stream and
the original ID, key and member at the artificial stop.
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess

from v05_buffers import SETUPS, unpack
from v05_eval import OUT, RATE, digest, folder, read, sha, source, stamp, write


def ending(wire, expected, n, match):
    if wire[:len(expected)] != expected:
        raise ValueError('Output before the cut changed')
    tail = wire[len(expected):]
    if any(e[0] < n or e[0] >= n + RATE or e[1] not in (1, 2) for e in tail):
        raise ValueError('Unexpected event or new start after the cut')
    ends = [e for e in tail if e[1] == 1]
    if len(ends) != 1 or (ends[0][2], ends[0][3], ends[0][5]) != (
            match['ch'], match['rawKey'], match['voice']):
        raise ValueError('Expected one release for the original voice')
    return ends[0][0] - n


def run(dest):
    ref, samples, frozen = source('N06')
    n = ref['frames']
    pcm = samples.astype('<f4', copy=False).tobytes()
    path = OUT / 'PlayerBuffers'
    files = read(path / 'run.json')['files']
    audit = dict(start=stamp(), script=sha(Path(__file__)), source=digest(pcm),
                 frames=n, silence=RATE, reference=frozen['reference'], trials=[])
    for name, base, module in SETUPS:
        host = path / ('wide-' + name + '.exe')
        clock = read(base / 'ShippingClock/run.json')
        if clock['module'] != sha(module) or files[name][host.name] != sha(host):
            raise ValueError('Changed module or host')
        score = base / 'ShippingClock/first-score/N06.json'
        if clock['results']['first']['files']['N06'] != sha(score):
            raise ValueError('Different reference score')
        s = read(score)
        m, = [r for r in s['matched'] if r['hit'] and r['actualOff'] is None]
        if s['open'] != 1 or m['kind'] != 'file-cut' or m['id'] != 'N06-006' or m['off'] != n:
            raise ValueError('Expected the final censored voice only')
        root = base / 'PlayerTakes'
        row = read(root / 'run.json')['results']['None/N06-0']
        raw = gzip.decompress((root / 'None/N06-0.events.gz').read_bytes())
        if digest(raw) != row['raw']:
            raise ValueError('Changed replay')
        expected = [[u+1, k, c, a, b, v if k != 2 else -1]
                    for u,k,c,a,b,v in json.loads(raw) if u+1 < n]
        last = None
        for width in (64, 480):
            packet = struct.pack('<4i', RATE, n+RATE, 0, width) + pcm + bytes(4*RATE)
            p = subprocess.run([host, module, '--timing'], input=packet, check=True,
                               stdout=subprocess.PIPE, timeout=180)
            meta, wire = unpack(p.stdout)
            if meta['samples'] != n+RATE or meta['blocks'] != (n+RATE+width-1)//width:
                raise ValueError('Truncated silence')
            offset = ending(wire, expected, n, m)
            if last is not None and wire != last:
                raise ValueError('Different event stream across block sizes')
            last = wire
            audit['trials'].append(dict(name=name, width=width, module=sha(module), host=sha(host),
                                        reference=sha(score), replay=row['raw'], count=len(expected),
                                        tail=wire[len(expected):], samples=offset))
            print(name, width, len(expected), 'events matched, release requested after',
                  offset, 'samples,', 1000*offset/RATE, 'ms')
    audit['end'] = stamp()
    write(dest / 'run.json', audit)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    run(folder(parser.parse_args().name))
