"""Verify the experimental Focus package and its private benchmark evidence.

Use --freeze exactly once, after all scheduled tests. The default check
recalculates the receipt. No host, installation, recording or power changes.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from unittest.mock import patch
import sys

FIRST = Path('bench-out/v06')
FINAL = Path('bench-out/v06-release')
# Load only the separately generated runners for the second set of trials.
# Recheck against the selection before executing a staged module.
if __name__ == '__main__' and '--release' in sys.argv:
    import hashlib
    hashes = json.loads((FINAL/'selection.json').read_bytes())['artifacts']['files']
    for runner in (FINAL/'tools').glob('*.py'):
        if hashlib.sha256(runner.read_bytes()).hexdigest() != hashes[runner.as_posix()]:
            raise ValueError('Unknown release runner ' + str(runner))
    sys.path.insert(0, str((FINAL/'tools').resolve()))

import v05_freeze as protocol
from v05_freeze import TRIALS, require
from v06_compare import BINARY, PAIR, PIN, c
from v06_eval import (BUILD, CLARITY, CONTROL, FAST, OUT, PREVIOUS, digest, read, sha)
from v06_freeze import BASE, MODULE_HASH, verify
from v06_host import adapt
from v06_matrix import DEST, complete, plan
from native.v06.stage import MODULE

SECOND = OUT == FINAL
RECEIPT = OUT / ('candidate.json' if SECOND else 'experiment.json')
WHERE = OUT/'tools' if SECOND else Path('bench')
PREFIX = 'v06-fix-' if SECOND else 'v06-'
REPLAY_HASH = '67cd0e1cc1c225e8c6b6db2e1f802fafeb64c5d92d67cf4673910fb530e48cc4' if SECOND else '3d69474eb3ce6448f7b142fe347dd31ae8431e4aef8213f2a275ed04933ffb86'


def pairs(rows, count, label):
    """One per rate, condition and source sample stream in each arm."""
    def cases(flag):
        return Counter((t['rate'], t['pcm']) for t in rows if t['flags'] == flag)
    require(len(rows) == count * 2 and cases(CLARITY) == cases(None)
            and sum(cases(None).values()) == count, 'Unpaired ' + label)


class Receipt(protocol.Receipt):
    def setup(self):
        s = verify()
        require(s['module'] == MODULE_HASH and s['replay'] == REPLAY_HASH, 'Selection changed')
        self.control = s['control']
        self.files.update(s['files'])
        self.capture(OUT / 'selection.json')
        self.capture(PREVIOUS / 'candidate.json', PIN)
        self.host = self.capture(BUILD / 'host-test.exe')
        self.receiver = self.capture(BUILD / 'receiver-test.exe')
        for p in sorted(Path('bench').glob('v06_*')):
            if p.is_file():
                self.capture(p)
        for p in ('bench/v05_freeze.py', 'bench/v05_summary.py', 'native/screen.mjs',
                  'bench/focus_audit.py', 'bench/focus_context.py',
                  'bench/focus_witness.py', 'bench/focus_trace.py', 'bench/focus_losses.py',
                  'bench/test_focus_audit.py', 'bench/focus_map.py', 'bench/focus-map.html',
                  'bench/focus-map-check.mjs', 'bench/test_v06.py', 'docs/44-v0.6-home.html'):
            self.capture(Path(p))

    def proof(self, key, task):
        marker = DEST / (key + '.json')
        complete(task, marker)
        row = self.manifest(marker)
        self.capture(DEST / (key + '.txt'), row['log'])
        self.capture(Path(task['line'].split()[0]), row['script'])
        self.tree(Path(task['manifest']).parent)

    def regression(self, name):
        # Reuse the previous locked input/trace verifier, rebinding only its
        # local build paths, reference digest and previous-mode identifier.
        with patch.multiple(protocol, OUT=OUT, PREVIOUS=PREVIOUS, BUILD=BUILD,
                            ARTICULATE=CLARITY, REPLAY_HASH=REPLAY_HASH):
            self.trial(name)

    def packets(self, name, part):
        for file, expected in part['traces'].items():
            self.capture(OUT / name / file, expected)

    def experiments(self):
        from v06_available import confirm
        confirm()
        self.capture(FIRST / 'proof/CheckStrings.txt')
        self.tree(FIRST / 'CheckStrings')
        x = self.completed(OUT / 'LongChangesFull')
        require(len(x['rows']) == 360 and len(x['traces']) == 30 and
                x['selection'] == sha(OUT / 'selection.json') and
                x['script'] == (sha(WHERE/'v06_long.py') if SECOND else
                    digest(Path('bench/v06_long.py').read_bytes().replace(
                    b"read(OUT/'LongChangesFull/run.json')", b"read(OUT/'LongChanges/run.json')"))) and
                x['engines'] == {'Clarity': self.control, 'Focus': REPLAY_HASH},
                'Long change mismatch')
        self.packets('LongChangesFull', x)
        r = self.completed(OUT / 'Challenge')
        require(r['engines'] == {'Clarity': self.control, 'Focus': REPLAY_HASH}
                and r['script'] == sha(Path('bench/v06_challenge.py')), 'Challenge setup')
        for group, count in [('solo', 480), ('pairs', 768), ('slower', 6)]:
            part = r['groups'][group]
            self.packets('Challenge', part)
            require(len(part['rows']) == count and
                    all(t['Clarity'] and t['Focus'] and t['pcm'] for t in part['rows']),
                    'Missing challenge ' + group)

        for name, script, count in [('AvailableStrings', 'strings', 208), ('FocusStrings', 'strings', 224),
                                    ('CheckEntries', 'entries', 192), ('FocusEntries', 'entries', 384),
                                    ('FocusOvertones', 'overtones', 384), ('FocusRepick', 'repick', 480)]:
            t = self.completed(OUT / name)
            require(t['binary'] == REPLAY_HASH and t['script'] == sha(Path('bench/v06_' + script + '.py')),
                    'Unexpected setup ' + name)
            self.packets(name, t)
            pairs(t['rows'], count, name)

        t = self.completed(OUT / 'FocusTouch')
        require(t['binary'] == REPLAY_HASH and t['script'] == sha(Path('bench/v06_touch.py')), 'Touch build')
        for group, count in [('dip', 288), ('touch', 288), ('change', 384)]:
            part = t['groups'][group]
            self.packets('FocusTouch', part)
            pairs(part['rows'], count, group)

        a, b = self.completed(FIRST / 'Baseline'), self.completed(OUT / 'FocusSustain')
        require(a['inputs'] == b['inputs'] and a['exe'] == self.control and b['exe'] == REPLAY_HASH
                and a['script'] == sha(Path('bench/v06_sustain.py')) and b['script'] == sha(WHERE/'v06_sustain.py')
                and len(a['results']) == len(b['results']) == 12, 'Sustain setup')
        for group, part in a['results'].items():
            def keys(record):
                return [(t['case'], t['hash']) for t in record['rows']]
            require(keys(part) == keys(b['results'][group]), 'Unpaired ' + group)
            for j in range(len(part['rows'])):
                for name in ('Baseline', 'FocusSustain'):
                    self.capture((FIRST if name=='Baseline' else OUT) / name / (group + '-' + str(j) + '.json.gz'))

    def cases(self):
        if SECOND:
            self.native_cases()
        self.controls()

    def native_cases(self):
        import subprocess
        # The context script binds both output roots. Run it with the
        # ordinary repository import path rather than the adapted runners.
        probe = Path('bench/focus_context.py')
        context = self.completed(OUT/'Context')
        self.capture(probe, context['source']['scripts'][probe.as_posix()])
        require(context['source']['engines'] == {'Clarity': self.control, 'Focus': REPLAY_HASH},
                'Different Context replay')
        subprocess.run([sys.executable, '-B', str(probe), 'verify'], check=True)
        self.tree(OUT/'Context')
        subprocess.run([sys.executable, '-B', 'bench/focus_losses.py', 'verify'], check=True)
        self.tree(OUT/'ContextAlone')
        self.tree(OUT/'ContextReasons')
        self.capture(Path('bench/focus_stops.py'))
        subprocess.run([sys.executable, '-B', 'bench/focus_stops.py', 'verify'], check=True)
        self.tree(OUT/'ContextStops')
        self.capture(Path('bench/focus_spectrum.py'))
        self.capture(Path('bench/focus_gradient.py'))
        subprocess.run([sys.executable, '-B', 'bench/focus_gradient.py', 'verify'], check=True)
        self.tree(OUT/'Gradient')
        self.capture(Path('bench/focus_repeats.py'))
        from focus_repeats import groups
        require(len(list(groups()))==720, 'Missing grouped picks')
        self.capture(Path('bench/focus_ends.py'))
        self.capture(OUT/'PairEnds.json')
        subprocess.run([sys.executable,'-B','bench/focus_ends.py','verify'],check=True)
        for record in ('report-storage.json','clock-storage.json'):
            self.capture(OUT/record)
        guard = self.completed(OUT / 'guard')
        self.capture(OUT / 'guard/checked.exe', guard['binary'])
        self.capture(OUT / 'guard/lag.exe')
        self.capture(BUILD / 'sources.json', guard['source'])
        self.capture(Path('bench/v06_guards.py'), guard['script'])
        require(guard['replay'] == REPLAY_HASH and len(guard['rows']) == 144
                and guard['lag'].startswith('217346 scores equal, 1024 guarded arrays,')
                and '-fsanitize=undefined,bounds' in guard['flags']
                and '-fsanitize-trap=all' in guard['flags'], 'Wrong trap build')
        def guard_inputs(mode):
            return Counter((r['test'], r['rate'], r['width'], r['inputs'])
                           for r in guard['rows'] if r['mode'] == mode)
        require(len(guard_inputs(None)) == 72 and guard_inputs(CLARITY) == guard_inputs(None),
                'Mismatched guard cases')
        layout = self.manifest(OUT / 'FinalLayout/report.json')
        for key in ('engine', 'plugin'):
            item = layout[key]
            require(item['same'] and item['reference'] == item['observed'] and item['frames'],
                    'Different layout ' + key)
        grid = self.manifest(BASE / 'v06-final-grid/grid.json')
        require(grid['files'] == [MODULE_HASH, self.host, REPLAY_HASH] and len(grid['rows']) == 292,
                'Different native grid')
        previous = BASE / 'v05-final-grid/grid.json'
        earlier = self.manifest(previous, read(PREVIOUS/'candidate.json')[previous.as_posix()])
        identical = ('rate','width','id','input','pad','warm','fingerprint','by30','tp',
                     'fp','attacks','early','late','abs95','swaps')
        require(all(a[k] == b[k] for a,b in zip(earlier['rows'],grid['rows'],strict=True)
                    for k in identical), 'Grid events differ from Clarity')
        rx = self.manifest(BASE / 'v06-final-receiver/receiver.json')
        expected = Counter({(0, 12, True): 8, (1, 8, False): 8, (2, 8, False): 8, (3, 7, False): 8})
        require(rx['sender'] == MODULE_HASH and rx['host'] == self.receiver and
                Counter((r['mode'], r['matches'], r['ok']) for r in rx['rows']) == expected, 'Receiver drift')
        self.tree(BASE / 'v06-final-receiver')

    def controls(self):
        holds = self.completed(OUT, 'holds.json')
        require(holds['script'] == sha(Path('bench/v06_screen.py')) and
                holds['test'] == sha(BUILD / 'hold-test.exe'), 'Different hold probe')
        for rate in (48000, 44100):
            for label, count, failures in [('solo', 77, 15), ('dispersion', 4, 0), ('pairs', 16, 0 if SECOND else 2)]:
                path = BUILD / f'{label}-{rate}.csv'
                self.capture(path, holds['runs'][path.name]['results'])
                with path.open(encoding='ascii', newline='') as stream:
                    rows = list(csv.DictReader(stream))
                require(len(rows) == count and sum(int(r['failed']) for r in rows) == holds['runs'][path.name]['fail']
                        and holds['runs'][path.name]['fail'] == failures
                        and not any(int(r['open']) for r in rows), path.name)
                if label == 'solo':
                    reference = BASE / 'v05-candidate' / path.name
                    self.capture(reference, read(PREVIOUS/'candidate.json')[reference.as_posix()])
                    with reference.open(encoding='ascii', newline='') as stream:
                        previous = list(csv.DictReader(stream))
                    def signature(data):
                        return [(t['case'], t['key'], t['gain'], t['sensitivity'], t['failed'])
                                for t in data]
                    require(signature(rows) == signature(previous) and
                            all(int(t['starts']) == 0 for t in rows if int(t['failed'])),
                            'Single-note issue other than existing threshold misses')
                elif label == 'pairs':
                    require(all(t['case'] == 'drift' and t['upper'] == '55'
                                for t in rows if int(t['failed'])), 'Other pair failure')
        keys = []
        for label, binary in [('clarity', self.control), ('focus', REPLAY_HASH)]:
            path = BASE / (PREFIX + 'scr-' + label) / 'screen.json'
            record = self.manifest(path)
            require(record['build'] == binary and len(record['rows']) == 5685, 'Different screen ' + label)
            keys.append([(r['set'], r['rate'], r['id'], r['tap']) for r in record['rows']])
            ends = self.manifest(BASE / (PREFIX + 'ends-' + label) / 'tails.json')
            require(ends['build'] == binary and ends['screen'] == sha(path) and
                    ends['script'] == sha(WHERE/'v06_tails.mjs') and len(ends['rows']) > 0 and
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
                                       for arm, root in [('Clarity', PREVIOUS), ('Focus', OUT)]}
                and len(wide['rows']) == 20 and sum(len(r['checks']) for r in wide['rows']) == 110,
                'Wide blocks')
        self.tree(OUT / 'PlayerBuffers')
        tail = self.completed(OUT / 'PlayerLast')
        require(tail['script'] == digest(adapt('last')) and tail['silence'] == 48000
                and [(r['name'], r['width']) for r in tail['trials']] ==
                [(m, w) for m in ('Clarity', 'Focus') for w in (64, 480)],
                'Incomplete final mute check')
        for row in tail['trials']:
            base = OUT if row['name'] == 'Focus' else PREVIOUS
            require(row['module'] == read(base / 'ShippingClock/run.json')['module']
                    and row['reference'] == sha(base / 'ShippingClock/first-score/N06.json')
                    and 0 <= row['samples'] < tail['silence'], 'Changed mute reference')
        for name, count in [('PlayerAlignSound', 12), ('ShippingSound', 30)]:
            root = OUT / name
            rx = self.completed(root, 'report.json')
            require(rx['files'][MODULE.name] == MODULE_HASH and len(rx['rows']) == count,
                    'Wrong synth trial ' + name)
            from v06_sound_storage import save_raw
            from v06_suite import adapt as runtime
            archive = self.manifest(root / 'storage.json')
            which = 'sound' if name == 'ShippingSound' else 'alignment'
            require(archive['script'] == sha(Path('bench/v06_sound_storage.py')) and
                    archive['protocol'] == digest(runtime(which)) and
                    len(archive['files']) == count, 'Receiver retention')
            for case in rx['rows']:
                score = case.get('riff', case)
                tag = score['key']
                f = archive['files'][tag]
                require(f['sampleHash'] == score['output'] and f['midiHash'] == score['wire']
                        and f['raw'] == save_raw(which, tag), 'Receiver sample set')
                self.capture(root / (tag + '.csv'), f['midiHash'])
                if f['raw']:
                    self.capture(root / (tag + '.f32'), f['sampleHash'])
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
        costs = [('v06-paced', 1), ('v06-alone', 12)]
        wire = {}
        for label, count in costs:
            folder = BASE / label
            run = self.completed(folder)
            require(run['versions']['plugin'] == MODULE_HASH and len(run['records']) == count, label)
            for name, expected in run['records'].items():
                row = self.manifest(folder / (name + '.json'), expected)
                self.capture(folder / (name + '.bin'), row['traceHash'])
                stream = row['events'], row['wire']
                require(wire.setdefault(row['rate'], stream) == stream, 'Different load events ' + name)
            self.tree(folder)

        folder = OUT / 'PlayerClock480'
        wide = self.completed(folder)
        require(wide['width'] == 480 and wide['script'] == digest(adapt('paced')) and
                wide['modules'] == {'Clarity': BINARY,
                                    'Focus': MODULE_HASH} and
                list(wide['results']) == ['Clarity1', 'Focus1', 'Focus2', 'Clarity2'],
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


    def comparison(self):
        import v06_compare
        from v06_operating import BUDGET, GRID
        record = self.manifest(PAIR / 'plan.json')
        for i, arm in enumerate(v06_compare.ORDER, 1):
            v06_compare.verify(PAIR / (str(i) + arm), arm, record)
        self.capture(PAIR / 'scores/report.json', '506331f35fdbd57cc50b41323f5538d96ebdfbec120257a85e24a896768c20f0')
        self.capture(PAIR / 'audit.json', '600c1be2b28d81e349faf295a523a442238b48d0456e40b60c771aab9bff8b0b')

        def check(folder, inputs, arm):
            info = self.completed(folder / arm)
            require(all(info[k] == v for k, v in record['controls'][arm].items()) and
                    tuple(info['cards']) == c.DEV, 'Different capture ' + str(folder))
            for card, row in info['cards'].items():
                require(inputs[card] == row['input'], 'Different level input ' + card)
                for suffix, key in [('clock', 'timing'), ('txt', 'log'), ('csv', 'events')]:
                    self.capture(folder / arm / (card + '.' + suffix), row[key])
                score = self.manifest(folder / (arm + '-' + card + '.json'))
                require(score['starts'] == row['starts'], 'Score mismatch ' + card)

        for gain in (12, 24):
            root = FIRST / ('level' + str(gain))
            p = self.manifest(root / 'plan.json')
            require(p['plan'] == record and p['script'] == sha(Path('bench/v06_levels.py'))
                    and p['dB'] == -gain and self.manifest(root / 'summary.json')['done'], 'Level setup')
            for arm in ('clarity', 'mg3'):
                check(root, p['inputs'], arm)
            self.tree(root)
        root = FIRST / 'operating'
        results = self.manifest(root / 'summary.json')['results']
        require(list(results) == [str(x) for x in GRID[:len(results)]] and results, 'Level order')
        counts = []
        for gain, row in results.items():
            folder = root / str(-int(gain))
            require(self.manifest(folder / 'summary.json') == row, 'Different step')
            check(folder, row['inputs'], 'mg3')
            counts.append(row['report']['all']['fp'])
        require(all(n > BUDGET for n in counts[:-1]) and
                (len(counts) == len(GRID) or counts[-1] <= BUDGET), 'Level stop rule')
        self.completed(FIRST / 'cuts')
        for path in (PAIR, root, FIRST / 'repeat', FIRST / 'cuts'):
            self.tree(path)

    def player_reviews(self):
        # Check the same-state, same-MIDI comparison across builds.
        # Receiver waveforms can differ even on identical event streams.
        import subprocess
        previous = read(PREVIOUS/'candidate.json')
        for job in ('PlayerAlignSound','ShippingSound'):
            p = PREVIOUS/job/'report.json'
            before = self.manifest(p, previous[p.as_posix()])
            after = self.manifest(OUT/job/'report.json')
            require(before['files']['Surge XT.vst3'] == after['files']['Surge XT.vst3'],
                    'Receiver changed')
            def reference(run):
                result = {}
                for r in run['rows']:
                    if r['arm'] != 'Clarity':
                        continue
                    tone = r.get('riff', r)
                    key = r['prefix'] if 'riff' in r else (r['card'],r['rate'],r['width'],r['trial'])
                    require(key not in result, 'Duplicate receiver case')
                    result[key] = (r.get('pcm',r.get('input')), tone['wire'], tone['state'])
                return result
            require(reference(before) == reference(after) and
                    len(reference(after)) == (6 if job=='PlayerAlignSound' else 10),
                    'Different Clarity receiver condition')
        for file in ('bench/focus_listen.py','bench/focus-listen.html',
                     'bench/focus-listen-check.mjs','bench/phase6_listen.py'):
            self.capture(Path(file))
        for script, root in [('focus_map','v06-inspector'), ('focus_listen','v06-audition')]:
            subprocess.run([sys.executable,'-B','bench/'+script+'.py','verify'],check=True)
            self.tree(BASE/root)

    def original_controls(self):
        from v06_effects import GROUPS
        for name, (parent, count, switches, measures) in GROUPS.items():
            log = self.completed(FIRST / ('Effect-' + name))
            require(log['script'] == sha(Path('bench/v06_effects.py')) and
                    log['selection'] == sha(FIRST/'selection.json') and
                    log['parent'] == self.capture(FIRST/parent/'run.json') and
                    log['config'] == sha(Path('native/v06/focus-config.hpp')) and
                    log['binary'] == read(FIRST/'selection.json')['artifacts']['replay'] and
                    len(log['rows']) == count and list(log['flags']) == ['full',*switches.split()] and
                    all(set(row[k]) == set(measures.split()) for row in log['rows']
                        for k in log['flags']), 'Incomplete ablation ' + name)
        self.capture(FIRST/'storage-record.json')
        self.completed(FIRST/'DriftProbe')
        self.tree(FIRST/'DriftProbe')
        if SECOND:
            earlier = self.manifest(FIRST/'experiment.json')
            require(earlier[(FIRST/'selection.json').as_posix()] == sha(FIRST/'selection.json'),
                    'Wrong experimental comparison')
            for key in ('AvailableStrings','CheckEntries','FocusTouch','FocusEntries','FocusOvertones',
                        'FocusStrings','FocusRepick','FocusSustain','LongChangesFull','Challenge'):
                def samples(root):
                    r = read(root/key/'run.json')
                    groups = r.get('groups', r.get('results', {'all':r}))
                    return sorted((k, row.get('rate',0), str(row.get('flags')), row.get('pcm',row.get('hash')))
                            for k, v in groups.items() for row in v['rows'])
                require(samples(FIRST)==samples(OUT), 'Different release perturbation ' + key)

    def collect(self, progress=False):
        self.setup()
        if not progress:
            self.comparison()
        completed = []
        for group,tasks in plan().items():
            if not SECOND and group in ('native','receiver','clock'):
                continue
            for key, task in tasks.items():
                if progress and not (DEST/(key+'.json')).exists():
                    continue
                self.proof(key, task)
                completed.append(key)
                if key in TRIALS:
                    self.regression(key)
        if progress:
            print('Checked', len(completed), 'protocols and', len(self.files), 'files', completed[-4:])
            return self.files
        self.experiments()
        self.original_controls()
        self.cases()
        if SECOND:
            self.transport()
            self.timing()
            self.player_reviews()
        self.tree(OUT / 'runners')
        return self.files


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--release', action='store_true', help='Use the corrected build')
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--progress', action='store_true')
    args = ap.parse_args()
    require(SECOND == args.release, 'Wrong pass')
    files = Receipt().collect(args.progress)
    if not args.progress:
        if args.freeze:
            with RECEIPT.open('x', encoding='utf8') as f:
                json.dump(files, f, sort_keys=True, indent=2)
        require(files == read(RECEIPT), 'Evidence mismatch')
        print('Focus verified', RECEIPT, len(files), sha(RECEIPT))
