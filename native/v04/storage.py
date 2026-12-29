"""Reapply the unmodified Phase 6 layout checks to one staged Articulate build."""
import argparse
import hashlib
import json
import re
import subprocess
import sys

from stage import BASE, OUT, VERSION, replace


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build', default='v04-articulate')
    args = ap.parse_args()
    if not re.fullmatch('[a-zA-Z0-9]+', args.name) or not re.fullmatch('v04-[a-zA-Z0-9-]+', args.build):
        ap.error('Use a new local name and v04- build')
    build = OUT/args.build
    manifest = json.loads((build/'sources.json').read_text(encoding='utf8'))
    if manifest['version'] != VERSION:
        raise ValueError('Different staging version')
    for name, sha in manifest['generated'].items():
        if hashlib.sha256((build/'src'/name).read_bytes()).hexdigest() != sha:
            raise ValueError('Changed staged file '+name)
    source = (BASE/'p6_storage.py').read_text(encoding='utf8')
    source = replace(source, 'BUILD=ROOT/"bench-out/p6-native"', f'BUILD=ROOT/"bench-out/{args.build}"')
    source = replace(source, 'source=ROOT/"native"/', 'source=BUILD/"src"/')
    source = replace(source, 'dest=ROOT/"bench-out/p6"/', 'dest=ROOT/"bench-out/v04-evidence"/')
    source = replace(source, '"pitch::Poly",', '"pitch::Poly","pitch::Rapid","pitch::Strike","pitch::Articulate",')
    # Like the original tool, locate the project root one level above the parent.
    script = OUT/('v04-layout-'+args.name+'.py')
    with script.open('x', encoding='utf8') as f:
        f.write(source)
    subprocess.run([sys.executable, '-B', str(script), args.name], check=True)


if __name__ == '__main__':
    main()
