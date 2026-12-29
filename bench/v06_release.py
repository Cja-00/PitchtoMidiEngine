"""Replay the v0.6 continuity correction beside the sealed original.

The first experiment and the gain comparison keep their paths and remain
verifiable. Stage the same runners with a different binary and output
directory. Only one line of compiled behavior may differ (v06c/stage.py).
Run from the project root. No install or source overwrites.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from v06_eval import OUT as FIRST, sha
from v06_compare import need
from v06_freeze import verify as original
from native.v06c import stage

OUT = FIRST.parent/'v06-release'
TOOLS = OUT/'tools'
BUILD = FIRST.parent/'v06-fix'
REPEAT = FIRST.parent/'v06-fix-repeat'
REPLAY = '67cd0e1cc1c225e8c6b6db2e1f802fafeb64c5d92d67cf4673910fb530e48cc4'
MODULE = '6ac64c1e2b6d9aa6afdedc650ffcb6fd7a6aa30a18889028d57dd34503780f1a'
HERE = Path('bench')
PROTOCOL = ('eval','freeze','suite','host','screen','matrix','sustain','available',
            'entries','overtones','repick','strings','touch','challenge','long','sound_storage','summary')
TASKS = ('seal','verify','plan','screen','holds','matrix','long','summary')


def matched_builds():
    old = original()
    need(old['replay'] != REPLAY and old['module'] != MODULE, 'Expected corrected binaries')
    images = {}
    for build in (BUILD, REPEAT):
        stage.stage(build.name, check=True)
        for name in ('sources.json', stage.MODULE, 'host-test.exe','hold-test.exe','phase6-test.exe',
                     'replay-native.exe','receiver-test.exe'):
            v = sha(build/name)
            need(images.setdefault(str(name),v) == v, 'Non-repeating build ' + str(name))
    need(images[str(stage.MODULE)] == MODULE and images['replay-native.exe'] == REPLAY,
         'Changed correction')
    return images


def edit(text, old, new):
    need(old in text, 'Expected path in runner ' + old)
    return text.replace(old, new)


def adapt(name, text):
    if name == 'eval':
        text = edit(text, "OLDER.parent/'v06'", "OLDER.parent/'v06-release'")
        text = edit(text, "OUT.parent/'v06-focus'", "OUT.parent/'v06-fix'")
    elif name == 'freeze':
        text = edit(text, 'from native.v06 import stage', 'from native.v06c import stage')
        text = edit(text, 'BASE/"v06-repeat"', 'BASE/"v06-fix-repeat"')
        text = edit(text, '    return files,control',
             """    check(OUT.parent/'v06'/'selection.json')
    for p in sorted(Path('native/v06c').glob('*')):
        if p.is_file() and p.suffix in ('.py','.ps1'):
            check(p)
    for p in sorted((OUT/'tools').glob('*')):
        if p.is_file() and p.suffix in ('.py','.mjs'):
            check(p)
    check(Path('bench/v06_release.py'))
    return files,control""")
    elif name in ('suite','host'):
        text = edit(text, 'HERE=Path(__file__).resolve().parent',
                    'HERE=Path("bench").resolve()\nLOCAL=Path(__file__).resolve().parent')
        text = edit(text, 'paths=[HERE,HERE.parent]', 'paths=[LOCAL,HERE,HERE.parent]')
        if name=='host':
            text = edit(text, 'v06-focus-package', 'v06-fix-package')
        else:
            text = edit(text, '    return src.encode("utf8")',
                        '    return src.replace("v06-focus","v06-fix").encode("utf8")')
    elif name == 'matrix':
        text = edit(text, 'bench/v06_', TOOLS.as_posix()+'/v06_')
        text = edit(text, 'native/v06/harness.py', 'native/v06c/harness.py')
        text = edit(text, '--build v06-focus', '--build v06-fix')
    elif name == 'screen':
        text = edit(text, 'bench/v06_tails.mjs', (TOOLS/'v06_tails.mjs').as_posix())
        text = edit(text, 'v06-scr-', 'v06-fix-scr-')
        text = edit(text, 'v06-ends-', 'v06-fix-ends-')
    elif name == 'tails':
        text = edit(text, 'v06-scr-', 'v06-fix-scr-')
        text = edit(text, 'v06-focus', 'v06-fix')
        text = edit(text, "from './", "from '../../../bench/")
        text = edit(text, "import('../native/", "import('../../../native/")
    elif name == 'sustain':
        text = edit(text, 'from v06_compare import OUT, need',
                    'from v06_eval import OUT\nfrom v06_compare import need')
    elif name == 'available':
        # Durations and the 13 pairs are unchanged. Compare all input
        # keys and samples to the first pass, including both tracker modes.
        left = text.index('def confirm():')
        right = text.index("if __name__ == '__main__':", left)
        text = text[:left]+"""def confirm():
    def inputs(root):
        item = read(root/NAME/'run.json')
        need(item['end'] and len(item['rows']) == 416, 'Invalid comparison')
        return [(t['key'], t['rate'], t['flags'], t['pcm']) for t in item['rows']]
    need(inputs(OUT) == inputs(OUT.parent/'v06'), 'Changed P04 inputs')


"""+text[right:]
        text = edit(text, 'Verified all 240 original rows and 416 rows on the complete grid',
                    'Verified 416 original input hashes on the complete grid')
    elif name == 'summary':
        text = edit(text, 'from v06_receipt import REPLAY_HASH, pairs',
                    'from v06_receipt import pairs\nREPLAY_HASH = '+repr(REPLAY))
        text = edit(text, "read(OUT/'Baseline'", "read(OUT.parent/'v06'/'Baseline'")
    return text

def prepare():
    TOOLS.mkdir(parents=True, exist_ok=True)
    for name in (*PROTOCOL, 'tails'):
        path = HERE/('v06_'+name+('.mjs' if name=='tails' else '.py'))
        target = TOOLS/path.name
        raw = path.read_bytes()
        text = raw.decode('utf8')
        revised = adapt(name, text)
        data = revised.encode('utf8')
        if path.suffix == '.py':
            compile(revised, str(target), 'exec')
        if not target.exists():
            with target.open('xb') as f:
                f.write(data)
        need(target.read_bytes() == data, 'Changed runner ' + str(target))
    return TOOLS


def invoke(script, args):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('RAPID_', 'PITCH_', 'PME_'))}
    env.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1',
               PYTHONPATH=os.pathsep.join(str(f.resolve()) for f in (TOOLS, HERE, Path('.'))))
    subprocess.run([sys.executable, '-B', '-u', str(TOOLS/('v06_'+script+'.py')), *args],
                   env=env, check=True)


def holds(images):
    # This independent regression only uses the fixed native executable.
    # Both source manifests and both binaries have to agree first.
    import v06_screen
    v06_screen.OUT, v06_screen.BUILD = OUT, BUILD
    env = {k:v for k,v in os.environ.items() if not k.startswith(('PITCH_', 'RAPID_', 'PME_'))}
    v06_screen.hold({'files':{(BUILD/'hold-test.exe').as_posix():images['hold-test.exe']}},env)
    need(images == matched_builds(), 'Changed build during holds')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=(*TASKS,'prepare'))
    ap.add_argument('options', nargs=argparse.REMAINDER)
    args = ap.parse_args()
    images = matched_builds()
    prepare()
    if args.action == 'prepare':
        print('Identical corrected builds', MODULE, REPLAY, flush=True)
    elif args.action == 'holds':
        holds(images)
    elif args.action == 'screen':
        invoke('screen', ['screen'])
    elif args.action in ('seal','verify'):
        invoke('freeze', ['create' if args.action=='seal' else 'verify'])
    elif args.action == 'plan':
        invoke('matrix', ['--list', 'check', 'takes', 'rapid', 'experiments', 'strings', 'texture',
                          'chords','native','receiver','clock'])
    elif args.action in ('summary','matrix','long'):
        invoke(args.action, args.options)


if __name__ == '__main__':
    main()
