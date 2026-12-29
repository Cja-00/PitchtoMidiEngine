"""Blind comparison from existing short-release captures of the same development DI.

Read the already verified v0.4 and v0.5 receiver runs. Keep the under-test
versions at exactly one common gain. Identical performances can be natural
ties even before adding the deliberately hidden repeat.
"""
import argparse
from pathlib import Path
import re
import subprocess

import numpy as np

from phase6_listen import levels, order, save_wav
from v04_listen import page, replace
from v05_eval import OUT, PREVIOUS, RATE, digest, read, sha, source, write


HERE = Path(__file__).resolve().parent
SEED = 512246
VERSIONS = ('Rapid', 'Articulate', 'Clarity')
TRIALS = (
    ('P03', 29.15, 48.85, 'String skips',
     'Follow the repeated upper notes. At the end, compare the time each string stops.',
     (('Early repeat', 29.76), ('Last fast group', 35.95), ('Ringing tail', 38.18))),
    ('P04', 18.21, 22.94, 'Short stops',
     'Listen for daylight between notes and for short notes that disappear.',
     (('First gap', 18.72), ('Next group', 20.12))),
    ('P01', 23.64, 34.86, 'Scale changes',
     'Follow the change of fret and the short pause. Do the notes speak cleanly?',
     (('Fret change', 24.63), ('Return', 27.58), ('Low entry', 32.88))),
    ('P04', 30.66, 42.95, 'Fast riff',
     'Listen for added notes on string noise, then check how the last low note begins.',
     (('First accent', 31.22), ('Last group', 35.93), ('Final note', 37.76))),
    ('P02', 39.85, 49.35, 'Chord',
     'Listen for the top and bottom of the chord as the strings enter and die away.',
     (('Last chord', 43.33), ('Mute', 47.34))),
    ('P05', 3.65, 22.45, 'Sustainer',
     'Listen for dropouts, extra attacks and how the synth follows the end of the guitar note.',
     (('Middle', 10.35), ('End', 20.68))),
)


def versions(report, card, expected):
    rows = [r for r in report['rows'] if (r['card'], r['rate'], r['width'], r['trial']) ==
            (card, RATE, 64, 1)]
    by_name = {row['arm']: row for row in rows}
    if len(rows) != 3 or set(by_name) != {*expected, 'Original'}:
        raise ValueError(f'Unexpected takes for {card}')
    if by_name[expected[-1]]['wire'] != by_name['Original']['wire']:
        raise ValueError('Long release does not have the same event stream')
    return by_name


def recordings():
    paths = [base / 'ShippingSound' for base in (PREVIOUS, OUT)]
    older, newer = [read(p / 'report.json') for p in paths]
    receipt = read(PREVIOUS / 'release.json')
    if sha(paths[0] / 'report.json') != receipt['v04-evidence/ShippingSound/report.json']:
        raise ValueError('Changed v0.4 receiver results')
    if not older.get('end') or not newer.get('end') or newer['config']['install']:
        raise ValueError('Need both complete receiver runs and a private candidate')
    for name in ('Surge XT.vst3', 'live.py'):
        if older['files'][name] != newer['files'][name]:
            raise ValueError('Changed receiver or patch source')
    binary = (OUT.parent / 'v05-candidate-package/validated-module.sha256').read_text().strip().lower()
    if newer['files']['PitchtoMidiEngine v0.5.vst3'] != binary:
        raise ValueError('Wrong candidate binary')
    takes, evidence = {}, {}
    for card in dict.fromkeys(x[0] for x in TRIALS):
        _, di, _ = source(card)
        samples = takes[card] = dict(di=di)
        a = versions(older, card, VERSIONS[:2])
        b = versions(newer, card, VERSIONS[1:])
        if len({r['state'] for r in (a['Rapid'], a['Articulate'], b['Articulate'], b['Clarity'])}) != 1:
            raise ValueError('Unequal short-release presets')
        if a['Articulate']['wire'] != b['Articulate']['wire']:
            raise ValueError('Articulate differed across plugin builds')
        # Independent receiver launches may differ even with the same events.
        # In the audition only, use one recording per identical wire and state.
        unique = {}
        for name in VERSIONS:
            folder, take = (paths[0], a[name]) if name == 'Rapid' else (paths[1], b[name])
            path = folder / f'{RATE}-64-{card}-{name}-1.f32'
            if sha(path) != take['output'] or digest(di.astype('<f4').tobytes()) != take['input']:
                raise ValueError('Changed capture or source')
            identity = take['wire'], take['state']
            used = unique.setdefault(identity, name)
            samples[name] = np.fromfile(path, '<f4') if used == name else samples[used]
            evidence[f'{card}/{name}'] = dict(input=take['input'], output=take['output'],
                                               wire=take['wire'], state=take['state'], used=used)
    return takes, evidence, [sha(p / 'report.json') for p in paths]


def excerpts(takes):
    crops = []
    for card, start, end, _, _, cues in TRIALS:
        left, right = round(start * RATE), round(end * RATE)
        if not all(start < cue < end for _, cue in cues):
            raise ValueError('Bad cue')
        clip = {tag: audio[left:right] for tag, audio in takes[card].items()}
        if any(len(x) != right-left or not np.isfinite(x).all() for x in clip.values()):
            raise ValueError('Bad crop')
        crops.append(clip)
    gain = levels([dict(di=c['di'], synth=np.concatenate([c[v] for v in VERSIONS])) for c in crops])
    return crops, gain


CUE = """
  const cues=tag(part,"div",null,"cues");
  const mark=tag(cues,"span","Cue all tracks");
  mark.setAttribute("role","status");
  for(const [label,sec] of [["Start",0],...t.cues]){
    const cue=tag(cues,"button",label);
    cue.type="button";
    cue.addEventListener("click",()=>{
      for(const p of players.slice(j*5,j*5+5)){
        p.pause();
        p.currentTime=sec;
      }
      mark.textContent="Cued at "+sec.toFixed(2)+" s";
    });
  }
"""


def listening_page(template, data):
    html = page(template, data)
    replacements = (
        ('PitchtoMidiEngine v0.4', 'PitchtoMidiEngine · Pick comparison'),
        ('Play the guitar reference, then A–D. Two trackers use the same short release. '
         'A third version lets the sound ring longer. One of the four is an exact repeat.',
         'Play the guitar, then A–D. All three trackers use the same synth and short release.'),
        ('Start with the riff and scale for a quick check. Each passage has its own order. '
         'Open the key below to reveal the settings.',
         'Cue buttons pause and move all five tracks together. Choose any Play control to listen. '
         'Each passage has a new order. Some versions can sound identical.'),
        ('Each has one level adjustment across the six excerpts.',
         'All synth tracks share a single level adjustment. The guitar has its own. Identical MIDI and patch settings share one receiver capture.'),
        ('Rapid:"Rapid · short",Articulate:"Articulate · short",Original:"Articulate · long"',
         'Rapid:"v0.3 Rapid",Articulate:"v0.4 Articulate",Clarity:"v0.5 Clarity"'),
        ('</style>', '.cues{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:8px 0}'
         '.cues button{padding:5px 10px;font-size:14px}.cues span{color:var(--sub);min-width:114px}'
         '</style>'),
        ('  const ref=tag(part,', CUE+'  const ref=tag(part,'),
    )
    for before, after in replacements:
        html = replace(html, before, after)
    return html


def page_check(root):
    src = (HERE / 'phase6-check-listen.mjs').read_text(encoding='utf8')
    src = replace(src, '/^p6-', '/^v05-')
    # Two versions can legitimately have the very same notes and audio.
    # Check all arm identities and copies against the hashed source crops.
    src = replace(src, 'assert.equal(new Set(hashes).size,4);', """
    assert.equal(new Set(Object.values(r.key)).size,3);
    const cues=parts[i].children.find(n=>n.className==="cues").children;
    assert.equal(cues.length,r.cues.length+2);
    const group=players.slice(i*5,i*5+5);
    for(const [k,cue] of cues.slice(1).entries()){
      group[0].paused=false;
      cue.evt.click();
      for(const p of group){
        assert.equal(p.paused,true);
        assert.equal(p.currentTime,k===0?0:r.cues[k-1][1]);
      }
    }
    for(const [k,key] of Object.entries(r.key))
      assert.equal(audit.trials[i].arms[key],hashes["RABCD".indexOf(k)]);
    """)
    src = replace(src, 'assert.equal(hashes[a]===hashes[b],r.key["RABCD"[a]]===r.key["RABCD"[b]]);',
                  'if(r.key["RABCD"[a]]===r.key["RABCD"[b]])assert.equal(hashes[a],hashes[b]);')
    src = replace(src, 'Ensemble|Joint|MIDI Guitar', 'Rapid|Articulate|Clarity')
    harness = root / 'audit/check.mjs'
    harness.write_text(src, encoding='utf8')
    subprocess.run(['node', str(harness), root.name], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    args = parser.parse_args()
    if not re.fullmatch('v05-[A-Za-z0-9-]+', args.name):
        parser.error('Use a new private v05- directory')
    takes, files, reports = recordings()
    clips, gain = excerpts(takes)
    template = HERE / 'phase6-listen.html'
    root = OUT.parent / args.name
    root.mkdir()
    (root / 'audit').mkdir()
    log = dict(script=sha(Path(__file__)), template=sha(template), levels=gain, seed=SEED,
               files=files, reports=reports, trials=[])
    labels = dict(zip(('v01', 'mg3', 'p6'), VERSIONS, strict=True))
    pages = []
    for i, (row, crop, seq) in enumerate(zip(TRIALS, clips, order(SEED), strict=True), 1):
        card, start, end, title, hint, cues = row
        key = {letter: labels[k] for letter, k in zip('ABCD', seq, strict=True)}
        public = dict(card=card, start=start, end=end, title=title, hint=hint, patch='saw',
                      cues=[[label, round(at-start, 3)] for label, at in cues], key=key)
        hashes = {letter: save_wav(root / f'{i}-{letter}.wav', crop[name],
                                   gain['di' if name == 'di' else 'synth']['gain'])
                  for letter, name in {'R': 'di', **key}.items()}
        pages.append(public)
        arms = {name: hashes[letter] for letter, name in key.items()}
        log['trials'].append(dict(**public, hashes=hashes, arms=arms))
    html = root / 'index.html'
    html.write_text(listening_page(template, pages), encoding='utf8', newline='\n')
    log['index'] = sha(html)
    write(root / 'audit/audit.json', log)
    page_check(root)
    print('Private listening page', html)


if __name__ == '__main__':
    main()
