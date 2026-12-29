"""Local invariant checks, without a DAW, recordings or a plugin installation."""
import unittest
from unittest.mock import patch

import numpy as np

from v04_alignment import shifted
from v04_clock import event_key
from v04_contacts import trace
from v04_dynamics import same_events, stats, triples
from v04_eval import MS, RATE, REASONS, ON, folder, source
from v04_initial import first, summary
from v04_protect import score_at
from v04_review import changes
from v04_sound import live
from v04_varied import results, varied
from v04_wire import CARDS, ends, at_end
from native.v04 import stage


def ref(bass):
    notes = []
    for i, (start, end, key) in enumerate(((40, 300, 36), (150, 240, 60))):
        if i == 0 and not bass:
            continue
        a, b = start * MS, end * MS
        notes.append(dict(id=str(i), key=key, initial=key, on=a, lo=a, hi=a, off=b, offLo=b,
                          offHi=b, style='test', endType='gate', copy=(-1 if i == 0 else 1)))
    return dict(card='P04', split='development-derivative', rate=RATE, notes=notes,
                source='unit', bass=bass, frames=400 * MS)


class FirstAttack(unittest.TestCase):
    def test_render_offset_moves_all_windows_and_preserves_original(self):
        original = ref(False)
        original['notes'][0].update(transient=7401, stableProbe=8300)
        placed = shifted(original, 128)
        self.assertEqual(placed['frames'], original['frames'] + 128)
        self.assertEqual(original['notes'][0]['on'], 150 * MS)
        for name, value in original['notes'][0].items():
            times = ('lo', 'on', 'hi', 'offLo', 'off', 'offHi', 'transient', 'stableProbe')
            self.assertEqual(placed['notes'][0][name], value + 128 if name in times else value)
        for probe, prefix in [(dict(original, rate=44100), 128), (dict(original, card='B01'), 0),
                              (original, -1), (original, 123)]:
            with self.assertRaises(ValueError):
                shifted(probe, prefix)

    def test_pitch_bend_is_per_channel_and_first_start_wins(self):
        setup = dict(rate=RATE, pitch=36, frames=20000, offset=0)
        start = [12479, 0, 2, 36, 80, 1]
        bend = [12479, 2, 2, 8192 + 176, 0, 1]
        self.assertFalse(first([bend, start, [12900, 0, 3, 36, 80, 2]], setup)['correct'])
        bend[2] = 3
        self.assertTrue(first([bend, start], setup)['by40'])
        bend[2] = 2
        bend[3] = 8192 + 85
        self.assertTrue(first([bend, start], setup)['correct'])
        bend[3] += 1
        self.assertFalse(first([bend, start], setup)['correct'])

    def test_count_all_and_charge_boundary(self):
        setup = dict(rate=RATE, pitch=36, frames=20000, offset=0)
        def observation(t, offset=0):
            return first([[t-1, 0, 2, 36, 80, 1]], dict(setup, offset=offset))
        # 11520 samples = 240 ms including both 64-sample blocks.
        a, b = observation(11392), observation(11392, 1)
        self.assertTrue(a['by40'])
        self.assertEqual(a['ms'], -10)
        self.assertFalse(b['by80'])
        silent = first([], setup)
        z = summary([a, b, silent, observation(16000)])
        self.assertEqual((z['n'], z['silent'], z['by80'], z['median']), (4, 1, 1, -10))

    def test_both_clocks_check_the_same_input(self):
        r = ref(False)
        rows = [[155*MS-1, 0, 2, 60, 90, 1], [240*MS-1, 1, 2, 60, 0, 1]]
        s = score_at(r, rows, r['frames'], 0, RATE)
        self.assertEqual((s['tp'], s['open']), (1, 0))
        lo = [[int(t*44100/RATE), *rest] for t, *rest in rows]
        other = score_at(r, lo, 17640, 0, 44100)
        self.assertEqual((other['tp'], other['open']), (1, 0))
        self.assertLess(abs(other['matched'][0]['ms'] - s['matched'][0]['ms']), 2)
        for sr, offset in ((96000, 0), (RATE, -1), (RATE, r['frames'])):
            with self.assertRaises(ValueError):
                score_at(r, rows, r['frames'], offset, sr)


class Separation(unittest.TestCase):
    def test_clean_requires_both_original_voices_without_extras(self):
        r = ref(True)
        wire = [[47*MS, 0, 2, 36, 90, 1], [158*MS, 0, 3, 60, 75, 2],
                [240*MS, 1, 3, 60, 0, 2], [300*MS, 1, 2, 36, 0, 1]]
        def evaluate(events):
            return results(r, sorted(events), RATE, r['frames'])[0]
        clean = evaluate(wire)
        self.assertEqual((clean['clean'], clean['repeats'], clean['kept']), (1, 1, 1))
        for changed in (wire[1:3], wire + [[160*MS, 0, 4, 51, 80, 3], [205*MS, 1, 4, 51, 0, 3]],
                        wire + [[160*MS, 2, 2, 8500, 0, 1], [220*MS, 2, 2, 8192, 0, 1]]):
            bad = evaluate(changed)
            self.assertEqual((bad['by30'], bad['clean']), (1, 0))

    def test_reject_non_development_and_non_sample_arms(self):
        for c in ('N03', 'N04', 'N05', 'B01', 'R01', 'N07', '../P04'):
            with self.assertRaises(ValueError):
                source(c)
        for s in ('..', 'folder/trial', '', 'C:\\tmp'):
            with self.assertRaises(ValueError):
                folder(s)
        with self.assertRaises(ValueError):
            varied((dict(card='P04', split='reserve'), None, None),
                   (dict(card='N01', split='development'), None, None), 62, True)

    def test_contact_reconciliation(self):
        self.assertEqual(len(REASONS), 20)
        self.assertFalse(ON & {4, 5, 6, 9, 14, 19})
        wire = [[10, 0, 2, 62, 70, 3], [200, 1, 2, 62, 0, 3]]
        with patch('v04_contacts.replay', return_value=({'events':wire}, b'10,12,3,2,62,0,0,1\n')):
            z = trace(None, np.zeros(300), RATE, 0, None)
            self.assertEqual(z['reasons'], {'Repeated pitch':1})
            wire[1][2] = 4
            with self.assertRaises(ValueError):
                trace(None, np.zeros(300), RATE, 0, None)


class Velocity(unittest.TestCase):
    def test_velocity_switch_cannot_move_an_event(self):
        base = [[3, 0, 2, 36, 77, 1]]
        self.assertEqual(same_events(base, [[3, 0, 2, 36, 67, 1]]), 1)
        for i in range(6):
            changed = base[0].copy()
            changed[i] = 0 if i == 4 else changed[i] + 1
            with self.assertRaises(ValueError):
                same_events(base, [changed])
        with self.assertRaises(ValueError):
            same_events(base, [])
        with self.assertRaises(ValueError):
            same_events([[4, 2, 3, 8192, 0, 2]], [[4, 2, 3, 8195, 0, 2]])

    def test_spread_retains_zeroes_as_missing(self):
        box = dict(matched=[dict(hit=bool(v), velocity=v) for v in (70, 68, 72, 0, 99, 80)])
        r = stats(triples(box))
        self.assertEqual((r['n'], r['meanRange'], r['meanFirstBias']), (1, 4, 0))
        self.assertEqual(stats(np.zeros((2, 3))), dict(n=0))


class Integration(unittest.TestCase):
    def test_product_and_fallback_are_distinct(self):
        orig = (stage.BASE/'api.hpp').read_text(encoding='utf8')
        out = stage.prepare('api.hpp', orig)
        for word in ('PitchtoMidiEngine v0.4', '0.4.0', '0x504d4504', 'Articulate',
                     'Rapid (v0.3)', stage.uid(stage.IDENTITY)):
            self.assertIn(word, out)
        self.assertNotIn(stage.uid(stage.rapid.IDENTITY), out)
        self.assertEqual(live.MODULE, stage.MODULE)
        self.assertNotEqual(stage.STATE, stage.rapid.STATE)
        with self.assertRaises(ValueError):
            stage.prepare('api.hpp', orig+orig)
        with self.assertRaises(ValueError):
            stage.stage('../v04-escape')

    def test_schedules_and_ids(self):
        self.assertEqual(set(CARDS), {'P01', 'P02', 'P03', 'P04', 'P05'})
        for w in (-1, 0, 32, 64, 128, 256):
            ticks = ends(915, w)
            self.assertTrue((np.diff(ticks) > 0).all())
            self.assertEqual(ticks[-1], 915)
            wire = [[0, 0, 2, 36, 90, 1], [914, 1, 2, 36, 0, 1]]
            mapped = list(at_end(wire, ticks, 44100))
            self.assertTrue(all(a <= b for a, b, *_ in mapped))
            self.assertEqual(event_key(mapped[1])[-2], 1)
        self.assertEqual(event_key([0, 0, 2, 3, 8192, 0, 2, 0])[-2], -1)

    def test_review_delta_includes_fully_missed_attacks(self):
        m = dict(hit=False)
        h = dict(hit=True, beforeOff=True, ms=30)
        self.assertEqual(changes([m, h, h, m], [h, m, h, m])[30],
                         dict(kept=1, lost=1, gained=1, neither=1))
        with self.assertRaises(ValueError):
            changes([h], [])


if __name__ == '__main__':
    unittest.main()
