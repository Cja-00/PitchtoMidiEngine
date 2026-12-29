"""Standalone checks for the v0.6 scoring rules and the release switch.

No performance files, synth rendering, external host or sound device.
"""
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np
from v06_eval import MS, RATE, CLARITY, source
from v06_sustain import grade, mixture, START, SHIFT
from v06_strings import score
from v06_challenge import changes
from v06_receipt import pairs
from v06_sound_storage import save_raw
from v06_summary import split
from v06_entries import settings
from v06_matrix import plan
from v06_release import adapt
from native.v06c import stage
from v05_freeze import TRIALS


def ref(*notes):
    material = []
    for i,(note, start, stop) in enumerate(notes):
        material.append(dict(id='note-'+str(i), key=note, initial=float(note), on=start*MS,
                             lo=(start-2)*MS, hi=(start+2)*MS, off=stop*MS, offLo=stop*MS,
                             offHi=stop*MS, endType='gate', style='held', confidence='imposed'))
    return dict(card='N01', rate=RATE, frames=1500*MS, notes=material, split='development-derivative')


def trace(*spans):
    events = []
    for i, (key, a, b) in enumerate(spans):
        events.append([a*MS,0,2+i,key,80,10+i])
        if b is not None:
            events.append([b*MS,1,2+i,key,0,10+i])
    return sorted(events)


class Scoring(unittest.TestCase):
    def test_held_id_is_not_replaceable(self):
        target = ref((36, 110, 1000))
        for spans, ok in [([(36,140,1010)], True),
                          ([(36,140,530),(36,535,1010)], False),
                          ([(36,140,1010),(55,501,720)], False),
                          ([(36,140,980)], False), ([(36,140,1100)], False),
                          ([(36,140,None)], False)]:
            row, _ = grade(target, trace(*spans), RATE, target['frames'])
            self.assertTrue(row['low'])
            self.assertEqual(row['clean'],ok)

    def test_octave_can_outlast_bass(self):
        for key in (48,55):
            for first,second in ((760,1200),(1200,760)):
                target = ref((36,100,first),(key,310,second))
                good = trace((36,121,first+8),(key,330,second+8))
                row, _ = grade(target, good, RATE, target['frames'])
                self.assertTrue(row['high30'] and row['clean'])
                none, _ = grade(target, trace((36,121,first+8)), RATE, target['frames'])
                self.assertFalse(none['clean'] or none['high80'])

    def test_slow_attack_still_misses(self):
        target = ref((36,200,1000))
        row, _ = grade(target, trace((36,310,1010)), RATE, target['frames'])
        self.assertEqual((row['low'],row['extras'],row['clean']),(False,1,False))

    def test_alternate_end_changes_the_required_voice_count(self):
        for stay in (False, True):
            target=ref((36,100,1200),(55,440,570 if stay else 512),(60,512,850))
            for ring in (False,True):
                event=trace((36,125,1210),(55,460,575 if ring else 516),(60,530,860))
                row,_ = score(target,event,RATE,target['frames'])
                self.assertTrue(row['prior'] and row['present'] and row['low'])
                self.assertEqual(row['kept46'],ring)
                self.assertEqual(row['clean46'],stay == ring)

    def test_same_mixture_until_the_harmonic_change(self):
        # A shaped deterministic test vector with precomputed component.
        from v06_sustain import END
        v=np.linspace(-.08,.11,END)
        n=ref((36,START//MS,1200))['notes'][0]
        n['curve']=[]
        with patch('v06_sustain.component', return_value=(v,n,-v,.9)):
            u,_ = mixture(0,2,False,'plain')
            w,_ = mixture(0,2,False,'quick')
        np.testing.assert_array_equal(u[:SHIFT+1],w[:SHIFT+1])
        self.assertGreater(abs(u-w).max(),.05)


class Separation(unittest.TestCase):
    def test_both_rate_and_signal_must_agree(self):
        a=dict(flags=CLARITY,rate=RATE,pcm='clip')
        b=dict(a,flags=None)
        self.assertEqual(split([a,b]), [[a],[b]])
        for wrong in (dict(b,rate=44100),dict(b,pcm='other'),a,dict(b,flags=123)):
            with self.assertRaises(ValueError):
                pairs([a,wrong],1,'diagnostic')

    def test_only_development_inputs(self):
        with self.assertRaises(ValueError):
            source('unlisted')
        old,*_ = settings('dev')
        new,*_ = settings('check')
        for card in new:
            self.assertFalse(set(old[card]) & set(new[card]))
        self.assertEqual(len(list(changes('solo'))),240)
        self.assertEqual(len(list(changes('pairs'))),384)

    def test_grid_covers_previous_regressions(self):
        full = plan()
        selected = [k for group in ('takes','rapid','strings','chords','texture')
                    for k in full[group]]
        self.assertEqual(len(selected),len(set(selected)))
        self.assertEqual(set(selected),set(TRIALS))
        for group in ('takes','check','rapid','strings','texture','experiments','chords'):
            for task in full[group].values():
                self.assertNotIn('receiver',task['line'])
                self.assertNotIn('suite.py clock ',task['line'])
                self.assertNotIn('v06_host.py',task['line'])
        for name in ('strings','entries','challenge','overtones','touch','repick'):
            text=Path('bench/v06_'+name+'.py').read_text(encoding='utf8')
            self.assertEqual(text, adapt(name, text))

    def test_release_diff_cannot_be_applied_twice(self):
        src = Path('native/v06/dyad.hpp').read_text(encoding='utf8')
        corrected = stage.replace(src,stage.OLD,stage.NEW)
        self.assertEqual(stage.replace(corrected,stage.NEW,stage.OLD),src)
        with self.assertRaises(ValueError):
            stage.replace(corrected,stage.OLD,stage.NEW)

    def test_complete_takes_retained_for_both_trackers(self):
        for name in ('Focus','Clarity'):
            for card in ('P01','P02','P03','P04','P05'):
                self.assertTrue(save_raw('sound',f'48000-64-{card}-{name}-1'))
                self.assertFalse(save_raw('sound',f'44100-64-{card}-{name}-1'))
            self.assertTrue(save_raw('alignment','128-'+name))
            self.assertFalse(save_raw('alignment','0-'+name))


if __name__ == '__main__':
    unittest.main()
