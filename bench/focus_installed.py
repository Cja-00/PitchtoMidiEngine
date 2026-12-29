"""Check both installed v0.6 Sets and replay developer DIs through installed VST3s.

No Live, audio or MIDI device. The frozen 64-frame reference has already
been checked against direct replay. The two new widths use that reference
again, including note IDs, pitch and the complete mapped event stream.
"""
import argparse
import csv
import gzip
import importlib.util
import json
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'native'))
import focus_player as player
from focus_player import need, sha, live, stage

RESULT = ROOT / 'bench-out/v06-installed'
PROOF = player.RECEIPT.parent / 'ShippingSound'
RATES = (48000, 44100)
WIDTHS = (128, 256)
CARDS = ('P02', 'P05', 'P04', 'P01', 'P03')
ARMS = ('Focus', 'Original', 'Clarity')


def inventory():
    files = player.plan()
    player.check(files, True)
    sets = {}
    for path in files:
        if path.suffix != '.als':
            continue
        data = path.read_bytes()
        r = ET.fromstring(gzip.decompress(data))
        tracks = r.find('LiveSet/Tracks')
        device = tracks[0].find('.//PluginDevice')
        value = live.original.value
        uid = [tuple(int(i.get('Value')) for i in u)
               for u in device.findall('.//Vst3PluginInfo//Uid')]
        need(uid == [live.original.fields(stage.IDENTITY)] * 2, 'Device identity')
        need(value(device, './/Vst3PluginInfo/Name') == stage.PRODUCT, 'Device name')
        state = bytes.fromhex(device.find('.//ProcessorState').text)
        need(struct.unpack('<7i', state) == (stage.STATE, 1, 0, 12, 10, 0, 0), 'Sender state')
        need(tracks[0].get('Id') == '14'
             and value(tracks[0], 'DeviceChain/AudioInputRouting/Target') == 'AudioIn/External/M1'
             and value(tracks[1], 'DeviceChain/MidiInputRouting/Target') == 'MidiIn/Track.14/DeviceOut.0.-1',
             'Input route')
        need(all(value(t, 'DeviceChain/MainSequencer/MonitoringEnum') == '0' for t in tracks[:2])
             and r.find('.//IsArmed[@Value="true"]') is None, 'Monitor or arming')
        need(value(r, 'LiveSet/MasterTrack/DeviceChain/Mixer/Volume/Manual') == '0.1995262355',
             'Master level')
        need(r.find('.//AudioClip') is None and r.find('.//MidiClip') is None, 'Unexpected clip')
        name = 'Original' if 'Original Release' in path.name else 'Focus'
        sets[name] = (sha(data), live.processor(data))
    need(set(sets) == {'Original', 'Focus'}, 'Missing Set')
    return sets


def expected(data):
    rows = list(csv.reader(data.decode('ascii').splitlines()))
    need(len(rows) > 48 and all(r[1] == 'cc' for r in rows[1:48]), 'Reference setup')
    return [[int(t), ('on', 'off', 'bend').index(kind), int(member), int(key), int(v), int(i)]
            for t, kind, member, key, v, i, _ in rows[48:]]


def protocol():
    need(Path.cwd().resolve() == ROOT, 'Run from the repository root')
    files = player.RECEIPT.read_bytes()
    need(sha(files) == player.PIN, 'Different release')
    pins = json.loads(files)

    def checked(p):
        data = p.read_bytes()
        need(sha(data) == pins[p.relative_to(ROOT).as_posix()], 'Changed reference ' + p.name)
        return data

    report = json.loads(checked(PROOF / 'report.json'))
    runner, = (player.RECEIPT.parent / 'runners').glob('*/v06_sound.py')
    need(sha(checked(runner)) == report['files'][runner.name], 'Different renderer')
    spec = importlib.util.spec_from_file_location('sound_protocol', runner)
    suite = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(suite)
    host = ROOT / 'bench-out/v06-fix/receiver-test.exe'
    module = player.VST / stage.MODULE
    sets = inventory()
    tools = [module, host, suite.SURGE, runner]
    identity = {p.name: sha(p.read_bytes()) for p in tools}
    need(all(report['files'][name] == digest for name, digest in identity.items()), 'Wrong tool')
    meta = dict(files=identity, receipt=player.PIN, sets={k: v[0] for k, v in sets.items()},
                script=sha(Path(__file__).read_bytes()))
    return suite, host, module, sets, report['rows'], checked, meta


def check_row(row, base):
    for key in ('rate', 'card', 'input', 'frames', 'state', 'voices', 'arm', 'by', 'clean', 'fp', 'checks'):
        need(row[key] == base[key], 'Difference from 64-frame reference ' + key)
    need({str(k): v for k, v in row['mapped'].items()} == base['mapped'], 'Changed bend mapping')
    need(row['passed'] == row['checks'] and row['tail'] < .0001, 'Pitch or cleanup error')


def main(create):
    suite, host, module, sets, base, checked, meta = protocol()
    path = RESULT / 'report.json'
    if create:
        RESULT.mkdir()
        result = dict(meta=meta, begin=suite.stamp(), rows={})
    else:
        result = json.loads(path.read_bytes())
        need(result['meta'] == meta and result['end'], 'Incomplete or different setup')
    seen = set()
    for card in CARDS:
        ref, audio, _ = suite.source(card)
        for rate in RATES:
            x = suite.convert(audio, rate)
            for arm in ARMS:
                original, = (r for r in base if (r['rate'], r['card'], r['arm']) == (rate, card, arm))
                patch = sets['Original' if arm == 'Original' else 'Focus'][1]
                need(sha(patch) == original['state'] and sha(x.tobytes()) == original['input'],
                     'Different input or patch')
                stream = checked(PROOF / (original['key'] + '.csv'))
                need(sha(stream) == original['wire'], 'Different wire')
                events = expected(stream)
                for width in WIDTHS:
                    key = f'{rate}-{width}-{card}-{arm}'
                    seen.add(key)
                    if create:
                        need(shutil.disk_usage(RESULT).free > 180_000_000, 'Low space')
                        with tempfile.TemporaryDirectory(dir=RESULT) as folder:
                            row = suite.render(Path(folder), module, host, x, patch,
                                               'B' if arm == 'Clarity' else 'A',
                                               key, rate, width, events, ref)
                            need(sha((Path(folder) / (key + '.f32')).read_bytes()) == row['output'],
                                 'Changed render')
                            row.update(rate=rate, card=card, input=original['input'], arm=arm, width=width)
                            result['rows'][key] = row
                    row = result['rows'][key]
                    need(row['key'] == key and row['width'] == width, 'Wrong block size')
                    check_row(row, original)
    need(seen == result['rows'].keys() and protocol()[-1] == meta, 'Changed setup')
    if create:
        result['end'] = suite.stamp()
        with path.open('x', encoding='utf8') as out:
            json.dump(result, out, indent=1, allow_nan=False)
    rows = result['rows'].values()
    print(len(rows), 'renders,', sum(r['voices'] for r in rows), 'voices,',
          sum(r['passed'] for r in rows), 'stable pitch checks, max tail',
          max(r['tail'] for r in rows), 'report', sha(path.read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['run', 'verify'])
    main(parser.parse_args().action == 'run')
