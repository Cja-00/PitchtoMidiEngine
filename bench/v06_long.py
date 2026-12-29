"""Slow changes on 8 s sustained notes after choosing v0.6.

An extra diagnostic on known performances. Shift energy between the
existing partials of recorded C2 without replacing the phase. Attacks
of the independent upper strings come from actual unmodified N02 picks.
This cannot measure what an electrical sustainer really does on C2.
"""
from collections import defaultdict
from pathlib import Path
import struct

import numpy as np

from v04_initial import replay_batch
from v06_eval import OUT, digest, folder, read, sha, stamp, write
from v06_challenge import ENGINES
from v06_freeze import verify
from v06_sustain import (MS, RATE, START, bed, combine, compress, convert, data,
                         grade, move, need, validate)

HOLD = 8620 * MS + 17
MUTE = 6970 * MS + 11
PICK = 3860 * MS + 13
CHANGE = 1470 * MS + 25
N = HOLD + 450 * MS


def change_band(samples, order):
    """Fade a genuine component forward over 1.2 seconds, back over 1.5."""
    if not order:
        return samples.astype(float)
    padding = 1 << (HOLD + RATE - 1).bit_length()
    f = np.fft.rfftfreq(padding, 1 / RATE)
    centre = order * 440 * 2**((36-69)/12)
    dist = abs(f - centre)
    mask = .5 + .5*np.cos(np.pi*np.clip((dist-8)/15, 0, 1))
    partial = np.fft.irfft(np.fft.rfft(samples.astype(float), n=padding)*mask, n=padding)[:HOLD]
    # Local relative RMS targets from 400 ms windows, sampled every 50 ms.
    # Let the parent continue decaying. Do not amplify residual noise without limit.
    ticks = np.arange(START, HOLD-START, 50*MS)
    def level(x):
        p = np.r_[0., np.cumsum(x.astype(float)**2)]
        return p[ticks+START]-p[ticks-START]
    ratio = np.minimum(36., np.sqrt(level(samples)/(level(partial)+1.e-9)))
    t = np.arange(HOLD)
    def morph(start, span):
        return .5-.5*np.cos(np.pi*np.clip((t-start)/(span*MS), 0, 1))
    amount = .93*morph(CHANGE, 1200)*(1-morph(5550*MS, 1500))
    return (1-amount)*samples + amount*np.interp(t, ticks, ratio)*partial


def trials(index):
    low, base = bed(data('N01'), index, False, HOLD)
    arrival = PICK + index*107
    for order in (0, 2, 3, 5):
        y = change_band(low, order)
        options = [(0, 'solo')]
        if order in (2, 3):
            options.extend((db, first) for db in (-6, -15)
                           for first in ('bass-first', 'upper-first'))
        for db, first in options:
            stop = MUTE if first == 'bass-first' else HOLD
            audio = np.zeros(N, dtype='<f4')
            audio[:stop] = y[:stop]
            if stop != HOLD:
                audio[stop-8*MS:stop] *= np.linspace(1, 0, 8*MS)
            notes = [move(base, 0, stop, base['id'])]
            if first != 'solo':
                other = MUTE if first == 'upper-first' else HOLD
                shift = arrival-START
                # Even indices are C3, odd are G3. Keep the same partner across conditions.
                high, note = bed(data('N02'), 2*(index % 6)+order-2, False, other-shift)
                need(note['key'] == (48 if order == 2 else 55), 'Wrong partner')
                audio[shift:other] += high*np.float32(10**(db/20))
                notes.append(move(note, shift, other, note['id']))
            audio *= np.float32(.5)
            need(np.isfinite(audio).all() and abs(audio).max() < 1, 'Overload')
            ref = dict(card='N01', split='development-derivative', rate=RATE, frames=N, notes=notes)
            validate(ref)
            yield (index, order, db, first), audio, ref


def chunks(index, rate):
    batch = list(trials(index))
    lead = PICK + index*107 - START
    # At 48 kHz the raw prefixes are identical through the first changed
    # sample. For the 44.1 kHz copy leave 10 ms for the offline resampler.
    compare = min(lead, CHANGE) if rate == RATE else (CHANGE-10*MS)*rate//RATE
    packets = []
    for k, x, r in batch:
        a = convert(x, rate)
        need(np.isfinite(a).all() and abs(a).max() < 1, 'Converted overload')
        packets.append((k, a, r))
    for _, a, _ in packets:
        need(np.array_equal(packets[0][1][:compare], a[:compare]), 'Different prefix')
    return packets, compare


def run():
    selected = verify()
    root = folder('LongChangesFull')
    ids = {'Clarity': selected['control'], 'Focus': selected['replay']}
    manifest = dict(start=stamp(), script=sha(Path(__file__)), selection=sha(OUT/'selection.json'),
                    engines=ids, rows=[], traces={}, parents={k:data(k)[2]['reference']
                                                             for k in ('N01', 'N02')})
    for index in range(15):
        for rate in (48000, 44100):
            packets, common = chunks(index, rate)
            raw = [struct.pack('<4i', rate, len(x), 13, 64)+x.astype('<f8').tobytes()
                           for k, x, r in packets]
            start = len(manifest['rows'])
            traces = []
            for k, x, r in packets:
                manifest['rows'].append(dict(key=k, rate=rate, pcm=digest(x.astype('<f4').tobytes())))
                traces.append(dict(reference=r))
            for arm, exe in ENGINES.items():
                need(sha(exe) == ids[arm], arm)
                # New process per variant so that the public ID counter
                # starts at precisely the same value for the prefix test.
                streams = (replay_batch(exe, packet, None)[0] for packet in raw)
                for j, ((k, x, r), events) in enumerate(zip(packets, streams, strict=True)):
                    prefix = [e for e in events if e[0]+1 < common]
                    if not j:
                        before = prefix
                    need(before == prefix, 'Events changed before differing samples')
                    summary, details = grade(r, events, rate, len(x))
                    manifest['rows'][start+j][arm] = summary
                    traces[j][arm] = dict(events=events, result=details)
            save = root / f'{index}-{rate}.json.gz'
            compress(save, traces)
            manifest['traces'][save.name] = sha(save)
            write(root/'run.json', manifest)
            print(stamp(), index, rate, len(packets), flush=True)
    need(len(manifest['rows']) == 360 and selected == verify() and
         manifest['script'] == sha(Path(__file__)), 'Unexpected run')
    manifest['end'] = stamp()
    write(root/'run.json', manifest)


def report():
    manifest = read(OUT/'LongChangesFull/run.json')
    need(manifest.get('end'), 'Waiting for complete run')
    parts = defaultdict(list)
    for t in manifest['rows']:
        index, order, db, first = t['key']
        group = ('solo', order) if first == 'solo' else ('upper', order, db)
        parts[group].append(t)
    for group, rows in parts.items():
        for arm in ENGINES:
            counts = combine([t[arm] for t in rows])
            print(group, arm, *(counts[k] for k in ('cases', 'kept', 'upper', 'high80',
                                                    'extras', 'early', 'late', 'clean')))


if __name__ == '__main__':
    if not (OUT / 'LongChangesFull').exists():
        run()
    report()
