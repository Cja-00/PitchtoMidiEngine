"""Private side-by-side player for the sealed Focus package and two Live 11 Sets.

Run from the project root. Default is a read-only preview. --install creates
only absent files under this user's VST3 and Music directories. --verify
compares all three installations and their Sets against the original bytes.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import zipfile

from v04 import live
from v06c import stage
import clarity_player as previous

PACKAGE = stage.OUT / 'v06-fix-package'
RECEIPT = stage.OUT / 'v06-release/candidate.json'
PIN = '279e61b7eb8127069c58c9c5fc6fa0d2aed763f225d5672ae8873a420a7bcd6f'
ARCHIVE = '49daa6f72ba6279a888d782707761649a9363e7e2aee8f6657af7ff358b6defb'
MODULE = '6ac64c1e2b6d9aa6afdedc650ffcb6fd7a6aa30a18889028d57dd34503780f1a'
PRIOR = '80d134526d122fc43b4c72d74ad53b10eb135957979ab517c7065f2925949ee7'
VST = Path.home() / 'AppData/Local/Programs/Common/VST3'
PROJECT = Path.home() / 'Music' / (stage.PRODUCT + ' Project')
NOTICES = ('Steinberg-LICENSE.txt', 'LLVM-LICENSE.txt',
           'COPYING.MinGW-w64-runtime.txt', 'COPYING.winpthreads.txt')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def payload():
    receipt = RECEIPT.read_bytes()
    need(sha(receipt) == PIN, 'Unexpected candidate receipt')
    records = json.loads(receipt)

    def verified(file):
        data = file.read_bytes()
        need(sha(data) == records[file.relative_to(stage.BASE.parent).as_posix()], str(file))
        return data

    record = json.loads(verified(PACKAGE / 'payload.json'))
    path = PACKAGE / 'PitchtoMidiEngine-0.6.0-Windows-x64.zip'
    need(record['archive'] == ARCHIVE == sha(verified(path)), 'Archive mismatch')
    need(record['version'] == '0.6.0' and record['product'] == 'PitchtoMidiEngine v0.6'
         and record['product'] == stage.PRODUCT, 'Not the expected private package')
    need(verified(PACKAGE / 'validated-module.sha256').strip().decode().lower() == MODULE,
         'Different validated module')
    names = [f'{stage.BUNDLE}/Contents/Resources/{n}' for n in NOTICES]
    names.append(stage.MODULE.as_posix())
    files = {}
    with zipfile.ZipFile(path) as archive:
        need(sorted(names) == sorted(archive.namelist()) == sorted(record['files']), 'Unexpected files')
        for name in names:
            data = archive.read(name)
            need(sha(data) == record['files'][name] and verified(PACKAGE / 'unpacked' / name) == data,
                 'Unverified file ' + name)
            files[VST / name] = data
    need(sha(files[VST / stage.MODULE]) == MODULE, 'Different module')
    return files


def convert(source):
    xml = gzip.decompress(source).decode('utf8')
    before = live.original.fields(stage.prior.IDENTITY)
    after = live.original.fields(stage.IDENTITY)
    changes = []
    for i, (a, b) in enumerate(zip(before, after, strict=True)):
        changes.append((f'<Fields.{i} Value="{a}" />', f'<Fields.{i} Value="{b}" />', 2))

    def state(version):
        return struct.pack('<7i', version, 1, 0, 12, 10, 0, 0).hex().upper()

    changes.append((state(stage.prior.STATE), state(stage.STATE), 2))
    changes.append((stage.prior.PRODUCT + '" />', stage.PRODUCT + '" />', 4))
    output = xml
    for a, b, n in changes:
        output = live.original.exact(output, a, b, n)
    reverse = output
    for a, b, n in reversed(changes):
        reverse = live.original.exact(reverse, b, a, n)
    need(xml == reverse and stage.prior.PRODUCT not in output and stage.PRODUCT in output, 'Unrelated XML change')
    result = gzip.compress(output.encode('utf8'), mtime=0)
    need(live.processor(source) == live.processor(result), 'Changed Surge state')
    return result


def plan():
    originals = previous.plan()
    previous.check(originals, True)
    need(sha(originals[VST / stage.prior.MODULE]) == PRIOR, 'Different v0.5 module')
    files = payload()
    sets = {p: data for p, data in originals.items() if p.suffix == '.als'}
    need(len(sets) == 2, 'Missing v0.5 sets')
    for old, source in sets.items():
        name = old.name.replace(stage.prior.PRODUCT, stage.PRODUCT)
        files[PROJECT / name] = convert(source)
    return files


def check(files, require_all):
    for path, data in files.items():
        base = VST if path.is_relative_to(VST) else PROJECT.parent
        need(path.resolve().is_relative_to(base.resolve()) and not path.is_symlink(), str(path))
        if require_all or path.exists():
            need(path.read_bytes() == data, 'Refusing to replace ' + str(path))
    if require_all:
        need((PROJECT / 'Ableton Project Info').is_dir(), 'No Live project directory')
        installed = {p for p in (VST / stage.BUNDLE).rglob('*') if p.is_file()}
        need(installed == {p for p in files if p.is_relative_to(VST)}, 'Unexpected bundle contents')


def install(files):
    check(files, False)
    for root in (VST / stage.BUNDLE, PROJECT):
        if root.exists():
            need(root.resolve() == root and all(p.exists() for p in files if p.is_relative_to(root)),
                 'Existing partial installation ' + str(root))
    for path, data in files.items():
        if path.exists():
            continue
        if path.parent == PROJECT:
            (PROJECT / 'Ableton Project Info').mkdir(parents=True, exist_ok=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as out:
            out.write(data)
        need(path.read_bytes() == data, 'Copy failed ' + str(path))
    check(files, True)


def check_midi():
    """Unpaced, existing development material only. No playback device or Live files."""
    import sys
    sys.path.insert(0, str(stage.BASE.parent / 'bench'))
    from v05_buffers import check as run
    from v06_eval import PREVIOUS, RATE, source
    OUT = RECEIPT.parent

    device = VST / stage.MODULE
    host = OUT / 'PlayerBuffers/wide-Focus.exe'
    pin = RECEIPT.read_bytes()
    need(sha(pin) == PIN, 'Different receipt')
    entries = json.loads(pin)
    need(sha(host.read_bytes()) == entries[host.resolve().relative_to(stage.BASE.parent).as_posix()],
         'Changed isolated host')
    earlier = json.loads((PREVIOUS / 'candidate.json').read_bytes())
    need(sha((PREVIOUS / 'candidate.json').read_bytes()) == entries['bench-out/v05-candidate-evidence/candidate.json'],
         'Different v0.5 candidate')
    for card in ('P01', 'P03', 'P04', 'P02', 'P05', 'N01', 'N02', 'N06', 'Z01'):
        _, audio, frozen = source(card)
        pcm = audio.astype('<f4', copy=False).tobytes()
        for mode, base in ((0, OUT), (1, PREVIOUS)):
            def checked(path):
                key = path.resolve().relative_to(stage.BASE.parent).as_posix()
                data = path.read_bytes()
                need(sha(data) == (earlier if mode else entries)[key], 'Reference changed ' + key)
                return data

            # Compare with the sealed direct event list of the actual earlier
            # device or this release. Account for one sample of availability.
            folder = base / 'PlayerTakes/None'
            score = json.loads(checked(folder / (card + '-0.json')))
            raw = gzip.decompress(checked(folder / (card + '-0.events.gz')))
            need(sha(raw) == score['eventHash'] and score['reference'] == frozen['reference'],
                 'Different replay')
            wire = [[u + 1, k, ch, a, b, c if k != 2 else -1]
                    for u, k, ch, a, b, c in json.loads(raw) if u + 1 < len(audio)]
            if card in ('P01', 'P03', 'P04', 'P02', 'P05'):
                folder = base / 'ShippingWire'
                manifest = json.loads(checked(folder / 'run.json'))
                row, = [r for r in manifest['rows'] if r['card'] == card and r['rate'] == RATE]
                data = checked(folder / f'{card}-{RATE}.json.gz')
                need(sha(data) == row['target'] and sha(pcm) == row['input']
                     and frozen['reference'] == row['reference']
                     and wire == json.loads(gzip.decompress(data)), 'Different MIDI reference')
            result = run(host, device, len(audio), pcm, RATE, mode, 480, wire)
            print(card, 'Clarity' if mode else 'Focus', result['events'], 'events matched')


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group()
    group.add_argument('--install', action='store_true')
    group.add_argument('--verify', action='store_true')
    group.add_argument('--check-midi', action='store_true')
    args = ap.parse_args()
    files = plan()
    if args.install:
        install(files)
        need(files == plan(), 'Originals changed')
    verify = args.verify or args.install or args.check_midi
    check(files, verify)
    if args.check_midi:
        check_midi()
    print('Verified' if verify else 'Preview')
    for path, data in files.items():
        if path.suffix in ('.vst3', '.als'):
            print(path, sha(data))
            if path.suffix == '.als':
                print('Surge', sha(live.processor(data)))


if __name__ == '__main__':
    main()
