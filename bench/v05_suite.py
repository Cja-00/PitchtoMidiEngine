"""Run an unchanged v0.4 trial design with two v0.5 tracker settings.

Stage only the runner, in private output. Pin each input script to the
v0.4 receipt, and the adapted script to its own digest. There is no
install step. The receiver reads the v0.4 player's saved Surge state.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from v05_eval import ARTICULATE, BUILD, OUT, PREVIOUS, digest, read, sha

HERE = Path(__file__).resolve().parent
SUITES = ('initial', 'contacts', 'varied', 'entry', 'protect', 'spacing', 'levels',
          'clock', 'wire', 'sound', 'alignment', 'dynamics')
DEST = OUT.parent / 'v05-integration'


def adapt(suite):
    if suite not in SUITES:
        raise ValueError(suite)
    original = HERE / ('v04_' + suite + '.py')
    receipt = read(PREVIOUS / 'release.json')
    if sha(original) != receipt['bench/' + original.name]:
        raise ValueError(f'Changed v0.4 trial design {suite}')
    src = original.read_text(encoding='utf8')

    def replace(before, after, count=1):
        nonlocal src
        if src.count(before) != count:
            raise ValueError(f'{suite}: unexpected count of {before}')
        src = src.replace(before, after)

    replace('from v04_eval import', 'from v05_eval import', 2 if suite == 'contacts' else 1)
    if suite in ('initial', 'varied', 'entry', 'protect', 'alignment', 'dynamics'):
        src, n = re.subn(r'\bRAPID\b', 'ARTICULATE', src)
        if n != 2:
            raise ValueError('Changed fallback selector')
    if suite not in ('entry', 'varied', 'spacing', 'dynamics'):
        replace('v04-articulate', BUILD.name)
    if suite in ('contacts', 'protect', 'spacing', 'varied', 'sound'):
        replace('v04-', 'v05-', 2 if suite in ('protect', 'spacing') else 1)
    if suite in ('contacts', 'spacing', 'levels'):
        if suite == 'levels':
            replace('v03/Shipping/127', 'v04-evidence/PlayerTakes/None')
        replace('127', str(ARTICULATE), 2 if suite == 'levels' else 1)
    if suite in ('initial', 'levels'):
        # These two original runners hardcode the shipping binary. Permit
        # private trials with identical arguments, settings and comparisons.
        replace("ap.add_argument('name')", """ap.add_argument('name')
    ap.add_argument('--build',default='v05-candidate')""")
        replace("dest = folder(args.name)" if suite == 'initial' else "path=folder(args.name)",
                """import re
    if not re.fullmatch(r'v05-[A-Za-z0-9-]+',args.build):
        ap.error('Expected a private build')
    """ + ("dest = folder(args.name)" if suite == 'initial' else "path=folder(args.name)"))
        replace("OUT.parent/'v05-candidate/replay-native.exe'", "OUT.parent/args.build/'replay-native.exe'")
    if suite == 'dynamics':
        replace('v04_spacing.py', 'v05_suite.py spacing')
        replace('((1 << 24) - 1)', '((1 << 31) - 1)')
        replace("('rapid', 'unadjusted', 'articulate')",
                "('articulate', 'unadjusted', 'clarity')")
    if suite == 'clock':
        replace('from native.v04.stage import', 'from native.v05.stage import')
        replace("INSTALL=Path.home()/'AppData/Local/Programs/Common/VST3'",
                "INSTALL=OUT.parent/'v05-candidate-package/unpacked'")
        replace("package=OUT.parent/'v04-package'", "package=OUT.parent/'v05-candidate-package'")
        replace('Wrong installed version', 'Wrong candidate version')
        replace("'v04'", "'v05'", 3)
        replace('v04=', 'v05=', 2)
    if suite in ('wire', 'alignment'):
        replace('from v04_clock import', 'from v05_clock import')
        src = src.replace('installed', 'unpacked')
    if suite == 'sound':
        replace('from native.v04.stage import', 'from native.v05.stage import')
        replace('127 if which', f'{ARTICULATE} if which')
        replace('"Articulate":', '"Clarity":')
        replace('"Rapid":', '"Articulate":')
        replace('ap.add_argument("--install",action="store_true")', 'ap.set_defaults(install=False)')
    if suite == 'alignment':
        replace("'A', 'Articulate'", "'A', 'Clarity'")
        replace("'B', 'Rapid'", "'B', 'Articulate'")
    return src.encode('utf8')


def stage(suite):
    data = adapt(suite)
    directory = DEST / ('runner-' + digest(data)[:16])
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / ('v05_' + suite + '.py')
    if not path.exists():
        path.write_bytes(data)
    if path.read_bytes() != data:
        raise ValueError('Modified local runner')
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('suite', choices=SUITES)
    parser.add_argument('options', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    paths = [HERE, HERE.parent]
    if args.suite in ('wire', 'alignment'):
        paths.insert(0, stage('clock').parent)
    src = stage(args.suite)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
    subprocess.run([sys.executable, '-B', '-u', str(src), *args.options], env=env, check=True)


if __name__ == '__main__':
    main()
