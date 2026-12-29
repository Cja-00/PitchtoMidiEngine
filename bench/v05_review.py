"""Compare the v0.4 release with the separate v0.5 module, one attack at a time.

Four real scheduled passes and six event-time views. Each view retains
all 367 targets regardless of delay, failed matches or earlier extras.
The projected views make no estimates of driver, hardware or synth delay.
"""
import argparse
import csv
import gzip
import json
from pathlib import Path
import re
import subprocess

from v04_clock import CLOCK, combined
from v04_review import checked, changes, section
from v05_buffers import SETUPS, scheduled
from v05_eval import (ARTICULATE, FAST, ON, OUT, PREVIOUS, RATE, REASONS, WORK,
                      annotate, decode, digest, read, sha, stamp, write)


HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / 'v04-review.html'
CHECK = HERE / 'v04-check-review.mjs'
CLOCKS = HERE / 'v05-clocks.html'
VIEWS = {
    'scheduled': 'Measured · 64 frames',
    'repeat': 'Measured again · 64',
    'wide1': 'Measured · 480 frames',
    'wide2': 'Measured again · 480',
    'requested': 'Requested offset',
    **{f'ideal{w}': f'Projected · {w} frames' for w in (32,64,128,256,480)}
}


def events(card, flag, entries):
    key = f'{flag}/{card}-0'
    root = OUT / 'PlayerTakes'
    info = entries[key]
    body = gzip.decompress(checked(root / (key+'.events.gz'), info['compressed']))
    if digest(body) != info['raw']:
        raise ValueError('Replay data changed')
    log = checked(root / (key+'.log'), info['log']).decode('ascii')
    reasons = {}
    for row in csv.reader(log.splitlines()):
        last, code, voice = map(int, row[:3])
        if code in ON:
            if (last, voice) in reasons:
                raise ValueError('Ambiguous reason for attack')
            reasons[last,voice] = REASONS[code]
    wire = json.loads(body)
    starts = {i:(u+1, voice, reasons[u,voice]) for i,(u,kind,_,_,_,voice) in enumerate(wire) if kind == 0}
    if len(starts) != len(reasons):
        raise ValueError('Unmatched decision in log')
    return starts, wire


def project(raw, frames, width):
    values = ([u+1,k,ch,a,b,c] for u,k,ch,a,b,c in raw if u+1 < frames)
    return decode(scheduled(values, RATE, width))


def measured(folder, card, trial, entry, binary, host=CLOCK, width=64):
    record = json.loads(checked(folder / trial / 'run.json', entry['manifest']))
    if (record['host'] != host or record['binary'] != binary or not record['pace']
            or record['width'] != width or record['rate'] != RATE):
        raise ValueError('Unexpected measured run')
    path = folder / (trial+'-score') / (card+'.json')
    return json.loads(checked(path, entry['files'][card]))


def link(score, starts):
    if score['starts'] != len(starts):
        raise ValueError('Different start count')
    for m in score['matched']:
        if m['hit'] and starts[m['seq']][:2] != (m['requested'], m['voice']):
            raise ValueError('Unmatched start or voice')
    used = [m['seq'] for m in score['matched'] if m['hit']] + [e['seq'] for e in score['extras']]
    if sorted(used) != sorted(starts):
        raise ValueError('Unaccounted starts')
    gaps = {z['id']:dict(length=z['ms'], quiet=z['quiet'], uncut=z['uncut']) for z in score['gaps']}
    return score, starts, gaps


def report():
    root = OUT / 'PlayerTakes/run.json'
    whole = read(root)
    sources = {root.name:sha(root)}
    previous = read(PREVIOUS / 'release.json')
    runs = []
    for label, base, module in SETUPS:
        path = base / 'ShippingClock/run.json'
        data = read(path)
        sources[label] = sha(path)
        if (not whole.get('end') or not data.get('end') or data['module'] != sha(module)
                or data['replay'] != sha(base / 'PlayerTakes/run.json')):
            raise ValueError('Unfinished clock or different build')
        if base == PREVIOUS and sources[label] != previous['v04-evidence/ShippingClock/run.json']:
            raise ValueError('Earlier measurement changed')
        runs.append(data)
    wide = OUT / 'PlayerClock480'
    paced = read(wide / 'run.json')
    sources['wide'] = sha(wide / 'run.json')
    if (not paced.get('end') or paced['host'] != sha(wide / 'clock-480.exe') or
            paced['modules'] != {n:sha(p) for n,_,p in SETUPS}):
        raise ValueError('Invalid 480-frame clock')
    archive = {card:[events(card,f,whole['results']) for f in (ARTICULATE,None)] for card in FAST}
    output, summary = {}, {}
    for mode in VIEWS:
        cards = []
        groups = [[], []]
        trial = {'scheduled':'first','repeat':'repeat'}.get(mode)
        measured_wide = mode.startswith('wide')
        measurements = []
        for card in FAST:
            ref = WORK / 'ref/development' / (card+'.json')
            r = read(ref)
            if r['card'] != card or r['split'] != 'development' or r['rate'] != RATE:
                raise ValueError('Ineligible card')
            pair = []
            for i, (label,base,_) in enumerate(SETUPS):
                reasons, wire = archive[card][i]
                if trial or measured_wide:
                    if measured_wide:
                        key = label+mode[-1]
                        row = paced['results'][key]
                        score = measured(wide, card, key, row, runs[i]['module'], paced['host'], 480)
                    else:
                        row = runs[i]['results'][trial]
                        score = measured(base / 'ShippingClock', card, trial, row, runs[i]['module'])
                    if card == FAST[0]:
                        measurements.append(row['fast'])
                    if score['reference'] != sha(ref):
                        raise ValueError('Changed labels')
                else:
                    width = 0 if mode == 'requested' else int(mode[5:])
                    score = annotate(r, project(wire, r['frames'], width))
                groups[i].append(score)
                pair.append(link(score, reasons))
            cards.append(section(card, r, pair))
        output[mode] = cards
        scores = [combined(x) for x in groups]
        if measurements and scores != measurements:
            raise ValueError('Paired totals differ')
        delta = changes(*([m for s in g for m in s['matched']] for g in groups))
        summary[mode] = dict(old=scores[0], new=scores[1], changes=delta)
    return output, dict(sources=sources,summary=summary)


def comparison(page):
    """Add the same passage and deadline across all clocks to the sealed v0.4 template."""
    css, rest = CLOCKS.read_text(encoding='utf8').strip().split('</style>')
    body, script = rest.split('<script>')
    if not css.startswith('<style>') or not script.endswith('</script>') or script.count('/*CLOCKS*/') != 1:
        raise ValueError('Invalid clock table')
    js = script.removesuffix('</script>').replace('/*CLOCKS*/', json.dumps(VIEWS))
    scope = '<p id="scope" class="muted"></p>'
    needle = "  notes=group.filter(n=>current==='all'||n.section===current);"
    for old, new in [
        ('</style>', css.removeprefix('<style>') + '</style>'),
        (scope, scope+body),
        ('function update(){', js+'\nfunction update(){'),
        (needle, needle+'\n  compareBuffers(mode);'),
        ("el('source').onchange=update;", "el('source').onchange=keepPick;"),
        ("el('limit').onchange=update;", "el('limit').onchange=keepPick;")
    ]:
        if page.count(old) != 1:
            raise ValueError('Unexpected template ' + old)
        page = page.replace(old, new)
    return page


def render(views):
    page = TEMPLATE.read_text(encoding='utf8')
    if page.count('<!--DATA-->') != 1:
        raise ValueError('Missing insertion point')
    page = page.replace('Articulate', 'Clarity').replace('Rapid', 'Articulate')
    page = page.replace('v0.4.0', 'v0.4.0 &nbsp; → &nbsp; v0.5.0 candidate')
    options = ''.join(f'<option value="{k}">{v}</option>' for k,v in VIEWS.items())
    page, n = re.subn(r'<select id="source">.*?</select>', '<select id="source">'+options+'</select>', page)
    if n != 1:
        raise ValueError('Unexpected views')
    page = page.replace("const live=el('source').value==='live',", "const mode=el('source').value,")
    page = page.replace('Live rests after the pick', 'MIDI rests after the pick')
    page = page.replace('the longest quiet span was', 'the longest span without MIDI notes was')
    start = page.index("  text('context',live?")
    end = page.index("');", start)+3
    page = page[:start]+"""
  const contextLine=mode==='requested'?
    'The sample offset requested by each plugin. The host still needs time to collect and deliver its block.':
    mode.startsWith('ideal')?
      'Estimated from identical event streams at 48 kHz. Allow the end of the input block and one output block. No overruns are assumed.':
      'Paced playback at 48 kHz. Each measurement includes the actual processing wait and the following output boundary.';
  text('context',contextLine+' Interface and synth delays are separate. Rests show MIDI silence.');
""" + page[end:]
    page = re.sub(r'^  .*?(?:!live).*?\n', '', page, flags=re.M)
    if re.search(r'\blive\b|Rapid|installed plugins',page.replace('aria-live',''),flags=re.I):
        raise ValueError('Outdated measurement label')
    return comparison(page).replace('<!--DATA-->', json.dumps(views, allow_nan=False, separators=(',',':'))
                        .replace('<',r'\u003c'))


def verify(dest):
    code = CHECK.read_text(encoding='utf8')
    code = code.replace('v04-', 'v05-')
    code = code.replace('["scheduled","live"]', json.dumps(list(VIEWS)))
    code = code.replace('if(name==="live"){', '{')
    code = code.replace('Both clocks, deadlines, sections, 734 pick views, merges and recorded rests agree.',
                        'Checked ten time views, deadlines, 3670 pick views, merges and MIDI rests.')
    anchor = '    assert.deepEqual(labels,hits);'
    if code.count(anchor) != 1:
        raise ValueError('Changed review check')
    code = code.replace(anchor, anchor + r"""
    const table=get("clockRows").innerHTML;
    const cells=[...table.matchAll(/data-count="(\d+)"/g)].map(m=>Number(m[1]));
    const want=Object.values(audit.summary).flatMap(s=>[s.old.by[i],s.new.by[i]]);
    assert.deepEqual(cells,want);
    assert.equal((table.match(/aria-current="true"/g)||[]).length,1);
    assert.doesNotMatch(table,/NaN|undefined|Infinity/);
""")
    code += """
change("take","P03");
change("filter","all");
get("position").value="126";
get("position").oninput();
for(const mode of Object.keys(audit.summary)){
  change("source",mode);
  assert.match(get("marker").textContent,/P03-127/);
  assert.match(get("compareScope").textContent,/182 attacks/);
}
console.log("Compared all measurement rows and preserved pick selection.");
"""
    path = dest / 'check.mjs'
    path.write_text(code, encoding='utf8', newline='\n')
    subprocess.run(['node', str(path),dest.name],check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    args = parser.parse_args()
    if not re.fullmatch(r'v05-[a-zA-Z0-9-]+', args.name):
        parser.error('Use a new private output name')
    views, audit = report()
    page = render(views)
    dest = OUT.parent / args.name
    dest.mkdir()
    index = dest / 'index.html'
    index.write_text(page, encoding='utf8', newline='\n')
    audit.update(created=stamp(),script=sha(Path(__file__)),template=sha(TEMPLATE),
                 checker=sha(CHECK),clocks=sha(CLOCKS),page=sha(index))
    write(dest/'audit.json',audit)
    verify(dest)
    for mode, s in audit['summary'].items():
        print(mode, s['old']['by'][3:], s['new']['by'][3:], s['changes'][30])


if __name__ == '__main__':
    main()
