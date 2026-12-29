"""Post-selection component diagnostics at 48 kHz. No tuning or build changes.

Compare the selected replay with exactly one switch off. Check the complete
arm against the frozen scores by input hash before interpreting any change.
Do not add causal estimates across switches. They can interact.
"""
import argparse
import json
from pathlib import Path
import re
import struct
from unittest.mock import patch

import v06_strings as s
import v06_entries as e
import v06_long as long_notes
import v06_challenge as challenge
from v04_initial import replay_batch
from v05_balance import mixtures, results
from v06_available import eligible
from v06_eval import BUILD, OUT, RATE, digest, folder, read, sha, source, stamp, write
from v06_freeze import verify
from v06_sustain import DYNAMICS, grade, need

CONFIG = Path('native/v06/focus-config.hpp')
GROUPS = {
    'strings': ('AvailableStrings', 104, 'remaining passage nearerEnd innovation',
                'low prior hit by30 present kept46 free46 clean46 extras open'),
    'entries': ('CheckEntries', 96, 'innovation damp remaining passage',
                'prior kept first first80 by30 by80 fp stale80 clean open'),
    'low': ('Challenge', 240, 'owner support remaining returnPick',
            'low kept stopped extras early clean open'),
    'quiet': ('Challenge', 96, 'owner support pairHold residual remaining',
              'kept stopped high30 high80 upper extras clean open'),
    'long': ('LongChangesFull', 180, 'owner support pairHold residual upperOff',
             'kept stopped high80 upper extras early late clean open'),
    'balance': ('Balance49', 12, 'remaining passage nearerEnd',
                'n by30 clean kept merged fp open'),
}


def cases(name):
    if name == 'strings':
        valid = eligible()
        def selected(*args):
            return valid if args == (0, 29, 2) else range(*args)
        with patch.object(s, 'range', selected, create=True):
            yield from s.tests(True)
    elif name == 'entries':
        yield from e.entries(e.sources(), 'check')
    elif name in ('low', 'quiet'):
        with patch.dict(DYNAMICS, challenge.ALTERNATIVES):
            for k in challenge.changes('solo' if name == 'low' else 'pairs'):
                if name == 'quiet' and (k[1] != 3 or k[5] != -15):
                    continue
                audio, ref = challenge.mixture(*k)
                yield k, audio, ref
    elif name == 'long':
        for index in range(15):
            yield from long_notes.trials(index)
    elif name == 'balance':
        lead, low = source('P04'), source('N01')
        for interval in (62, 78, 94):
            for gain, x, r in mixtures(lead, low, interval, [0, -6, -12, -18]):
                yield (interval, gain), x, r


def prior(name, parent):
    d = read(OUT / parent / 'run.json')
    need(d.get('end'), 'Earlier result incomplete')
    if name in ('quiet', 'low'):
        d = d['groups']['solo' if name == 'low' else 'pairs']
    selected = {}
    for t in d['rows']:
        if t['rate'] != RATE or t.get('flags') is not None:
            continue
        if name == 'quiet' and (t['key'][1] != 3 or t['key'][5] != -15):
            continue
        selected[t['pcm']] = t.get('Focus', t)
    return selected


def inspect(name, ref, events, n):
    if name == 'entries':
        return e.measure(ref, events, n, RATE)[0]
    if name == 'strings':
        return s.score(ref, events, RATE, n)[0]
    if name == 'balance':
        return results(ref, events, RATE, n)[0]
    return grade(ref, events, RATE, n)[0]


def run(name):
    parent, count, settings, names = GROUPS[name]
    keys = names.split()
    expected = prior(name, parent)
    need(len(expected) == count, 'Unexpected earlier count')
    sealed = verify()
    exe = BUILD / 'replay-native.exe'
    mask = {k:int(v) for k, v in re.findall(r'constexpr unsigned (\w+) = (\d+);', CONFIG.read_text())}
    modes = {'full': None, **{key:0xffffffff ^ mask[key] for key in settings.split()}}
    need(all(mask[key] & (mask[key]-1) == 0 for key in settings.split()), 'Not individual switches')
    tag = 'Effect-' + name
    dest = folder(tag) / 'run.json'
    log = dict(start=stamp(), script=sha(Path(__file__)), selection=sha(OUT/'selection.json'),
               config=sha(CONFIG), parent=sha(OUT/parent/'run.json'), binary=sha(exe), flags=modes, rows=[])
    packets = []
    seen = set()
    def flush():
        buf = b''.join(struct.pack('<4i', RATE, len(x), 13, 64) + x.astype('<f8').tobytes()
                       for _, x, ref in packets)
        batch = []
        for key, x, ref in packets:
            pcm = digest(x.tobytes())
            need(pcm in expected and pcm not in seen, 'Different input ' + str(key))
            seen.add(pcm)
            batch.append(dict(key=key, pcm=pcm, events={}))
        for mode, flags in modes.items():
            need(sha(exe) == sealed['replay'], 'Replay drift')
            for row, (_, x, ref), events in zip(batch, packets, replay_batch(exe, buf, flags), strict=True):
                scores = inspect(name, ref, events, len(x))
                row[mode] = {k:int(scores[k]) for k in keys}
                row['events'][mode] = digest(json.dumps(events, separators=(',', ':')).encode())
                if mode == 'full':
                    need(row[mode] == {k:int(expected[row['pcm']][k]) for k in keys},
                         'Control drift ' + str(row['key']))
        log['rows'].extend(batch)
        write(dest, log)
        packets.clear()
        print(stamp(), name, len(log['rows']), count, flush=True)
    for item in cases(name):
        packets.append(item)
        if len(packets) == (3 if name in ('long', 'balance') else 8):
            flush()
    if packets:
        flush()
    need(set(expected) == seen and len(log['rows']) == count and sealed == verify()
         and log['script'] == sha(Path(__file__)), 'Incomplete comparison')
    log['end'] = stamp()
    write(dest, log)


def summary(name):
    log = read(OUT / ('Effect-' + name) / 'run.json')
    need(log.get('end') and len(log['rows']) == GROUPS[name][1], 'Incomplete ' + name)
    def add(k):
        return [sum(t[k][field] for t in log['rows']) for field in GROUPS[name][3].split()]
    full = add('full')
    print(name, len(log['rows']), GROUPS[name][3])
    print('Full', *full)
    for k in log['flags']:
        if k == 'full':
            continue
        print('Off', k, *[v-b for v,b in zip(add(k), full, strict=True)])


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('groups', choices=tuple(GROUPS), nargs='+')
    ap.add_argument('--run', action='store_true')
    args = ap.parse_args()
    for group in args.groups:
        if args.run and not (OUT / ('Effect-' + group)).exists():
            run(group)
        summary(group)
