"""Read-only check of the private v0.5 candidate, its controls and evidence.

The first --freeze writes a create-only receipt under ignored bench output.
Do not update it in place after an experiment. No installation or Live writes.
Run from the repository root.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys
import zipfile

from v05_eval import ARTICULATE, BUILD, CONTROL, FAST, OUT, PREVIOUS, read, sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from native.v05.stage import MODULE


BASE = OUT.parent
OLD_BUILD = BASE / 'v04-articulate'
PACKAGE = BASE / 'v05-candidate-package'
RECEIPT = OUT / 'candidate.json'
PRIOR = '8a2e67e0d2021d8050ac478465dd3750352103049fed64014242319bf1f9c3af'
MODULE_HASH = '80d134526d122fc43b4c72d74ad53b10eb135957979ab517c7065f2925949ee7'
REPLAY_HASH = '60418904f726cf61544e7447b05e1430b8ea3845dcc689afc2683cd62b5bf93e'
ARCHIVE_HASH = '96e97871a41ba0c7aa90d2178b078454f0ac42b94acc4c011bcb1833374a0ec9'
# Counts include both arms wherever paired. Retained trace sets are sampled
# in the large factorial experiments. All scored rows stay in the manifests.
TRIALS = {
    'PlayerTakes': 18, 'PlayerOffsets': 42, 'PlayerLiveAlign': 60,
    'Protected': 56, 'ChordEntry': 368, 'PlayerInitial': 4, 'PlayerContacts': 40,
    'PlayerJoined': 96, 'PlayerSpacing': 256, 'PlayerDynamics': 2,
    'PlayerVaried': 24, 'PlayerLevels': 72, 'PlayerBalance': 48,
    'PlayerFrets': 32, 'PlayerChanges': 32, 'PlayerBoundary': 44,
    'PlayerFronts': 1372, 'PlayerHeld': 192, 'PlayerStops': 360,
    'PlayerPairs': 120, 'PlayerIntervals': 432, 'PlayerDifferent': 720,
    'PlayerExtension': 840, 'PlayerReturns': 320, 'PlayerMotion': 384,
    'PlayerCutMotion': 1440, 'PlayerNearMotion': 384, 'PlayerNearCutMotion': 2304,
    'PlayerDamping': 1280, 'PlayerVarDamping': 1024,
    'PlayerSwaps': 1872, 'PlayerLateSwaps': 2808,
    'PlayerTexture': 504, 'PlayerVarTexture': 504,
    'PlayerCut0Texture': 504, 'PlayerCut145Texture': 504,
    'PlayerLayers': 504, 'PlayerPlayedLayers': 816,
    'PlayerSubLayers': 576, 'Player117SubLayers': 576, 'Player226SubLayers': 576,
    'Player293SubLayers': 576, 'PlayerChordMotion': 756, 'PlayerHandoff': 864,
    'PlayerKeepHandoff': 576, 'PlayerOverHandoff': 192,
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


class Receipt:
    def __init__(self):
        self.files = {}

    def capture(self, path, expected=None):
        name = path.as_posix()
        value = sha(path)
        require(expected is None or value == expected, 'Different digest for ' + name)
        require(self.files.setdefault(name, value) == value, 'Changed while reading ' + name)
        return value

    def manifest(self, path, expected=None):
        self.capture(path, expected)
        return read(path)

    def tree(self, root):
        for path in sorted(root.rglob('*')):
            if path.is_file() and path.as_posix() not in self.files:
                self.capture(path)

    def completed(self, root, leaf='run.json'):
        entry = self.manifest(root / leaf)
        require(entry.get('end'), 'Unfinished ' + root.name)
        return entry

    def builds(self):
        old = self.manifest(PREVIOUS / 'release.json', PRIOR)
        self.control = self.capture(OLD_BUILD / 'replay-native.exe', old['v04-articulate/replay-native.exe'])
        for folder in ('native/v05', 'bench'):
            for p in sorted(Path(folder).glob('*v05*' if folder == 'bench' else '*')):
                if p.is_file():
                    self.capture(p)
        stage = self.manifest(BUILD / 'sources.json')
        require(stage['version'] == '0.5.0', 'Stage version')
        self.host = self.capture(BUILD / 'host-test.exe')
        self.receiver = self.capture(BUILD / 'receiver-test.exe')
        payload = self.manifest(PACKAGE / 'payload.json')
        require(payload['version'] == '0.5.0' and payload['archive'] == ARCHIVE_HASH, 'Package version')
        for suffix in ('', '-repeat'):
            build = BASE / (BUILD.name + suffix)
            package = BASE / (PACKAGE.name + suffix)
            require(stage == self.manifest(build / 'sources.json'), 'Different staging')
            for name, digest in stage['generated'].items():
                self.capture(build / 'src' / name, digest)
            self.capture(build / MODULE, MODULE_HASH)
            self.capture(build / 'replay-native.exe', REPLAY_HASH)
            self.capture(build / 'host-test.exe', self.host)
            self.capture(build / 'receiver-test.exe', self.receiver)
            for leaf in ['hold-test.exe', 'phase6-test.exe']:
                self.capture(build / leaf, self.capture(BUILD / leaf))
            require(payload == self.manifest(package / 'payload.json'), 'Different package')
            archive = package / 'PitchtoMidiEngine-0.5.0-Windows-x64.zip'
            self.capture(archive, ARCHIVE_HASH)
            with zipfile.ZipFile(archive) as files:
                require(files.testzip() is None and len(files.namelist()) == len(payload['files']) == 5,
                        'Unexpected package contents')
                for name, digest in payload['files'].items():
                    path = package / 'unpacked' / name
                    require(path.read_bytes() == files.read(name), 'Extraction changed ' + name)
                    self.capture(path, digest)
            self.capture(package / 'unpacked' / MODULE, MODULE_HASH)
            marker = package / 'validated-module.sha256'
            log = package / 'validation.log'
            tests = build / 'Testing/Temporary/LastTest.log'
            for p in (marker, log, tests):
                self.capture(p)
            check = log.read_text(encoding='utf8')
            require(marker.read_text().strip().lower() == MODULE_HASH and
                    'Strictness level: 10' in check and '\nSUCCESS' in check and
                    tests.read_text().count('Test Passed.') == 2, 'Validation incomplete ' + suffix)

    def trial(self, name):
        folder = OUT / name
        run = self.completed(folder)
        rows, = [run[k] for k in ('results', 'rows', 'trials', 'runs', 'comparisons') if k in run]
        require(run['binary'] == REPLAY_HASH and len(rows) == TRIALS[name], 'Trial mismatch ' + name)
        if 'control' in run:
            require(run['control'] == self.control, 'Control mismatch ' + name)
        if name in ('PlayerTakes', 'PlayerLiveAlign', 'PlayerOffsets'):
            for key, data in rows.items():
                for ext, field in [('.json', 'sha'), ('.events.gz', 'compressed'), ('.log', 'log')]:
                    self.capture(folder / (key + ext), data[field])
        elif 'traces' in run:
            for key, trace in run['traces'].items():
                self.capture(folder / key, trace)
            require(all(not row['trace'] or row['trace'] in run['traces'] for row in rows),
                    'Broken trace link ' + name)
        else:
            # Packet names vary by test. The manifest carries one digest per saved packet.
            listed = set()
            for row in (rows.values() if isinstance(rows, dict) else rows):
                for key in ('trace', 'sha', 'packet', 'hash'):
                    if key in row and isinstance(row[key], str):
                        listed.add(row[key])
            if name not in ('PlayerInitial', 'PlayerDynamics', 'ChordEntry'):
                found = {self.capture(p) for p in folder.glob('*.json.gz')}
                require(listed == found and found, 'Missing or changed packets ' + name)
        if name == 'PlayerTakes':
            old = read(PREVIOUS / 'PlayerTakes/run.json')
            for card in FAST + CONTROL:
                require(rows[f'{ARTICULATE}/{card}-0']['raw'] == old['results'][f'None/{card}-0']['raw'],
                        'Reverted arm differs ' + card)
        if name == 'Protected':
            for item in rows:
                require(item['tp'] == item['n'] and not any(item[k] for k in ('open', 'fp', 'early', 'late'))
                        and (item['card'] != 'P02' or item['chords'] == 6), item['tag'])
        if name == 'ChordEntry':
            require(all(r['matched'] for r in rows), 'Chord entry changed')

    def cases(self):
        layout = self.manifest(OUT / 'FinalLayout/report.json')
        for key in ('engine', 'plugin'):
            item = layout[key]
            require(item['same'] and item['reference'] == item['observed'] and item['frames'],
                    'Different layout ' + key)
        for rate in (48000, 44100):
            for label, count, failures in [('solo', 77, 15), ('dispersion', 4, 0), ('pairs', 16, 0)]:
                path = BUILD / f'{label}-{rate}.csv'
                self.capture(path)
                with path.open(encoding='ascii', newline='') as stream:
                    rows = list(csv.DictReader(stream))
                require(len(rows) == count and sum(int(r['failed']) for r in rows) == failures
                        and not any(int(r['open']) for r in rows), path.name)
        grid = self.manifest(BASE / 'v05-final-grid/grid.json')
        require(grid['files'] == [MODULE_HASH, self.host, REPLAY_HASH] and len(grid['rows']) == 292,
                'Different native grid')
        rx = self.manifest(BASE / 'v05-final-receiver/receiver.json')
        expected = Counter({(0, 12, True): 8, (1, 8, False): 8, (2, 8, False): 8, (3, 7, False): 8})
        require(rx['sender'] == MODULE_HASH and rx['host'] == self.receiver and
                Counter((r['mode'], r['matches'], r['ok']) for r in rx['rows']) == expected, 'Receiver drift')
        self.tree(BASE / 'v05-final-receiver')
        keys = []
        for label, binary in [('articulate', self.control), ('final', REPLAY_HASH)]:
            path = BASE / ('v05-scr-' + label) / 'screen.json'
            record = self.manifest(path)
            require(record['build'] == binary and len(record['rows']) == 5685, 'Different screen ' + label)
            keys.append([(r['set'], r['rate'], r['id'], r['tap']) for r in record['rows']])
            ends = self.manifest(BASE / ('v05-ends-' + label) / 'tails.json')
            require(ends['build'] == binary and ends['screen'] == sha(path) and
                    ends['script'] == sha(Path('bench/v05_tails.mjs')) and len(ends['rows']) == 181 and
                    all(r['after'] == r['latePicks'] == 0 for r in ends['rows']), 'Tail check ' + label)
        require(keys[0] == keys[1], 'Unpaired inputs')

    def transport(self):
        folder = OUT / 'ShippingWire'
        wire = self.completed(folder)
        require(wire['files']['plugin'] == MODULE_HASH and wire['files']['direct'] == REPLAY_HASH
                and wire['files']['host'] == self.host and len(wire['rows']) == 10 and
                sum(len(r['cases']) + len(r['prefixes']) for r in wire['rows']) == 140, 'Small blocks')
        for r in wire['rows']:
            self.capture(folder / f"{r['card']}-{r['rate']}.json.gz", r['target'])
        wide = self.completed(OUT / 'PlayerBuffers')
        require(wide['manifests'] == {arm: sha(root / 'ShippingWire/run.json')
                                       for arm, root in [('Articulate', PREVIOUS), ('Clarity', OUT)]}
                and len(wide['rows']) == 20 and sum(len(r['checks']) for r in wide['rows']) == 110,
                'Wide blocks')
        self.tree(OUT / 'PlayerBuffers')
        tail = self.completed(OUT / 'PlayerLast')
        require(tail['script'] == sha(Path('bench/v05_last.py')) and tail['silence'] == 48000
                and [(r['name'], r['width']) for r in tail['trials']] ==
                [(m, w) for m in ('Articulate', 'Clarity') for w in (64, 480)],
                'Incomplete final mute check')
        for row in tail['trials']:
            base = OUT if row['name'] == 'Clarity' else PREVIOUS
            require(row['module'] == read(base / 'ShippingClock/run.json')['module']
                    and row['reference'] == sha(base / 'ShippingClock/first-score/N06.json')
                    and 0 <= row['samples'] < tail['silence'], 'Changed mute reference')
        for name, count in [('PlayerAlignSound', 12), ('ShippingSound', 30)]:
            root = OUT / name
            rx = self.completed(root, 'report.json')
            require(rx['files'][MODULE.name] == MODULE_HASH and len(rx['rows']) == count,
                    'Wrong synth trial ' + name)
            self.tree(root)

    def timing(self):
        folder = OUT / 'ShippingClock'
        clock = self.completed(folder)
        require(clock['module'] == MODULE_HASH and clock['replay'] == sha(OUT / 'PlayerTakes/run.json')
                and set(clock['results']) == {'first', 'repeat'}, 'Unexpected timing source')
        for trial, labels in [('first', FAST + CONTROL), ('repeat', FAST)]:
            entry = clock['results'][trial]
            run = self.manifest(folder / trial / 'run.json', entry['manifest'])
            require(run['binary'] == MODULE_HASH and run['end'] and run['pace'] and run['width'] == 64
                    and run['rate'] == 48000 and set(run['cards']) == set(entry['files']) == set(labels),
                    'Incomplete scheduled pass ' + trial)
            for card, data in run['cards'].items():
                for ext, field in [('.clock', 'timing'), ('.csv', 'events'), ('.txt', 'log')]:
                    self.capture(folder / trial / (card + ext), data[field])
                self.capture(folder / (trial + '-score') / (card + '.json'), entry['files'][card])
        self.tree(folder)
        costs = [('v05-paced', 1), ('v05-alone', 12)] + [('v05-shuffle' + s, 1) for s in '123']
        wire = {}
        for label, count in costs:
            folder = BASE / label
            run = self.completed(folder)
            require(run['versions']['plugin'] == MODULE_HASH and len(run['records']) == count, label)
            for name, digest in run['records'].items():
                row = self.manifest(folder / (name + '.json'), digest)
                self.capture(folder / (name + '.bin'), row['traceHash'])
                stream = row['events'], row['wire']
                require(wire.setdefault(row['rate'], stream) == stream, 'Different load events ' + name)
                if label.startswith('v05-shuffle'):
                    require(name == '44100_-1_30_010', 'Different shuffled schedule')
            self.tree(folder)

        folder = OUT / 'PlayerClock480'
        wide = self.completed(folder)
        require(wide['width'] == 480 and wide['script'] == sha(Path('bench/v05_paced.py')) and
                wide['modules'] == {'Articulate': read(PREVIOUS / 'release.json')['installed'],
                                    'Clarity': MODULE_HASH} and
                list(wide['results']) == ['Articulate1', 'Clarity1', 'Clarity2', 'Articulate2'],
                'Different 480-frame run')
        self.capture(folder / 'clock-480.exe', wide['host'])
        for name, entry in wide['results'].items():
            run = self.manifest(folder / name / 'run.json', entry['manifest'])
            require(run['host'] == wide['host'] and run['binary'] == wide['modules'][name[:-1]]
                    and run['rate'] == 48000 and run['width'] == 480 and run['pace'] and run['end']
                    and set(run['cards']) == set(entry['files']) == set(FAST), name)
            for card, data in run['cards'].items():
                for ext, field in [('.clock', 'timing'), ('.csv', 'events'), ('.txt', 'log')]:
                    self.capture(folder / name / (card + ext), data[field])
                self.capture(folder / (name + '-score') / (card + '.json'), entry['files'][card])
        self.tree(folder)

    def pages(self):
        root = BASE / 'v05-review'
        review = self.manifest(root / 'audit.json')
        self.capture(root / 'index.html', review['page'])
        require(len(review['summary']) == 10 and review['script'] == sha(Path('bench/v05_review.py'))
                and review['clocks'] == sha(Path('bench/v05-clocks.html'))
                and review['template'] == sha(Path('bench/v04-review.html'))
                and review['checker'] == sha(Path('bench/v04-check-review.mjs'))
                and review['sources'] == {'run.json':sha(OUT / 'PlayerTakes/run.json'),
                                          'Articulate':sha(PREVIOUS / 'ShippingClock/run.json'),
                                          'Clarity':sha(OUT / 'ShippingClock/run.json'),
                                          'wide':sha(OUT / 'PlayerClock480/run.json')},
                'Pick review changed')
        self.tree(root)
        root = BASE / 'v05-audition'
        listen = self.manifest(root / 'audit/audit.json')
        self.capture(root / 'index.html', listen['index'])
        require(len(listen['trials']) == 6 and listen['script'] == sha(Path('bench/v05_listen.py'))
                and listen['template'] == sha(Path('bench/phase6-listen.html')), 'Audition changed')
        for i, row in enumerate(listen['trials'], 1):
            require(set(row['hashes']) == set('RABCD'), 'Missing arm')
            for letter, digest in row['hashes'].items():
                self.capture(root / f'{i}-{letter}.wav', digest)
        self.tree(root)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze', action='store_true')
    args = parser.parse_args()
    check = Receipt()
    check.builds()
    for name in TRIALS:
        check.trial(name)
    check.cases()
    check.transport()
    check.timing()
    check.pages()
    if args.freeze:
        with RECEIPT.open('x', encoding='utf8') as dest:
            json.dump(check.files, dest, sort_keys=True, indent=2)
            dest.write('\n')
    require(check.files == read(RECEIPT), 'Changes since candidate freeze')
    print('Verified', len(check.files), 'candidate digests, receipt', sha(RECEIPT))


if __name__ == '__main__':
    main()
