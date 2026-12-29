"""Exploratory lower-level points for the installed MG3 preset only.

Choose a finite grid before the additional observations. Keep all nine
development files at each setting and all earlier points. Use the already
recorded Clarity nominal number of extras as the descriptive budget.
No retuning the plugin, unblinding the reserved performances, interpolation
of note events, or claiming a global optimum from this one-dimensional scan.
"""
from pathlib import Path
import shutil

import numpy as np
from v06_compare import c, OUT, PAIR, need, frozen, source
from v06_awake import timed
from v06_levels import summarize

ROOT=OUT/'operating'
BUDGET=11
GRID=(-30,-36,-42,-48)


def run():
    original=c.read(PAIR/'plan.json')
    need(frozen()==original,'Changed nominal setup')
    prior=c.read(OUT/'level24/summary.json')['report']['mg3']['all']
    need(prior['fp']>BUDGET,'Already across budget')
    ROOT.mkdir()
    plan=dict(control=original,budget=BUDGET,levels=GRID,arm='mg3',
        stop='first at or below nominal total extras, or end of grid',
        start=c.stamp(),script=c.sha(Path(__file__)),protocol=c.sha(Path('bench/v06_levels.py')))
    c.write(ROOT/'plan.json',plan)
    results={}
    for db in GRID:
        dest=ROOT/str(-db)
        dest.mkdir()
        scale=np.float32(10**(db/20))
        def audio(k):
            return (source(k)[1].astype('<f4',copy=False)*scale).astype('<f4',copy=False)
        need(shutil.disk_usage('.').free>1100_000_000 and frozen()==original,'Disk space or device')
        inputs={k:c.digest(audio(k).tobytes()) for k in c.DEV}
        with timed():
            c.capture(dest/'mg3','mg3',c.DEV,audio,original['controls']['mg3'])
        _,report=summarize(dest/'mg3','mg3',inputs,dest)
        need(frozen()==original and c.sha(Path(__file__))==plan['script'] and
             c.sha(Path('bench/v06_levels.py'))==plan['protocol'],'Changed capture')
        results[str(db)]=dict(end=c.stamp(),scale=float(scale),inputs=inputs,report=report)
        c.write(dest/'summary.json',results[str(db)])
        if report['all']['fp']<=BUDGET:
            break
    c.write(ROOT/'summary.json',dict(done=c.stamp(),results=results))


if __name__=='__main__':
    run()
