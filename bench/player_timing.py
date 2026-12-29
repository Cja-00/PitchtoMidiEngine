"""Supplementary player A/B check after the two private release receipts.

Verify public VST3 events for the Rapid setting of the installed v0.4 device
against v0.3. Then vary only the host block origin on the verified streams.
Assign the starts afresh at each origin. No new labels or audio are produced.
"""
import argparse
import gzip
import json
from pathlib import Path
import re

import numpy as np

from phase6_score import assign, decode
from v04_clock import INSTALL, MODULE, checked_module
from v04_eval import PREVIOUS as RAPID_DATA, RAPID
from v05_buffers import CARDS, check, scheduled
from v05_eval import FAST, MS, OUT, PREVIOUS, RATE, annotate, digest, read, sha, source, stamp, write
from v05_freeze import PRIOR, RECEIPT, require


PIN = 'a469875fd87a0017d219e48ce0e28099ccc9a7fbcc6e232f81b136bf6807b66a'
WIDTHS = (64, 128, 256, 480)
ARMS = (('Rapid', PREVIOUS, RAPID), ('Articulate', PREVIOUS, None), ('Clarity', OUT, None))


def counts(notes, voices, width, phase):
    """A common initial sample offset in the host block, with fixed detector events."""
    if not width or width < 0 or not 0 <= phase < width:
        raise ValueError('Invalid alignment')
    starts = [dict(initial=v['initial'], on=((v['offset']+phase)//width+2)*width-phase)
              for v in voices]
    pairs = assign(notes, starts, 80, 50)
    delivered = [starts[j]['on'] - notes[i]['on'] for i, j in pairs.items()
                 if starts[j]['on'] < notes[i]['offHi']]
    return [sum(x <= t*MS for x in delivered) for t in (20, 30, 50, 80)] + [len(starts)-len(pairs)]


def stream(base, flag, card, frames, receipts):
    root = base / 'PlayerTakes'
    manifest = root / 'run.json'
    pin = receipts[0][str(base.name) + '/PlayerTakes/run.json'] if base == PREVIOUS else (
        receipts[1][manifest.as_posix()])
    require(sha(manifest) == pin, 'Different source manifest')
    tag = f'{flag}/{card}-0'
    row = read(manifest)['results'][tag]
    content = gzip.decompress((root / (tag+'.events.gz')).read_bytes())
    require(digest(content) == row['raw'], 'Changed stream')
    if flag == RAPID:
        previous = read(RAPID_DATA / 'Shipping/127' / f'{card}-0.json')
        require(previous['eventHash'] == row['raw'], 'Archived Rapid stream mismatch')
    wire = [[t+1, k, c, a, b, ident if k != 2 else -1] for t,k,c,a,b,ident in json.loads(content)
            if t+1 < frames]
    return wire, row['raw']


def compare(dest):
    old = PREVIOUS / 'release.json'
    require(sha(old) == PRIOR and sha(RECEIPT) == PIN, 'Changed private receipts')
    seals = read(old), read(RECEIPT)
    plugin = INSTALL / MODULE
    host = OUT / 'PlayerBuffers/wide-Articulate.exe'
    require(sha(host) == seals[1][host.as_posix()] and
            sha(plugin) == checked_module() == seals[0]['installed'], 'Changed device or host')
    report = dict(start=stamp(), plugin=sha(plugin), host=sha(host), script=sha(Path(__file__)),
                  receipts=[PRIOR, PIN], rate=RATE, checks=[], labels={}, columns=['20','30','50','80','fp'],
                  scores={}, differences={})
    inputs = {name:[] for name, _, _ in ARMS}
    for card in CARDS:
        ref, audio, frozen = source(card)
        pcm = audio.astype('<f4', copy=False).tobytes()
        report['labels'][card] = [frozen['reference'], digest(pcm)]
        for name, base, flag in ARMS:
            wire, pin = stream(base, flag, card, ref['frames'], seals)
            if base == PREVIOUS:
                for width in WIDTHS:
                    row = check(host, plugin, len(audio), pcm, RATE, int(flag == RAPID), width, wire)
                    report['checks'].append(dict(row, name=name, card=card, source=pin))
            if card in FAST:
                voices, issues, setup = decode(scheduled(wire, RATE, 0))
                require(not issues and not setup, 'Malformed wire events')
                inputs[name].append((ref, voices, wire))
        print(card, 'installed modes checked at', WIDTHS, flush=True)
    require(sha(plugin) == report['plugin'] and sha(host) == report['host'], 'Changed during check')
    write(dest / 'run.json', report)
    for width in WIDTHS:
        rows = {}
        for name, _, _ in ARMS:
            result = np.zeros((width,5), dtype=int)
            for ref, voices, wire in inputs[name]:
                full = annotate(ref, decode(scheduled(wire, RATE, width)))
                trials = [counts(ref['notes'], voices, width, p) for p in range(width)]
                require(trials[0] == [*full['by'][3:], full['fp']], 'Different full score at origin')
                result += np.asarray(trials)
            print(width, name, 'original', result[0].tolist(), 'min', result.min(0).tolist(),
                  'max', result.max(0).tolist(), flush=True)
            rows[name] = result
        report['scores'][width] = {k:v.tolist() for k,v in rows.items()}
        report['differences'][width] = {}
        for old_name, new_name in [('Rapid','Articulate'), ('Articulate','Clarity')]:
            by30 = rows[new_name][:,1] - rows[old_name][:,1]
            change = dict(min=int(by30.min()), max=int(by30.max()), more=int(sum(by30>0)),
                          same=int(sum(by30==0)), fewer=int(sum(by30<0)))
            report['differences'][width][new_name] = change
            print(width, new_name, change, flush=True)
        write(dest / 'run.json', report)
    report['end'] = stamp()
    write(dest / 'run.json', report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    args = parser.parse_args()
    if not re.fullmatch('player-[a-zA-Z0-9-]+', args.name):
        parser.error('Use a fresh player- output name')
    dest = OUT.parent / args.name
    dest.mkdir()
    compare(dest)
