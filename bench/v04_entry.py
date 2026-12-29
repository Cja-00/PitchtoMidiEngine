"""Stress one real rolled chord at finely spaced sample placements.

Check the emitted sequence on a short crop as a diagnostic. The full
P02 score, including timing and holds, stays in v04_protect.py.
"""
import argparse
from collections import Counter
from pathlib import Path
import struct
import numpy as np

from phase6_surge import convert
from v04_eval import BUILD, RATE, RAPID, decode, delivered, digest, folder, sha, source, stamp, write
from v04_initial import replay_batch


def placements(rate, ref, signal):
    # Keep the crop aligned with both 2 ms ticks, their parity and
    # quarter-rate decimation. Sweep 4 ms at two-sample intervals.
    if rate not in (44100, 48000) or ref['card'] != 'P02' or ref['split'] != 'development':
        raise ValueError('Expected verified chord reference')
    expected = ref['notes'][12:16]
    step = 1764 if rate == 44100 else 192
    start = round(expected[0]['on'] * rate / RATE)
    cut = (start - round(rate * .620)) // step * step
    end = start + round(.5 * rate)
    if cut * RATE <= ref['notes'][11]['offHi'] * rate or any(
            t['offLo'] * rate <= end * RATE for t in expected):
        raise ValueError('Missing the isolated onset of a four-note group')
    section = convert(signal, rate)[cut:end]
    for prefix in range(0, round(rate * .004), 2):
        x = np.pad(section, (prefix, 0))
        meta = dict(rate=rate, cut=cut, end=end, prefix=prefix, frames=len(x), start=start,
                    pcm=digest(x.astype('<f4').tobytes()))
        yield meta, struct.pack('<4i', rate, len(x), 13, 64) + x.astype('<f8').tobytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    args = parser.parse_args()
    ref, x, frozen = source('P02')
    notes = ref['notes'][12:16]
    exe = BUILD / 'replay-native.exe'
    dest = folder(args.name)
    run = dict(begin=stamp(), binary=sha(exe), reference=frozen['reference'],
               target=[n['id'] for n in notes], script=sha(Path(__file__)), trials=[])
    for rate in [44100, 48000]:
        metas, packets = zip(*placements(rate, ref, x))
        for flags in [RAPID, None]:
            if sha(exe) != run['binary']:
                raise ValueError('Changed replay')
            traces = replay_batch(exe, b''.join(packets), flags)
            keys = Counter()
            ok = 0
            for meta, events in zip(metas, traces, strict=True):
                seq, issues, setup = decode(delivered(events, meta['frames'], meta['prefix'], clock='requested'))
                if issues or setup:
                    raise ValueError('Unexpected sender messages')
                starts = [dict(key=v['key'], pitch=v['initial'],
                               ms=1000 * (v['on'] + meta['cut'] - meta['start']) / rate)
                          for v in seq]
                keys[tuple(v['key'] for v in seq)] += 1
                matched = (len(seq) == len(notes) and
                           all(abs(v['initial'] - n['initial']) <= .50 for v, n in zip(seq, notes)))
                ok += matched
                run['trials'].append(dict(**meta, flags=flags, starts=starts, matched=matched))
            print(rate, flags, ok, '/', len(metas), 'initial pitches in order, keys', keys, flush=True)
            write(dest / 'run.json', run)
    run['end'] = stamp()
    write(dest / 'run.json', run)


if __name__ == '__main__':
    main()
