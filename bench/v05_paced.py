"""Pace the two private modules at 480 frames, in opposite order on the repeat.

This is the isolated Windows host with an enlarged array, not a Live or
driver timing claim. The shorter 64-frame captures retain their exact host.
Validate every event and compare both parsers on the archived 64-frame data.
"""
import argparse
import csv
from collections import Counter
import os
from pathlib import Path
import subprocess

import numpy as np

from phase6_capture import clock, measure
from phase6_score import boundary, captured
from v04_clock import combined, verify_wire
from v05_buffers import SETUPS, replace
from v05_eval import (BUILD, FAST, OUT, PREVIOUS, RATE, annotate, decode, digest,
                      folder, read, sha, source, stamp, write)
from v05_freeze import MODULE_HASH, PRIOR, require


WIDTH = 480
PLAN = (('Articulate', 1), ('Clarity', 1), ('Clarity', 2), ('Articulate', 2))


def build(dest):
    files = [BUILD / 'src' / f for f in ('event-test.cpp', 'vst-test-module.hpp')]
    for p in files:
        require(sha(p) == read(BUILD / 'sources.json')['generated'][p.name] ==
                sha(PREVIOUS.parent / 'v04-articulate/src' / p.name), 'Different host source')
    source = files[0].read_text(encoding='utf8')
    source = replace(source, 'width>=32&&width<=256', 'width>=32&&width<=480')
    arrays = 'float left[256],right[256],ol[256],orr[256];'
    source = replace(source, arrays, arrays.replace('256', '480'))
    path = dest / 'clock-480.cpp'
    path.write_text(source, encoding='utf8', newline='\n')
    host = dest / 'clock-480.exe'
    tools = Path.home() / 'AppData/Local/PitchtoMidiEngine/tools'
    subprocess.run([tools / 'compiler/bin/clang++.exe', '-std=gnu++20', '-O3', '-DNDEBUG',
                    '-DPME_PHASE6=1', '-DNOMINMAX', '-DUNICODE', '-DWIN32_LEAN_AND_MEAN',
                    '-D_UNICODE', '-Wall', '-Wextra', '-ffp-contract=off', '-Wl,--no-insert-timestamp',
                    '-static', '-I', BUILD / 'src', '-I', BUILD, '-isystem', tools / 'interfaces',
                    path, '-luser32', '-o', host], check=True)
    return host, {p.name:sha(p) for p in (*files, path, host)}


def delivered(path, times, width):
    ready = boundary(times, width)
    with path.open(newline='') as stream:
        for row in csv.reader(stream):
            require(len(row) == 9, 'Incomplete event')
            sample, end, bus, kind, channel, value, arg, ident = map(int, row[:8])
            extra = float(row[8])
            index = sample // width
            require(bus == 0 and 0 <= sample < end and index < len(times) and end == times[index,0],
                    'Event outside block')
            if kind == 65535:
                require(value == 129 and 0 <= arg < 128 and extra.is_integer() and 0 <= extra < 128,
                        'Unexpected channel message')
                kind, value, arg = 2, arg + 128 * int(extra), 0
            require(kind in (0, 1, 2), 'Unexpected event type')
            yield sample, int(ready[index]), kind, channel, value, arg, ident, extra if kind == 0 else 0.


def check_parser():
    old = PREVIOUS / 'ShippingClock/first'
    for card in FAST:
        r = source(card)[0]
        times = clock(old / (card + '.clock'), r['frames'], 64)
        require(list(delivered(old / (card + '.csv'), times, 64)) == list(captured(old, card, r)),
                'Different event interpretation at 64 frames')


def trial(dest, host, binary, controls, reference, name, label):
    root = dest / name
    root.mkdir()
    scores = dest / (name + '-score')
    scores.mkdir()
    run = dict(plugin=label, binary=controls['module'], host=controls['host'], rate=RATE,
               width=WIDTH, pace=True, start=stamp(), cards={})
    timing, results, files = [], [], {}
    slips = Counter()
    for card in FAST:
        ref, audio, frozen = source(card)
        raw = audio.astype('<f4', copy=False).tobytes()
        require(controls['module'] == sha(binary) and controls['host'] == sha(host), 'Changed host or module')
        timer = root / (card + '.clock')
        print(stamp(), name, card, 'start', flush=True)
        result = subprocess.run([host, binary.resolve(), str(RATE), str(WIDTH)], capture_output=True,
                                input=raw, timeout=len(audio)/RATE*2+40,
                                env=dict(os.environ, PME_PACED='1', PME_TIMING=str(timer)))
        path = root / (card + '.csv')
        path.write_bytes(result.stdout)
        (root / (card + '.txt')).write_bytes(result.stderr)
        log = result.stderr.decode(errors='replace')
        require(not result.returncode and f'processed={len(audio)}' in log.splitlines()
                and 'paced=1' in log and 'declaredLatency=0' in log, log[-600:])
        ticks = clock(timer, len(audio), WIDTH)
        events = list(delivered(path, ticks, WIDTH))
        verify_wire(card, ref['frames'], events, None, reference / 'PlayerTakes')
        for u,d,k,*_ in events:
            require(d > u, 'Backdated delivery')
            if d > (u//WIDTH + 2)*WIDTH:
                slips[k] += 1
        costs = measure(ticks)
        entry = annotate(ref, decode(events))
        entry.update(reference=frozen['reference'], source=ref['source'], cost=costs)
        results.append(entry)
        score = scores / (card + '.json')
        write(score, entry)
        files[card] = sha(score)
        run['cards'][card] = dict(frames=len(audio), input=digest(raw), log=digest(result.stderr),
                                  timing=sha(timer), events=digest(result.stdout), costs=costs, end=stamp())
        write(root / 'run.json', run)
        if timing:
            ticks[:,0] += timing[-1][-1,0]
        timing.append(ticks)
        print(stamp(), name, card, entry['by'][3:], costs, flush=True)
    require(controls['module'] == sha(binary) and controls['host'] == sha(host), 'Changed module or host')
    run['end'] = stamp()
    write(root / 'run.json', run)
    return dict(manifest=sha(root / 'run.json'), files=files, module=run['binary'], slips=dict(slips),
                fast=combined(results), fastClock=measure(np.vstack(timing)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--preflight', action='store_true')
    args = ap.parse_args()
    require(sha(PREVIOUS / 'release.json') == PRIOR, 'Earlier receipt changed')
    previous = read(PREVIOUS / 'release.json')
    check_parser()
    dest = folder(args.name)
    host, hashes = build(dest)
    modules = {label:(reference, module) for label,reference,module in SETUPS}
    setup = dict(Articulate=previous['installed'], Clarity=MODULE_HASH)
    run = dict(start=stamp(), plan=PLAN, script=sha(Path(__file__)), hosts=hashes,
               host=sha(host), width=WIDTH, modules=setup, results={})
    for label, (reference, module) in modules.items():
        require(setup[label] == sha(module), 'Different package')
        if args.preflight:
            # Short real prefix tests host setup and event encoding only.
            card = 'P01'
            _, audio, _ = source(card)
            n = RATE * 4
            timer = dest / (label + '.clock')
            proc = subprocess.run([host, module.resolve(), str(RATE), str(WIDTH)],
                                  env=dict(os.environ, PME_PACED='1', PME_TIMING=str(timer)),
                                  input=audio[:n].astype('<f4').tobytes(), capture_output=True, check=True)
            path = dest / (label + '.csv')
            path.write_bytes(proc.stdout)
            rows = list(delivered(path, clock(timer,n,WIDTH), WIDTH))
            verify_wire(card, n, rows, None, reference / 'PlayerTakes')
            require(any(r[2] == 0 for r in rows), 'No note in test prefix')
            print(label, len(rows), 'prefix events checked')
    if args.preflight:
        return
    write(dest / 'run.json', run)
    for label, number in PLAN:
        reference, module = modules[label]
        controls = dict(module=setup[label], host=run['host'])
        name = f'{label}{number}'
        entry = trial(dest, host, module, controls, reference, name, label)
        run['results'][name] = entry
        print(name, entry['fast'], entry['fastClock'], entry['slips'], flush=True)
        write(dest / 'run.json', run)
    run['end'] = stamp()
    write(dest / 'run.json', run)


if __name__ == '__main__':
    main()
