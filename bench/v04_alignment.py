"""Compare the two observed Live placements and four other 32-sample offsets.

This offline comparison uses requested MIDI sample times and the installed
VST3. A leading silence moves the whole input and all labelled windows.
The actual Live captures and paced results remain separate measurements.
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from v04_clock import INSTALL, MODULE, checked_module, combined
from v04_eval import (FAST, OUT, RAPID, RATE, digest, folder, read, sha, source,
                      stamp, write)
from v04_sound import SURGE, live, render

PREFIXES = (0, 32, 64, 96, 128, 160)


def shifted(ref, prefix):
    if ref['card'] != 'P04' or ref['rate'] != RATE or prefix not in PREFIXES:
        raise ValueError('Expected the 48 kHz stopped riff')
    fields = ('lo', 'on', 'hi', 'offLo', 'off', 'offHi', 'transient', 'stableProbe')
    notes = [dict(n, **{k: n[k] + prefix for k in fields if n.get(k) is not None})
             for n in ref['notes']]
    return dict(ref, notes=notes, frames=ref['frames'] + prefix)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    args = parser.parse_args()
    align = OUT / 'PlayerLiveAlign'
    root = OUT.parent / 'v04-articulate'
    module = INSTALL / MODULE
    host = root / 'receiver-test.exe'
    index = read(align / 'run.json')
    if (not index.get('end') or index['setup']['clock'] != 'requested' or
            index['setup']['sensitivity'] != 0 or tuple(index['setup']['prefix']) != PREFIXES or
            index['binary'] != sha(root / 'replay-native.exe') or sha(module) != checked_module()):
        raise ValueError('Expected the final matched phase run')
    player = (live.PROJECT / live.PLAYER).read_bytes()
    if player != live.sets()[0][live.PLAYER]:
        raise ValueError('Changed player')
    patch = live.processor(player)
    refs = {c: source(c) for c in FAST + ('P02', 'P05')}
    inputs = [Path(__file__), align / 'run.json', host, module, SURGE, live.PROJECT / live.PLAYER]

    def hashes():
        return {p.name: sha(p) for p in inputs}

    dest = folder(args.name)
    log = dict(begin=stamp(), files=hashes(), rows=[])
    for prefix in PREFIXES:
        for flag, which, arm in [(RAPID, 'B', 'Rapid'), (None, 'A', 'Articulate')]:
            scores = {}
            for card, (_, _, frozen) in refs.items():
                key = f'{flag}/{card}-{prefix}'
                f = align / (key + '.json')
                if sha(f) != index['results'][key]['sha']:
                    raise ValueError('Changed score')
                s = read(f)
                if s['reference'] != frozen['reference'] or s['prefix'] != prefix or s['card'] != card:
                    raise ValueError('Wrong reference or alignment')
                scores[card] = s
            summary = combined([scores[c] for c in FAST])
            ref, audio, _ = refs['P04']
            key = f'{flag}/P04-{prefix}'
            f = align / (key + '.events.gz')
            payload = gzip.decompress(f.read_bytes())
            rec = index['results'][key]
            if sha(f) != rec['compressed'] or digest(payload) != rec['raw']:
                raise ValueError('Changed event packet')
            expected = [[t+1, kind, ch, k, val, 0 if kind == 2 else ident]
                        for t, kind, ch, k, val, ident in json.loads(payload)]
            x = np.pad(audio, (prefix, 0))
            row = render(dest, module, host, x, patch, which, f'{prefix}-{arm}', RATE, 64,
                         expected, shifted(ref, prefix))
            if row['by'] != scores['P04']['by'] or row['gaps']['gaps'] != 52:
                raise ValueError('Changed scored windows')
            entry = dict(prefix=prefix, arm=arm, fast=summary, riff=row,
                         pcm=digest(x.tobytes()),
                         chords=index['results'][f'{flag}/P02-{prefix}']['metrics'],
                         sustain=index['results'][f'{flag}/P05-{prefix}']['metrics'])
            log['rows'].append(entry)
            write(dest / 'report.json', log)
    if log['files'] != hashes():
        raise ValueError('Inputs changed')
    log['end'] = stamp()
    write(dest / 'report.json', log)


if __name__ == '__main__':
    main()
