"""Continue the fixed gain ladder after a pre-capture disk guard.

No device or scoring changes. Confirm all earlier files before proceeding.
Each of the remaining runs needs less than the full-grid space estimate.
"""
from pathlib import Path
import shutil

import numpy as np

from v06_compare import c, PAIR, need, frozen, source
from v06_awake import timed
from v06_levels import summarize
from v06_operating import BUDGET, GRID, ROOT


def run():
    plan = c.read(ROOT/'plan.json')
    first = c.read(PAIR/'plan.json')
    identity = c.sha(Path(__file__))

    def check():
        need(frozen() == first == plan['control'] and plan['arm'] == 'mg3' and
             plan['levels'] == list(GRID) and plan['budget'] == BUDGET and
             plan['script'] == c.sha(Path('bench/v06_operating.py')) and
             plan['protocol'] == c.sha(Path('bench/v06_levels.py')) and
             identity == c.sha(Path(__file__)), 'Unexpected change')
    check()
    need(not (ROOT/'summary.json').exists(), 'Already completed')
    sizes = [sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
             for root in (ROOT/'30', PAIR/'2mg3', PAIR/'3mg3')]
    need((ROOT/'30/summary.json').exists() and 0 < max(sizes) < 80_000_000, 'Check space estimates')
    results = {}
    for db in GRID:
        path = ROOT/str(-db)
        scale = np.float32(10**(db/20))
        def audio(k):
            return (source(k)[1].astype('<f4', copy=False)*scale).astype('<f4', copy=False)
        inputs = {k:c.digest(audio(k).tobytes()) for k in c.DEV}
        if not (path/'summary.json').exists():
            check()
            free = shutil.disk_usage('.').free
            need(free > 450_000_000 + 2*max(sizes), 'Insufficient space')
            path.mkdir(exist_ok=True)
            need(not list(path.iterdir()), 'Incomplete capture')
            c.write(path/'continuation.json', dict(start=c.stamp(), script=identity,
                    plan=c.sha(ROOT/'plan.json'), earlier=list(results), free=free, sizes=sizes))
            with timed():
                c.capture(path/'mg3', 'mg3', c.DEV, audio, first['controls']['mg3'])
            _, report = summarize(path/'mg3', 'mg3', inputs, path)
            check()
            c.write(path/'summary.json', dict(end=c.stamp(), scale=float(scale),
                                             inputs=inputs, report=report))
        row = c.read(path/'summary.json')
        record = c.read(path/'mg3/run.json')
        need(row['scale'] == float(scale) and row['inputs'] == inputs and record['end'] and
             tuple(record['cards']) == c.DEV and all(record[k] == v for k,v in
             first['controls']['mg3'].items()), 'Changed step')
        for k, info in record['cards'].items():
            need(info['input'] == inputs[k], 'Changed sample stream')
            for suffix, attr in [('clock', 'timing'), ('txt', 'log'), ('csv', 'events')]:
                need(c.sha(path/'mg3'/(k+'.'+suffix)) == info[attr], 'Changed capture ' + k)
        results[str(db)] = row
        if row['report']['all']['fp'] <= BUDGET:
            break
    check()
    c.write(ROOT/'summary.json', dict(done=c.stamp(), results=results))


if __name__ == '__main__':
    run()
