"""Limit raw render storage while scoring all sealed sender/receiver trials.

Render and score in a fresh private directory. Keep all exact MIDI, logs,
checksums and scores plus a fixed subset of complete raw audio for listening.
Saved paths are relative to the run root. No playing or recording hardware.
"""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile

from v06_compare import need
from v06_eval import OUT, sha, write
from v06_freeze import verify
from v06_suite import stage


def save_raw(name, key):
    if name == 'alignment':
        return key in ('128-Focus', '128-Clarity')
    return key.startswith('48000-64-') and ('Original' not in key or 'P04-' in key)


def main(name, run):
    verify()
    location = stage(name)
    if name == 'alignment':
        sys.path.insert(0, str(stage('clock').parent))
    spec = importlib.util.spec_from_file_location('sound_protocol', location)
    suite = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(suite)
    render = suite.render
    archive = dict(script=sha(Path(__file__)), protocol=sha(location), files={})

    def measure(dest, module, host, x, patch, which, tag, rate, width, expected, ref):
        need(dest.resolve() == (OUT / run).resolve(), 'Unexpected render location')
        need(shutil.disk_usage('.').free > 180_000_000, 'Insufficient render space')
        with tempfile.TemporaryDirectory(dir=dest) as path:
            folder = Path(path)
            result = render(folder, module, host, x, patch, which, tag, rate, width, expected, ref)
            raw = folder / (tag + '.f32')
            need(sha(raw) == result['output'] and sha(folder / (tag + '.csv')) == result['wire'],
                 'Different receiver data')
            retain = save_raw(name, tag)
            for p in folder.iterdir():
                if p == raw and not retain:
                    continue
                final = dest / p.name
                with p.open('rb') as f, final.open('xb') as g:
                    shutil.copyfileobj(f, g)
                need(sha(final) == sha(p), 'Copy changed')
            archive['files'][tag] = dict(raw=retain, sampleHash=result['output'], midiHash=result['wire'])
            return result

    suite.render = measure
    sys.argv = [str(location), run]
    suite.main()
    write(OUT / run / 'storage.json', archive)
    verify()


if __name__ == '__main__':
    key, target = sys.argv[1:]
    need((key, target) in (('sound','ShippingSound'), ('alignment','PlayerAlignSound')), 'Unknown setup')
    main(key, target)
