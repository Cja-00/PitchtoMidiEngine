"""Run the preselected complete P04 couples after the input duration abort.

Retain the interrupted manifest. Determine eligibility with source labels
alone. Exclude whole couples whose strokes are too short for any condition.
Use the original mixture generator, classifier, grid and score unchanged.
"""
import argparse
from pathlib import Path
from unittest.mock import patch

from v06_compare import need
from v06_eval import BUILD, CLARITY, OUT, read, sha
from v06_freeze import verify
import v06_strings as protocol

NAME = 'AvailableStrings'
PRIOR = '8827989bdf4893a8447264822125402268f3083a43d1d0a9219f171b311dd71e'
LOG = 'af347428e00791cd285767f1654e97dda5272ef60943ec32a71d8c2fd2c9c4e7'


def eligible():
    p = protocol.material('P04')[0]
    valid = []
    for j in range(0, 29, 2):
        a, b = p['notes'][60+j:62+j]
        if (a['offLo']-a['on'] >= (93+58)*protocol.MS
                and b['offLo']-b['on'] >= 125*protocol.MS):
            valid.append(j)
        else:
            print('Unavailable', j+60, a['offLo']-a['on'], b['offLo']-b['on'])
    need(set(range(0, 29, 2))-set(valid) == {16, 18}, 'Changed source labels')
    return valid


def confirm():
    src = OUT/'CheckStrings'/'run.json'
    need(sha(src) == PRIOR and sha(OUT/'proof'/'CheckStrings.txt') == LOG, 'Different abort')
    earlier = read(src)
    final = read(OUT/NAME/'run.json')
    need(len(earlier['rows']) == 240 and len(final['rows']) == 416 and
         final.get('end') and 'end' not in earlier, 'Unexpected counts')
    need(dict(earlier['setup'], name=NAME) == final['setup'] and
         all(earlier[k] == final[k] for k in ('script', 'binary', 'cards')), 'Protocol changed')
    need(final['rows'][:240] == earlier['rows'], 'Different prefix results')
    for k, h in earlier['traces'].items():
        need(h == sha(src.parent/k) == final['traces'][k] == sha(OUT/NAME/k),
             'Different prefix packets ' + k)
    need({t['key'][0] for t in final['rows']} == {j+60 for j in eligible()}, 'Different couples')


if __name__ == '__main__':
    verify()
    indices = eligible()

    def complete_couples(*args):
        if args == (0, 29, 2):
            return indices
        return range(*args)

    settings = argparse.Namespace(name=NAME, build=BUILD.name, check=True,
                                  flags=[CLARITY, None], rates=[48000, 44100])
    # Limit only the index iterator in v06_strings.tests. No resampling,
    # stretching, fades or label changes to make a partial couple fit.
    with patch.object(protocol, 'range', complete_couples, create=True):
        protocol.main(settings)
    confirm()
    print('Verified all 240 original rows and 416 rows on the complete grid')
