"""Offline evidence near a labelled return or mute, on the development DI.

This audit uses reference directions and arbitrary windows on both sides
of a label. It is never a source of tracker inputs. The mixed signal can
leave ambiguous lines where two partials share a frequency.
"""
import argparse
from pathlib import Path

import numpy as np
from v05_eval import CONTROL, FAST, RATE, MS, digest, folder, sha, source, stamp, write


def level(x):
    return float(np.sqrt(np.mean(np.abs(x)**2)))


def window(a, start, length):
    if not 0 <= start <= len(a) - length:
        raise ValueError('Outside source')
    return a[start:start+length].astype(np.float64)


def harmonic_views(x, note, others, centre, width=24):
    """Estimate complex harmonics while accounting for nearby strings.

    Fit cosines and sines to the mixed DI, with the centres of all
    windows on the same clock. Exclude shared lines from the summary.
    Frequencies are approximations, so keep the actual residual energy.
    """
    pitch = note['initial']
    length = width * MS
    if width < 12 or width > 64:
        raise ValueError('Unsupported span')
    bases = [440 * 2**((p-69)/12) for p in [pitch, *others]]
    lines = [(i, h, f*h) for i, f in enumerate(bases)
             for h in range(1, 15) if f*h < 4100]
    # Shared orders are represented once, and are never evidence unique
    # to the labelled string. The surrounding fits still need that energy.
    selected = []
    for i, h, freq in lines:
        if all(abs(freq - v) > 350 / width for _, _, v in selected):
            selected.append((i, h, freq))
    interest = [(k, h) for k, (i, h, freq) in enumerate(selected) if i == 0 and
                all(j == 0 or abs(freq - v) >= 700/width for j, _, v in lines)]
    if not interest:
        return {}
    t = np.arange(length) / RATE
    freqs = np.array([f for _, _, f in selected])
    weights = np.sqrt(np.hanning(length))
    basis = np.exp(2j*np.pi*t[:, None]*freqs)
    design = np.column_stack([np.ones(length), basis.real, -basis.imag])
    steps = list(range(-3*width, 5*width+1, 4))
    offsets = np.array(steps) * MS
    if centre + offsets[0] < length or centre + offsets[-1] > len(x):
        return {}
    signals = np.column_stack([window(x, centre + o - length, length) for o in offsets])
    coef = np.linalg.lstsq(design*weights[:, None], signals*weights[:, None], rcond=1.e-4)[0]
    residual = (signals - design@coef) * weights[:, None]
    real, imag = np.split(coef[1:], 2)
    z = (real + 1j*imag) * np.exp(-2j*np.pi*freqs[:, None]*(offsets - length)/RATE)
    own = z[[k for k, _ in interest], :]
    result = []
    for j, tick in enumerate(steps):
        row = dict(endMs=tick, mag=level(signals[:, j]), unexplained=level(residual[:, j]),
                   separate=float(np.linalg.norm(own[:, j])/np.sqrt(2)),
                   amplitudes=np.abs(own[:, j]).tolist())
        if j >= 3*width//4:
            last, prev, prior, old = [own[:, j-i*width//4] for i in range(4)]
            def discrepancy(a, b, c):
                # Continue the measured rate of phase change in each line.
                expected = b*b*np.conj(c)/(np.abs(b)*np.abs(c)+1.e-16)
                return np.abs(a - expected)
            deviation = discrepancy(last, prev, prior)
            previous = discrepancy(prev, prior, old)
            change = np.maximum(deviation-previous, 0)
            growth = np.maximum(np.abs(last)-np.maximum(np.abs(prev), np.abs(prior)), 0)
            row.update(change=float(np.linalg.norm(change)/np.sqrt(2)),
                       rise=float(np.linalg.norm(growth)/np.sqrt(2)))
        result.append(row)
    return dict(orders=[h for _, h in interest], neighbours=others, width=width, samples=result)


def observe(x, ns, i, which):
    n = ns[i]
    t = n[which]
    others = sorted(set(m['initial'] for m in ns if m['on'] <= t+32*MS and
                        m['off'] > t-48*MS and abs(m['initial']-n['initial']) > .65))
    return harmonic_views(x, n, others, t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--cards', choices=FAST+CONTROL, nargs='+', default=list(FAST+CONTROL))
    args = ap.parse_args()
    root = folder(args.name)
    report = dict(begin=stamp(), script=sha(Path(__file__)), cards={})
    for card in args.cards:
        ref, x, frozen = source(card)
        notes = ref['notes']
        rows = []
        for i, n in enumerate(notes):
            row = dict(id=n['id'], key=n['key'], confidence=n['confidence'])
            for which in ('on', 'off'):
                view = observe(x, notes, i, which)
                if view:
                    row[which] = view
            rows.append(row)
        path = root / (card+'.json')
        write(path, rows)
        report['cards'][card] = dict(n=len(rows), file=sha(path), ref=frozen['reference'],
                                     pcm=digest(x.astype('<f4').tobytes()))
        print(card, len(rows), flush=True)
        write(root/'run.json', report)
    report['end'] = stamp()
    write(root/'run.json', report)


if __name__ == '__main__':
    main()
