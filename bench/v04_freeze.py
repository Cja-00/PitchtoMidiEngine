"""Pin the tested private v0.4 release before experimenting with its successor.

Read-only by default. Record digests only, never samples, patches or MIDI.
A change in the user's saved player should be investigated, never reverted.
"""
import argparse
import csv
import io
import json
from pathlib import Path
import zipfile

from v04_clock import INSTALL, MODULE, checked_module
from v04_eval import BUILD, CONTROL, FAST, OUT, read, sha
from v04_sound import live

PACKAGE = OUT.parent / 'v04-package'
RECEIPT = OUT / 'release.json'
BINARY = '15b519ff29043c351bf824a4a74883ac831b84afbd4a08937fb2e5c5127481c5'
ZIP = '8f98e813fec4b2c1943ef748db778fc447a654b6a3045bbea0f5110817d4d37a'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def release():
    result = {}

    def capture(path, key=None, expected=None):
        name = key or path.relative_to(OUT.parent).as_posix()
        value = sha(path)
        require(expected is None or value == expected, f'Changed {name}')
        result[name] = value
        return value

    def manifest(path):
        capture(path)
        return read(path)

    require(checked_module() == BINARY, 'Wrong release')
    module = capture(INSTALL / MODULE, 'installed', BINARY)
    binary = capture(BUILD / 'replay-native.exe')
    host = capture(BUILD / 'host-test.exe')
    receiver = capture(BUILD / 'receiver-test.exe')
    payload = manifest(PACKAGE / 'payload.json')
    require(payload['version'] == '0.4.0' and payload['archive'] == ZIP, 'Wrong package')
    archive = PACKAGE / 'PitchtoMidiEngine-0.4.0-Windows-x64.zip'
    capture(archive, expected=ZIP)
    capture(PACKAGE.with_name('v04-package-repeat') / archive.name, expected=ZIP)
    capture(BUILD.with_name('v04-articulate-repeat') / MODULE, expected=module)
    with zipfile.ZipFile(archive) as files:
        require(files.testzip() is None and len(files.namelist()) == len(payload['files']) == 5,
                'Unexpected package contents')
        for name, digest in payload['files'].items():
            require(name in files.namelist() and (INSTALL / name).read_bytes() == files.read(name), name)
            capture(INSTALL / name, name, digest)
    stage = manifest(BUILD / 'sources.json')
    require(stage == manifest(BUILD.with_name('v04-articulate-repeat') / 'sources.json'), 'Sources differ')
    for name, digest in stage['generated'].items():
        capture(BUILD / 'src' / name, expected=digest)
    for path in sorted(Path('native/v04').iterdir()):
        if path.is_file() and path.suffix in {'.ps1', '.py', '.hpp'}:
            capture(path, path.as_posix())
    for path in sorted(Path('bench').glob('*v04*')):
        if path.is_file():
            capture(path, path.as_posix())
    players, _ = live.sets()
    for name, body in players.items():
        path = live.PROJECT / name
        require(path.read_bytes() == body, f'Player changed: {name}')
        capture(path, 'project/' + name)

    def completed(name, leaf='run.json'):
        entry = manifest(OUT / name / leaf)
        require(entry.get('end'), f'Unfinished {name}')
        if 'binary' in entry:
            require(entry['binary'] == binary, f'Wrong replay in {name}')
        return entry

    whole = completed('PlayerTakes')
    for card in FAST + CONTROL:
        for flag in (127, None):
            key = f'{flag}/{card}-0'
            data = whole['results'][key]
            for extension, digest in [('.json', 'sha'), ('.events.gz', 'compressed'), ('.log', 'log')]:
                capture(OUT / 'PlayerTakes' / (key + extension), expected=data[digest])
    for name in ['PlayerOffsets', 'PlayerInitial', 'PlayerContacts', 'PlayerJoined',
                 'PlayerSpacing', 'PlayerVaried', 'PlayerDynamics', 'PlayerLevels', 'PlayerLiveAlign']:
        completed(name)
    hold = completed('Protected')
    require(len(hold['rows']) == 56, 'Partial protection check')
    for r in hold['rows']:
        capture(OUT / 'Protected' / (r['tag'] + '.json.gz'), expected=r['trace'])
        if r['flags'] is None:
            require(r['tp'] == r['n'] and not any(r[k] for k in ('open', 'fp', 'early', 'late')) and
                    (r['card'] != 'P02' or r['chords'] == 6), r['tag'])
    entries = completed('ChordEntry')['trials']
    require(len(entries) == 368 and all(r['matched'] for r in entries), 'Chord entry changed')
    for rate in (48000, 44100):
        for fixture, count, failures in [('solo', 77, 15), ('dispersion', 4, 0), ('pairs', 16, 0)]:
            path = BUILD / f'{fixture}-{rate}.csv'
            capture(path)
            rows = list(csv.DictReader(io.StringIO(path.read_text(encoding='ascii'))))
            require(len(rows) == count and sum(int(r['failed']) for r in rows) == failures and
                    not any(int(r['open']) for r in rows), path.name)
    grid = manifest(OUT.parent / 'v04-confirm-grid/grid.json')
    require(grid['files'] == [module, host, binary] and len(grid['rows']) == 292, 'Grid drift')
    recv = manifest(OUT.parent / 'v04-confirm-receiver/receiver.json')
    good = [r for r in recv['rows'] if r['mode'] == 0]
    require(recv['sender'] == module and recv['host'] == receiver and
            len(good) == 8 and all(r['ok'] and r['matches'] == 12 for r in good), 'Receiver drift')
    wire = completed('ShippingWire')
    require(wire['files']['plugin'] == module and wire['files']['direct'] == binary and
            sum(len(r['cases']) + len(r['prefixes']) for r in wire['rows']) == 140, 'Wire drift')
    sound = completed('ShippingSound', 'report.json')
    require(sound['files'][MODULE.name] == module and len(sound['rows']) == 30, 'Sound drift')
    align = completed('PlayerAlignSound', 'report.json')
    require(align['files'][MODULE.name] == module and len(align['rows']) == 12, 'Alignment drift')
    daw = completed('ShippingLive', 'report.json')['results']['v0.4']
    require(daw['probe']['sound']['passed'] == 12 and
            any(v['exact'] == v['sender'] == daw['recording']['notes'] for v in daw['replay']['trials'].values()),
            'Live recording differs from sender')
    clock = completed('ShippingClock')
    require(clock['module'] == module and set(clock['results']) == {'first', 'repeat'}, 'Clock drift')
    for trial, data in clock['results'].items():
        capture(OUT / 'ShippingClock' / trial / 'run.json', expected=data['manifest'])
        for name, digest in data['files'].items():
            capture(OUT / 'ShippingClock' / (trial + '-score') / (name + '.json'), expected=digest)
    capture(OUT.parent / 'v04-review/index.html')
    capture(OUT.parent / 'v04-audition/index.html')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze', action='store_true')
    args = parser.parse_args()
    checked = release()
    if args.freeze:
        with RECEIPT.open('x', encoding='utf8') as target:
            json.dump(checked, target, indent=2, sort_keys=True)
            target.write('\n')
    require(checked == read(RECEIPT), 'Changes since v0.4 trial freeze')
    print('Verified', len(checked), 'private release digests, receipt', sha(RECEIPT))


if __name__ == '__main__':
    main()
