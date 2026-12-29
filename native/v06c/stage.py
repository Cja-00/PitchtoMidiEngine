"""Continuity correction over the sealed Focus sources, without changing that build.

Only the public release decision while a voice is still jointly tracked
may differ. No gain, onset, rate, delay, voicing or threshold adjustment.
"""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from native.v06 import stage as experiment

OUT = experiment.OUT
BASE = experiment.BASE
ORIGINAL = 'v06-focus'
PRODUCT = experiment.PRODUCT
VERSION = experiment.VERSION
MODULE = experiment.MODULE
BUNDLE = experiment.BUNDLE
IDENTITY = experiment.IDENTITY
STATE = experiment.STATE
replace = experiment.replace
sha = experiment.sha
prior = experiment.prior
NAME = 'dyad.hpp'
OLD = """        if(!low || s.energy<o.threshold*.55)return false;"""
NEW = """        // A current joint waveform fit still owns both public voices.
        // The partial tracker helps when that fit is lost. It cannot
        // terminate a linked voice just because shared partials cancel.
        if(!low || v.link || s.energy<o.threshold*.55)return false;"""


def stage(build, check=False):
    if not re.fullmatch(r'v06-fix(-repeat)?', build):
        raise ValueError('Use one of the two fresh build paths')
    baseline = experiment.stage(ORIGINAL, check=True)
    manifest = json.loads((OUT/'v06/selection.json').read_bytes())
    if (manifest['artifacts']['files'][f'bench-out/{ORIGINAL}/sources.json'] !=
            sha((OUT/ORIGINAL/'sources.json').read_bytes())):
        raise ValueError('Expected the original sealed Focus build')
    root = OUT/build
    if not root.resolve().is_relative_to(OUT.resolve()):
        raise ValueError('Unexpected build directory')
    dest = root/'src'
    if not check:
        dest.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, expected in baseline['generated'].items():
        data = (OUT/ORIGINAL/'src'/name).read_bytes()
        if sha(data) != expected:
            raise ValueError('Changed file ' + name)
        if name == NAME:
            data = replace(data.decode('utf8'), OLD, NEW).encode('utf8')
        path = dest/name
        if not path.exists() and not check:
            path.write_bytes(data)
        if path.read_bytes() != data:
            raise ValueError('Unexpected prior output ' + name)
        files[name] = sha(data)
    if [k for k, v in files.items() if v != baseline['generated'][k]] != [NAME]:
        raise ValueError('Unexpected diff')
    report = dict(baseline, generated=files)
    receipt = root/'sources.json'
    if not check and not receipt.exists():
        receipt.write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    if json.loads(receipt.read_bytes()) != report:
        raise ValueError('Manifest changed')
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('build')
    print('Verified one correction across', len(stage(ap.parse_args().build)['generated']), 'files')
