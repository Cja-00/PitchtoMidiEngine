"""Measure the cost of weaker strokes relative to a continuing low C.

Reuse the irregularly spaced DI edits from v0.4. Only the level of the
recorded upper part changes. Mix in float32 before supplying the one mono
channel to replay. Preserve all labelled attacks, including the first bass.
"""
import argparse
import gzip
import json
from pathlib import Path
import re

import numpy as np
from phase6_surge import convert
from v04_varied import varied, results
from v05_eval import ARTICULATE, BUILD, RATE, digest, folder, replay, sha, source, stamp, write


def mixtures(upper, low, interval, levels):
    solo, line = varied(upper, low, interval, False)
    mixed, notes = varied(upper, low, interval, True)
    if notes['notes'][1:] != line['notes'] or len(mixed) != len(solo):
        raise ValueError('Changed upper timings')
    # Read the same continuous low note directly. No subtraction or
    # source separation in the benchmark or in the detector.
    n = notes['notes'][0]
    start, end = n['excerpt']
    if n['key'] != 36 or n['off'] != end - start or end > low[0]['notes'][0]['offLo']:
        raise ValueError('Missing uninterrupted C2')
    bass = np.zeros_like(mixed)
    bass[:n['off']] = low[1][start:end]
    width = n['off'] - n['offLo']
    bass[:width] *= np.linspace(0, 1, width)
    bass[n['offLo']:n['off']] *= np.linspace(1, 0, width)
    # The original mixer adds the two crossed strokes to the bass one
    # after another. Grouping both first changes a few float32 sums by
    # a rounding unit. Keep the exact original packet for 0 dB.
    if not np.allclose(mixed, bass + solo, rtol=0, atol=np.finfo(np.float32).eps):
        raise ValueError('Different control mixture')
    for gain in levels:
        y = mixed if gain == 0 else bass + (solo * (10.0 ** (gain / 20))).astype('<f4')
        if not np.isfinite(y).all() or abs(y).max() >= 1:
            raise ValueError('Clipping in the mix')
        yield gain, y, notes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--build', default=BUILD.name)
    parser.add_argument('--levels', type=int, nargs='+', default=[0, -6, -12, -18], choices=range(-24, 1))
    parser.add_argument('--rates', type=int, nargs='+', default=[48000, 44100], choices=(48000, 44100))
    parser.add_argument('--intervals', type=int, nargs='+', default=[62, 78, 94], choices=(62, 78, 94))
    parser.add_argument('--flags', type=lambda v: None if v == 'default' else int(v),
                        nargs='+', default=[ARTICULATE, None])
    args = parser.parse_args()
    if not re.fullmatch('v05-[A-Za-z0-9-]+', args.build):
        parser.error('Expected private build name')
    if (any(len(set(v)) != len(v) for v in (args.levels, args.rates, args.flags, args.intervals))
            or any(f is not None and not 0 <= f <= 0x7fffffff for f in args.flags)):
        parser.error('Duplicate or invalid condition')
    exe = BUILD.parent / args.build / 'replay-native.exe'
    root = folder(args.name)
    line, drone = source('P04'), source('N01')
    meta = dict(begin=stamp(), setup=vars(args), script=sha(Path(__file__)),
                base=sha(Path('bench/v04_varied.py')), binary=sha(exe),
                sources=[s[2]['reference'] for s in (line, drone)], rows=[])
    write(root / 'run.json', meta)
    for interval in args.intervals:
        for level, x, ref in mixtures(line, drone, interval, args.levels):
            for rate in args.rates:
                audio = convert(x, rate)
                if np.max(abs(audio)) >= 1:
                    raise ValueError('Clipping on conversion')
                for flags in args.flags:
                    record, _ = replay(exe, audio, flags, rate=rate)
                    if sha(exe) != meta['binary']:
                        raise ValueError('Changed binary')
                    row, details = results(ref, record['events'], rate, len(audio))
                    first = details['score']['matched'][0]
                    if len(details['notes']) != 90 or first['key'] != 36:
                        raise ValueError('Changed plan')
                    tag = f'{interval}-{level}-{rate}-{flags}'
                    path = root / (tag + '.json.gz')
                    payload = json.dumps(dict(reference=ref, raw=record, **details),
                                         allow_nan=False).encode()
                    path.write_bytes(gzip.compress(payload, compresslevel=2, mtime=0))
                    entry = dict(interval=interval, level=level, rate=rate, flags=flags,
                                 tag=tag, trace=sha(path), pcm=digest(audio.tobytes()),
                                 bass=first['ms'], bassPitch=first['inTune'],
                                 bassTotal=first['valid'], **row)
                    meta['rows'].append(entry)
                    print(tag, 'clean', row['clean'], 'extra', row['fp'], 'bass', row['kept'], flush=True)
                write(root / 'run.json', meta)
    meta['end'] = stamp()
    write(root / 'run.json', meta)


if __name__ == '__main__':
    main()
