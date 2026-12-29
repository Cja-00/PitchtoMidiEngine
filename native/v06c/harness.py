"""Use the pinned packaging, native checks and timing tools with the v0.6 identity.

Only private workspace paths are used. The v0.4 receipt includes the
source digests of the tools we are adapting, not just their outputs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from stage import BASE, HERE, OUT, replace

TOOLS = ('payload', 'check', 'storage', 'cost')


def adapted(name):
    if name not in TOOLS:
        raise ValueError('Unrecognised tool')
    path = BASE / 'v04' / (name + '.py')
    receipt = json.loads((OUT / 'v04-evidence/release.json').read_bytes())
    if hashlib.sha256(path.read_bytes()).hexdigest() != receipt['native/v04/' + path.name]:
        raise ValueError('Previously measured script changed')
    src = path.read_text(encoding='utf8').replace('v04-articulate', 'v06-fix').replace('v04-', 'v06-')
    if name == 'storage':
        src = replace(src, 'v06-evidence', 'v06-release')
    if name == 'payload':
        src = replace(src, 'PitchtoMidiEngine04 VERSION', 'PitchtoMidiEngine06 VERSION')
    if name == 'storage':
        src = replace(src, '"pitch::Articulate",', '"pitch::Articulate","pitch::Clarity","pitch::focus::Ownership","pitch::focus::Innovation","pitch::focus::NewSeries","pitch::focus::Dyad","pitch::focus::Restrike","pitch::focus::UpperCycle",')
    if name == 'cost':
        src = replace(src, 'v0.4 module', 'v0.6 module')
    return src.encode('utf8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tool', choices=TOOLS)
    ap.add_argument('options', nargs=argparse.REMAINDER)
    args = ap.parse_args()
    payload = adapted(args.tool)
    folder = OUT / 'v06-integration'
    folder.mkdir(exist_ok=True)
    module = folder / (args.tool + '-' + hashlib.sha256(payload).hexdigest()[:16] + '.py')
    if not module.exists():
        module.write_bytes(payload)
    if module.read_bytes() != payload:
        raise ValueError('Changed staged helper')
    env = dict(os.environ, PYTHONPATH=str(HERE))
    subprocess.run([sys.executable, '-B', '-u', str(module), *args.options], check=True, env=env)


if __name__ == '__main__':
    main()
