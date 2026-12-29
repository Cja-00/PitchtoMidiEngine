"""Local development guardrails without reading private takes or installed modules."""
import unittest
from unittest.mock import patch

import numpy as np
import v05_balance as balance
import v05_frets as frets
import v05_held as held
import v05_motion as mo
import v05_stops as stops
import v05_pairs as pairs
import v05_intervals as intervals
import v05_returns as returns
import v05_damping as damping
import v05_texture as texture
import v05_layers as layers
import v05_handoff as handoff
import v05_chord_motion as chord_motion
import v05_suite as suite
import v05_swaps as sw
from native.v05 import stage
from v05_eval import ARTICULATE, DEV, FAST, CONTROL, folder, source
from v05_signal import harmonic_views, window


class SeparateCandidate(unittest.TestCase):
    def test_shared_onset_preserves_the_same_pick_in_both_arms(self):
        from v05_summary import shared_onset
        self.assertEqual(shared_onset(0, 12, 6, 6), (0, 0))
        self.assertEqual(shared_onset(0, 12, 6, 5), (0, 1))
        self.assertEqual(shared_onset(0, 12, 5, 6), (-1, 0))
        self.assertEqual(shared_onset(4, 12, None, 4), (1, 1))
        self.assertEqual(shared_onset(4, 12, 12, None), (-1, 0))
        self.assertEqual(shared_onset(4, 4, 3, None), (-1, -1))
        self.assertEqual(shared_onset(4, 12, None, None), (0, 0))
        with self.assertRaises(ValueError):
            shared_onset(4, 3, 4, 6)

    def test_censored_end_requires_same_member_key_and_voice(self):
        from v05_last import ending
        prefix = [[10, 0, 2, 36, 102, 7]]
        off = [114, 1, 2, 36, 0, 7]
        bend = [111, 2, 2, 8192, 0, -1]
        match = dict(ch=2, rawKey=36, voice=7)
        self.assertEqual(ending(prefix+[bend, off], prefix, 100, match), 14)
        for wire in (prefix, [off], prefix+[off, off], prefix+[off, [120, 0, 2, 36, 98, 8]]):
            with self.assertRaises(ValueError):
                ending(wire, prefix, 100, match)
        for i, value in [(0,99), (0,48100), (2,3), (3,48), (5,9)]:
            changed = off.copy()
            changed[i] = value
            with self.assertRaises(ValueError):
                ending(prefix+[changed], prefix, 100, match)

    def test_uid_state_and_selections(self):
        def prepare(name):
            return stage.prepare(name, (stage.BASE / name).read_text(encoding='utf8'))
        api = prepare('api.hpp')
        for literal in ('PitchtoMidiEngine v0.5', '0.5.0', '0x504d4505', '"Clarity"',
                        '"Articulate (v0.4)"', stage.uid(stage.IDENTITY)):
            self.assertIn(literal, api)
        self.assertNotIn(stage.uid(stage.prior.IDENTITY), api)
        self.assertNotEqual(stage.prior.STATE, stage.STATE)
        self.assertNotEqual(stage.MODULE, stage.prior.MODULE)
        self.assertIn(stage.uid(stage.prior.IDENTITY), prepare('phase6-test.cpp'))
        self.assertIn('last[Algorithm]?articulateDefault:clarityDefault', prepare('plugin.cpp'))
        self.assertIn('selective?clarityDefault:articulateDefault', prepare('host-test.cpp'))
        self.assertEqual(ARTICULATE, 16777215)

    def test_only_dev_and_isolated_paths(self):
        self.assertEqual(set(FAST+CONTROL), set(DEV))
        for card in ('B01', 'N03', 'N04', 'N05', 'N07', 'R01', '../P02'):
            with self.assertRaises(ValueError):
                source(card)
        for directory in ('v04-articulate', '../v05-other', 'v05-', 'v05-aux/a'):
            with self.assertRaises(ValueError):
                stage.stage(directory)
        for n in ('', '..', '../v04-evidence', 'x\\y'):
            with self.assertRaises(ValueError):
                folder(n)
        with self.assertRaises(ValueError):
            suite.adapt('install')

    def test_runner_derivation_and_version_pin(self):
        previous = {'bench/v04_' + k + '.py': suite.sha(suite.HERE / ('v04_' + k + '.py'))
                    for k in suite.SUITES}
        with patch.object(suite, 'read', return_value=previous):
            for k in suite.SUITES:
                text = suite.adapt(k).decode()
                compile(text, k, 'exec')
                self.assertIn('from v05_eval', text)
                self.assertNotIn('v04-articulate', text)
            self.assertIn("v05-candidate-package/unpacked", suite.adapt('clock').decode())
            self.assertIn('ap.set_defaults(install=False)', suite.adapt('sound').decode())
            self.assertIn('v04-evidence/PlayerTakes/None', suite.adapt('levels').decode())
            self.assertIn('16777215', suite.adapt('spacing').decode())
            self.assertIn('((1 << 31) - 1) ^ (1 << 12)',suite.adapt('dynamics').decode())
            self.assertIn("('articulate', 'unadjusted', 'clarity')",suite.adapt('dynamics').decode())
            previous['bench/v04_clock.py'] = 'changed'
            with self.assertRaises(ValueError):
                suite.adapt('clock')


class RelativeLevel(unittest.TestCase):
    def fixture(self):
        bass = np.zeros(20, dtype='<f4')
        bass[4:6] = [.125, .25]
        line = np.zeros_like(bass)
        line[5:7] = [.125, .375]
        note = dict(key=36, excerpt=(0, 15), off=15, offLo=12)
        ref = {'notes': [note, {'id': 'upper'}]}
        return bass, line, ref

    def test_mix_keeps_bass_and_reference(self):
        bass, line, notes = self.fixture()
        low = ({'notes': [{'offLo': 16}]}, bass.copy())
        plan = [(line, {'notes': notes['notes'][1:]}), (bass+line, notes)]
        with patch.object(balance, 'varied', side_effect=plan):
            a, b = balance.mixtures(None, low, 62, [0, -12])
        np.testing.assert_array_equal(a[1], bass+line)
        np.testing.assert_allclose(b[1]-bass, line*10**(-12/20), atol=5.e-8)
        np.testing.assert_array_equal(bass, low[1])
        self.assertIs(a[2], b[2])

    def test_changed_control_or_clipping_stops_test(self):
        bass, line, notes = self.fixture()
        low = ({'notes': [{'offLo': 16}]}, bass)
        for clip in (True, False):
            y = line.copy()
            y[5] = 1 if clip else .125
            mix = bass + y if clip else y
            plan = [(y, {'notes': notes['notes'][1:]}), (mix, notes)]
            with patch.object(balance, 'varied', side_effect=plan), self.assertRaises(ValueError):
                list(balance.mixtures(None, low, 62, [0]))


class NeighbouringFrets(unittest.TestCase):
    def test_time_origin_and_gain(self):
        impulse = np.zeros(50000, np.float32)
        impulse[25000] = .25
        plain = frets.transform(impulse, 25000, None)
        self.assertTrue(np.array_equal(plain, impulse[13000:31720]))
        for shift in (1, 2, 7):
            kernel = frets.kernel(shift)
            edited = frets.transform(impulse, 25000, kernel)
            self.assertEqual(len(edited), 18720)
            self.assertEqual(np.argmax(np.abs(edited)), 12000)
            constant = frets.transform(np.full_like(impulse, .125), 25000, kernel)
            np.testing.assert_allclose(constant, .125, rtol=0, atol=2e-7)

    def test_speed_and_context(self):
        ramp = np.arange(50000, dtype=np.float64) / 50000.
        k = frets.kernel(5)
        y = frets.transform(ramp, 25000, k)
        self.assertAlmostEqual((y[16000] - y[8000]) * 50000. / 8000., 2. ** (5. / 12.), places=5)
        for weights in (None, k):
            for start in (50, 49990):
                with self.assertRaises(ValueError):
                    frets.transform(ramp, start, weights)
        with self.assertRaises(ValueError):
            frets.kernel(8)

    def test_tuning_and_octave(self):
        self.assertTrue({-.25, 0, .25, .75, 1, 1.25, 12}.issubset(frets.BOUNDARY))
        t = np.linspace(-.5, .5, 70001)
        for step in (-.25, .75, 12):
            v = frets.transform(t, 35000, frets.kernel(step))
            self.assertAlmostEqual(0, v[12000])
            self.assertAlmostEqual(2**(step/12.)/70, v[13000], places=6)
        with self.assertRaises(ValueError):
            frets.kernel(-1)

    def test_legato_deadline_and_fret_noise(self):
        setup = dict(frames=18720,rate=48000,offset=0,pitch=60.)
        strike = [[12000,0,2,60,64,1],[15400,1,2,60,0,1]]
        clean = frets.change_result(strike,setup,0)
        self.assertEqual((clean['by30'],clean['early'],clean['extra']),(1,0,0))
        noisy = [[9480,0,2,59,64,2],[9900,1,2,59,0,2]]+strike
        a = frets.change_result(noisy,setup,0)
        self.assertEqual((a['early'],a['by80']),(1,1))
        detuned = [[11990,2,2,8192+170,0,1]]+strike
        b = frets.change_result(detuned,setup,0)
        self.assertEqual((b['by80'],b['extra']),(0,1))
        totals = frets.change_totals([dict(clean,id='P01-037'),dict(a,id='P01-046')])
        self.assertEqual((totals['by30'],totals['before'],totals['after']),(1,1,1))

    def test_clipping_and_pitch(self):
        parent = (dict(id="x", key=36, initial=35.94, on=25000),
                  np.zeros(50000, np.float32), dict(reference="r"))
        rows = list(frets.packets([parent], 1, 44100, [0, 91]))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0]["frames"] - rows[0][0]["frames"], 91)
        self.assertEqual(rows[0][0]["key"], 37)
        self.assertAlmostEqual(rows[0][0]["pitch"], 36.94)
        parent[1][25000] = 1.
        with self.assertRaises(ValueError):
            list(frets.packets([parent], 0, 48000, [0]))


class ContinuousBacking(unittest.TestCase):
    def test_bounded_speed_change(self):
        t, semis = held.scan_time(144000)
        self.assertTrue(np.allclose(t[:40000], np.arange(40000)))
        self.assertAlmostEqual(semis.max(), 1.25)
        self.assertTrue(np.all(np.diff(t) >= 1 - 1.e-9))
        self.assertTrue(np.all(semis[-20000:] == 0))
        audio = np.full(156000, .125, dtype=np.float32)
        resampled = held.shifted(audio, t[::40] + 80)
        np.testing.assert_allclose(resampled, .125, rtol=0, atol=2.e-7)
        with self.assertRaises(ValueError):
            held.shifted(audio, t[:80])

    def test_translates_measured_curve(self):
        note = dict(id="hold", key=48, initial=48.1, lo=11940, on=12000, hi=12100,
                    offLo=157000, curve=[[12000,48.1],[30000,None],[38000,48.05]])
        data = (dict(split="development",notes=[note]), np.zeros(160000, np.float32), {})
        sound, plan = held.bed(data, 0, False, 144000)
        self.assertEqual(plan["on"], 9600)
        self.assertEqual(len(sound), plan["off"])
        self.assertIn(None, [v for t,v in plan["curve"]])
        self.assertEqual(plan["curve"][-1][1], 48.05)
        with self.assertRaises(ValueError):
            held.bed(data, 0, False, 156000)


class DampAndReturn(unittest.TestCase):
    @staticmethod
    def scenario(again=False, rate=48000, late=False, early=False, missing=False, wrong=False):
        # Test only event transport and grading. No waveform or player data.
        def label(name, on, off):
            return dict(id=name, key=48, initial=48., lo=on, on=on, hi=on, offLo=off, off=off,
                        offHi=off, endType="gate", style="held", curve=[[on,48.]])
        stop = 24000
        notes = [label("lower",4800,stop)]
        if again:
            notes.append(label("lower-again",stop,43200))
        ref = dict(rate=48000, card="P04", frames=48000, notes=notes, stop=stop, again=again)
        events = []
        def pair(key, on, off, ident, channel=2):
            events.append([on*rate//48000,0,channel,key,64,ident])
            events.append([off*rate//48000,1,channel,key,0,ident])
        pair(48,5400,stop+(4800 if late else -1440 if early else 480),1)
        if again and not missing:
            pair(48,stop+1440,43900,2)
        if wrong:
            pair(61,stop+640,stop+1220,3,3)
        return stops.measure(ref,sorted(events),rate,rate)[0]

    def test_stop_checks_both_sides(self):
        for rate in (44100,48000):
            with self.subTest(rate=rate):
                self.assertTrue(self.scenario(rate=rate)["clean"])
                self.assertFalse(self.scenario(rate=rate,late=True)["stop"])
                self.assertFalse(self.scenario(rate=rate,early=True)["kept"])

    def test_new_id_requires_clean_attack(self):
        for rate in (44100,48000):
            with self.subTest(rate=rate):
                self.assertTrue(self.scenario(True,rate)["clean"])
                self.assertFalse(self.scenario(True,rate,missing=True)["repeat"])
                self.assertFalse(self.scenario(True,rate,wrong=True)["clean"])


class IntervalControls(unittest.TestCase):
    def test_only_real_pair_and_same_voices(self):
        # Two known IDs at all three checkpoints. Replacement at the
        # middle one leaves the pitches right but continuity wrong.
        meta = dict(cues=[dict(key=36,at=4800),dict(key=48,at=14400)],frames=48000)
        events = [[4800,0,2,36,84,1],[14400,0,3,48,73,2],
                  [44500,1,3,48,0,2],[45600,1,2,36,0,1]]
        row, _ = pairs.assess(meta,events,48000,48000)
        self.assertTrue(row['same'])
        self.assertFalse(row['open'])
        row, _ = pairs.assess(meta,[evt for evt in events if evt[2]==2],48000,48000)
        self.assertFalse(row['first'])
        changed = events[:2]+[[23000,1,3,48,0,2],[23000,0,3,48,71,3],
                             [44500,1,3,48,0,3],events[-1]]
        row, _ = pairs.assess(meta,changed,48000,48000)
        self.assertTrue(row['first'] and row['both'] and row['later'])
        self.assertFalse(row['same'])
        with self.assertRaises(ValueError):
            pairs.assess(dict(meta,frames=26000),events,48000,48000)

    def test_labels_cross_attack_without_overlap_in_old_envelope(self):
        def source_for(key):
            notes = [dict(id='sample'+str(key),key=key,initial=float(key),
                          lo=11800,on=12000,hi=12200,offLo=140000,
                          curve=[[12000,float(key)]])]
            return dict(split='development',notes=notes),np.zeros(150000,np.float32),{}
        data = {'N01':source_for(36),'N02':source_for(48)}
        x, ref = intervals.pair(data,0,'repick',('N02',0),0)
        old,new,upper = ref['notes']
        self.assertEqual(old['off'],new['on'])
        self.assertEqual(upper['on']-new['on'],16*48)
        self.assertEqual(len(x),ref['frames'])
        self.assertFalse(x.any())
        with self.assertRaises(ValueError):
            intervals.pair(data,0,'return',('N01',0),0)
        with self.assertRaises(ValueError):
            intervals.pair(data,0,'unknown',None,0)

    def test_source_strikes_for_interval_controls(self):
        used = set()
        upper = set()
        for name in ('original','varied','extension'):
            rows = intervals.variants(name)
            r1 = {a for a,_,_ in rows}
            r2 = {b for _,b,_ in rows}
            self.assertEqual(r1,r2)
            self.assertFalse(used & r1)
            used |= r1
            h = {trial for _,_,chords in rows for trial in chords}
            self.assertFalse(upper & h)
            upper |= h
            for a,b,_ in rows:
                self.assertEqual(a==b, name=='original')
        self.assertEqual(used,set(range(15)))
        self.assertEqual(sorted(i for n,i in upper if n=='N02'),list(range(12)))
        with self.assertRaises(ValueError):
            intervals.variants('unidentified')

    def test_sustained_low_id_and_two_real_picks(self):
        def sample(key):
            n = dict(id=str(key),key=key,initial=float(key),lo=11800,on=12000,
                     hi=12200,offLo=140000,curve=[[12000,float(key)]])
            return dict(split='development',notes=[n]),np.zeros(150000,np.float32),{}
        data = {'N01':sample(36),'N02':sample(55)}
        mix, ref = returns.sequence(data,0,('N02',0),-9,62)
        bass,high,again = ref['notes']
        self.assertEqual(high['off'],again['on'])
        self.assertEqual(bass['off']-again['off'],195*48)
        self.assertFalse(mix.any())
        a,b = high['on']+480,again['on']+480
        events = [[bass['on']+1200,0,2,36,90,1],[a,0,3,55,50,2],
                  [b,1,3,55,0,2],[b,0,3,55,50,3],
                  [again['off']+720,1,3,55,0,3],[bass['off']+1600,1,2,36,0,1]]
        clean,_ = returns.evaluate(ref,events,len(mix),48000)
        self.assertTrue(clean['clean'] and clean['first'] and clean['again'])
        lost,_ = returns.evaluate(ref,events[:2]+[[again['off']+720,1,3,55,0,2],events[-1]],len(mix),48000)
        self.assertTrue(lost['kept'])
        self.assertFalse(lost['clean'])
        self.assertFalse(lost['again'])
        with self.assertRaises(ValueError):
            returns.sequence(data,0,('N02',0),-9,7)

    def test_upper_mute_is_checked_against_a_hold_with_the_same_prefix(self):
        def sample(key, amplitude):
            n = dict(id=str(key),key=key,initial=float(key),lo=11800,on=12000,
                     hi=12200,offLo=140000,curve=[[12000,float(key)]])
            return dict(split='development',notes=[n]),np.full(150000,amplitude,np.float32),{}
        data = {'N01':sample(36,.01),'N02':sample(48,.04),'P05':sample(48,.02)}
        cases = {}
        for gate in damping.GATES:
            end = intervals.ATTACK+gate*48
            cases[gate] = returns.sequence(data,0,('N02',0),0,94,stop_at=end,next_high=('P05',0))
        y, keep = cases[525]
        for gate in damping.GATES[:-1]:
            x, mute = cases[gate]
            n = intervals.ATTACK+(gate-8)*48
            np.testing.assert_array_equal(x[:n],y[:n])
            self.assertGreater(np.max(abs(x[n+384:n+900]-y[n+384:n+900])),.01)
            bass, first, second = keep['notes']
            v, w = first['on']+960, second['on']+960
            for off in (mute['notes'][-1]['off']+960,bass['off']+960):
                events = [[bass['on']+1440,0,2,36,90,1],[v,0,3,48,90,2],[w,1,3,48,0,2],
                          [w,0,3,48,90,3],[off,1,3,48,0,3],[bass['off']+1104,1,2,36,0,1]]
                for ref in (mute,keep):
                    value,_ = returns.evaluate(ref,events,len(x),48000)
                    self.assertEqual(value['clean'],off==ref['notes'][-1]['off']+960)
        with self.assertRaises(ValueError):
            returns.sequence(data,0,('N02',0),0,94,stop_at=intervals.ATTACK+1)
        with self.assertRaises(ValueError):
            returns.sequence(data,0,('N02',0),0,94,next_high=('N01',0))


class ContinuousMotion(unittest.TestCase):
    def test_constant_and_excursions(self):
        length = 60000
        start = 2400
        t, motion = mo.speed(length, start, 'flat')
        np.testing.assert_array_equal(t, np.arange(length))
        self.assertFalse(motion.any())
        for name, (extent, ramp) in mo.PROFILES.items():
            t, y = mo.speed(length, start, name)
            np.testing.assert_array_equal(t[:start+1], np.arange(start+1))
            self.assertTrue((np.diff(t) > 0).all())
            self.assertAlmostEqual(float(np.max(np.abs(y))), abs(extent), places=8)
            self.assertAlmostEqual(y[-1], 0., places=8)
            if name != 'vibrato':
                j = start + 48*(ramp+30)
                self.assertAlmostEqual(t[j+1]-t[j], 2**(extent/12.), places=8)
        for origin in (-1, length-5000):
            with self.assertRaises(ValueError):
                mo.speed(length, origin, 'step')

    def test_delayed_or_replaced_voice(self):
        n = dict(initial=55., curve=[[0,55.],[2400,56.],[4800,55.]])
        times = np.arange(0, 6000, 240)
        v = dict(on=0, off=6200, points=n['curve'])
        m = dict(seq=1, hit=True)
        d, ok = mo.examine(n, m, {1:v}, times)
        self.assertTrue(ok.all() and d['kept'])
        d, ok = mo.examine(n, m, {1:dict(v,off=2400), 2:dict(v,on=2400)}, times)
        self.assertEqual(d['ok'], 10)
        self.assertFalse(d['kept'])
        d, ok = mo.examine(n, m, {1:dict(v,points=[[0,55.],[3120,56.],[5520,55.]])}, times)
        self.assertEqual(d['ok'], len(times)-6)
        self.assertTrue(d['kept'])
        d, ok = mo.examine(n, dict(hit=False), {}, times)
        self.assertEqual(d['ok'], 0)
        self.assertEqual(d['n'], len(times))
        self.assertFalse(d['kept'] or ok.any())

    def test_staggered_mutes(self):
        source = np.full(mo.STOP, .15, dtype=np.float32)
        note = dict(on=200*48, off=mo.STOP, curve=[[200*48,36.],[mo.STOP-10,36.]])
        end = mo.START+137*48
        short, target = mo.trim(source, note, 0, end)
        self.assertEqual((len(short),short[-1],len(target['curve'])),(end,0.,1))
        self.assertTrue((source==np.float32(.15)).all())
        self.assertEqual(len(note['curve']),2)
        self.assertEqual(target['offLo'], end-8*48)
        with self.assertRaises(ValueError):
            mo.trim(source, note, 0, note['on'])
        with self.assertRaises(ValueError):
            mo.part({}, 'sustain55', 0, 'fast', 6)
        upper = dict(on=mo.HIGH+200*48, off=mo.STOP, initial=64.)
        ref = dict(first=0, notes=[target,upper])
        score = dict(matched=[dict(hit=True, seq=1), dict(hit=True, seq=2)], fp=0, open=0)
        bass = dict(on=note['on'], off=end+480, points=note['curve'])
        other = dict(on=upper['on'], off=mo.STOP, points=[[upper['on'],64.]])
        passed = mo.separation(ref, score, {1:bass,2:other})
        self.assertTrue(passed['passed'])
        self.assertEqual(passed['after'],passed['afterN'])
        ringing = mo.separation(ref, score, {1:dict(bass, off=end+6000),2:other})
        self.assertFalse(ringing['released'] or ringing['passed'])
        self.assertLess(ringing['after'],ringing['afterN'])
        missing = mo.separation(ref, score, {1:bass,2:dict(other,off=end)})
        self.assertFalse(missing['remaining'] or missing['passed'])
        self.assertEqual(missing['after'], 0)
        replaced = mo.separation(ref, dict(score,fp=1), {1:bass,2:other})
        self.assertFalse(replaced['passed'])

    def test_only_distinct_pairs(self):
        default = list(mo.arrangements(mo.SOURCES, mo.PLACES, ['natural36'], 0))
        self.assertEqual(len(default),16)
        pairs = list(mo.arrangements(mo.SOURCES, ('upper','lower'), list(mo.SOURCES)[1:], 0))
        self.assertEqual(len(pairs),16)
        self.assertEqual(len(set(pairs)),16)
        self.assertTrue(all(mo.SOURCES[a][2] > mo.SOURCES[b][2] for a, _, b in pairs))
        changed = list(mo.arrangements(mo.SOURCES, ('lower',), ['sustain48'], 1))
        self.assertEqual(changed, [('natural55', 'lower', 'sustain48')])

    def test_rejected_parent(self):
        bad = {'P05':(dict(split='development', notes=[dict(key=36)]), None, None)}
        with self.assertRaises(ValueError):
            mo.part(bad, 'sustain48', mo.HIGH, 'fast')


class EarlyPairs(unittest.TestCase):
    def parts(self):
        out = {}
        for name in ('natural48','sustain55'):
            note = dict(id=name, key=mo.SOURCES[name][2], initial=float(mo.SOURCES[name][2]),
                        on=sw.FIRST+71, lo=sw.FIRST+70, hi=sw.FIRST+86, curve=[])
            take = np.linspace(-.06, .14, 40000, dtype='<f4')
            out[name] = (take,note,71)
        return out

    def test_same_prefix_and_different_gates(self):
        parts = self.parts()
        original = parts['natural48'][0].copy()
        (held_a, a), (cut_b, b) = sw.cases(parts, 'natural48','sustain55',60,-6)
        t = sw.FIRST + 60*48
        self.assertEqual(a['notes'][1]['on'],t)
        self.assertEqual(a['notes'][1],b['notes'][1])
        self.assertEqual(b['notes'][0]['off'],t)
        self.assertEqual(a['notes'][0]['off'],t+sw.TAIL)
        np.testing.assert_array_equal(held_a[:t-8*48], cut_b[:t-8*48])
        self.assertGreater(np.max(abs(held_a-cut_b)),.01)
        np.testing.assert_array_equal(parts['natural48'][0],original)
        with self.assertRaises(ValueError):
            list(sw.cases(parts,'natural48','sustain48',60,-6))
        with self.assertRaises(ValueError):
            list(sw.cases(parts,'natural48','sustain55',1,-6))

    def test_later_gate_needs_the_original_id_and_a_real_stop(self):
        (_, _), (_, ref) = sw.cases(self.parts(), 'natural48', 'sustain55', 78, 0, 97)
        u = sw.FIRST + 12 * 48
        v = ref['notes'][1]['on'] + 12 * 48
        w = ref['notes'][0]['off']
        end = ref['notes'][1]['off'] + 4 * 48
        self.assertEqual(w, v + 85 * 48)
        # Requests get aligned to the next available 64-frame callback.
        # Judge the delivered end, including either side of each bound.
        for shift, good in [(-16, False), (-10, True), (77, True), (80, False)]:
            events = [[u,0,2,48,90,1], [v,0,3,55,88,2],
                      [w+shift*48,1,2,48,0,1], [end,1,3,55,0,2]]
            result, _ = sw.evaluate(ref, events, 48000, ref['frames'])
            self.assertTrue(result['second'] and result['prior'])
            self.assertEqual(result['target'], good)
            self.assertEqual(result['clean'], good)
        with self.assertRaises(ValueError):
            list(sw.cases(self.parts(), 'natural48', 'sustain55', 78, 0, -1))

    def test_later_pair_prefix_and_onset_do_not_move(self):
        for d in sw.RELEASES[1:]:
            (a, first), (b, other) = sw.cases(self.parts(), 'natural48', 'sustain55', 60, -12, d)
            t = sw.FIRST + (60+d)*48
            self.assertEqual(first['notes'][1], other['notes'][1])
            self.assertEqual(other['notes'][0]['offLo'], t-8*48)
            np.testing.assert_array_equal(a[:t-8*48], b[:t-8*48])
            self.assertGreater(float(np.max(np.abs(a[t:t+160]-b[t:t+160]))), .001)

    def test_distinct_held_and_stopped_ids(self):
        (_, a), (_, b) = sw.cases(self.parts(),'natural48','sustain55',78,0)
        u = sw.FIRST + 12*48
        v = a['notes'][1]['on'] + 12*48
        w = a['notes'][1]['off'] + 5*48
        for release, together in [(w, True), (v-100, False)]:
            events = sorted([[u,0,2,48,90,1],[v,0,3,55,88,2],
                             [release,1,2,48,0,1],[w+2,1,3,55,0,2]])
            for ref in (a,b):
                score = sw.evaluate(ref,events,48000,ref['frames'])[0]
                self.assertEqual(score['clean'],ref['together']==together)
                self.assertTrue(score['prior'] and score['second'])
            if together:
                split = sorted([*events, [v+960,1,2,48,0,1], [v+965,0,2,48,90,3]])
                split[-2][-1] = 3
                score = sw.evaluate(a,split,48000,a['frames'])[0]
                self.assertFalse(score['target'])
                self.assertFalse(score['clean'])


class ChordAndBass(unittest.TestCase):
    @staticmethod
    def inputs():
        def source_for(card, keys):
            notes = []
            for i, key in enumerate(keys):
                notes.append(dict(id=f'{card}-{i}', key=key, initial=float(key), style='test',
                                  lo=11900, on=12000, hi=12100, offLo=108000,
                                  group='chord-1', curve=[[12000,float(key)]]))
            ref = dict(card=card, split='development', notes=notes)
            return ref, np.zeros(110000,np.float32), {}
        return dict(P02=source_for('P02', (48,55,64,71)), N01=source_for('N01',(36,36)))

    def test_prefixes_and_negative(self):
        data = self.inputs()
        keep, cut = [list(texture.mixes(data,1,[(0,1)],[0],[0,94],u)) for u in (None,145)]
        self.assertEqual(len(keep), 3)
        for (x,r), (y,s) in zip(keep, cut, strict=True):
            self.assertTrue(np.array_equal(x[:s['stop']-384], y[:s['stop']-384]))
            self.assertLess(s['stop'], r['stop'])
            self.assertEqual(s['notes'][4:], r['notes'][4:])
        self.assertEqual(len(keep[0][1]['notes']), 4)
        with self.assertRaises(ValueError):
            list(texture.mixes(data,1,[(0,1)],[0],[94],11))
        data['N01'][0]['notes'][1]['key'] = 48
        with self.assertRaises(ValueError):
            list(texture.mixes(data,1,[(0,1)],[0],[94]))

    def test_replacing_upper_does_not_count_as_continuity(self):
        # Scripted metrology events only. The last two IDs are separate
        # attacks under a sustained chord, with one deliberately merged.
        data = self.inputs()
        _, r = list(texture.mixes(data,1,[(0,1)],[0],[94]))[-1]
        events = []
        for i,n in enumerate(r['notes']):
            channel = 2+min(i,4)
            events += [[n['on']+320,0,channel,n['key'],90,i+1],
                       [n['off']+128,1,channel,n['key'],0,i+1]]
        def check(trace):
            return texture.evaluate(r,sorted(trace),r['frames'],48000)[0]
        good = check(events)
        self.assertTrue(good['clean'] and good['second'])
        self.assertEqual(good['kept'],4)
        lost = [v[:] for v in events if v[-1]!=6]
        lost[-1][0] = events[-1][0]
        self.assertFalse(check(lost)['clean'])
        swapped = [v[:] for v in events]
        at = r['target']+480
        swapped[1][-1] = 7
        result = check(swapped+[[at,1,2,48,0,1],[at+16,0,2,48,90,7]])
        self.assertEqual(result['prior'],4)
        self.assertEqual(result['kept'],3)
        self.assertFalse(result['clean'])


class IndividualMutes(unittest.TestCase):
    def inputs(self):
        result = {}
        for name,count in (('P01',95),('N02',4),('N01',9),('P05',3)):
            items = [dict(off=0) for _ in range(count)]
            result[name] = dict(card=name,split='development',notes=items), np.zeros(82000,np.float32), {}
        source = [x for _,voices in layers.LAYERS for x in voices]
        source.extend(x for x in layers.ROOTS.values() if x)
        for name,i,key in source:
            result[name][0]['notes'][i].update(id=f'{name}-{i}',key=key,initial=float(key),
                                              lo=11900,on=12000,hi=12100,offLo=81000)
        return result

    def test_levels_prefix_and_releases(self):
        data = self.inputs()
        with self.assertRaises(ValueError):
            layers.layers(data,1,'light','42')
        for group in (1,2,3):
            for root in layers.ROOTS:
                for mute in layers.MUTES:
                    x,r = layers.layers(data,group,root,mute)
                    self.assertEqual(len(x),r['frames'])
                    self.assertEqual(sum(n['off']==r['early'] for n in r['notes']),
                                     {'all':4,'below':3,'ring':0}.get(mute,1))
                    self.assertEqual(len(r['notes']),4+int(root!='room'))
        data['P01'][0]['notes'][22]['off'] = 11999
        with self.assertRaises(ValueError):
            layers.layers(data,1,'strong','all')

    def test_alternate_roots(self):
        data = self.inputs()
        data.update(P02=ChordAndBass.inputs()['P02'])
        first,head = layers.recorded(data,1,'F2','ring')
        second,tail = layers.recorded(data,1,'F2','all')
        self.assertEqual(head['notes'][-1]['key'],41)
        self.assertEqual(head['notes'][-1],tail['notes'][-1])
        stop = tail['early']-384
        self.assertTrue(np.array_equal(first[:stop],second[:stop]))
        self.assertNotEqual(head['notes'][0]['off'],tail['notes'][0]['off'])
        with self.assertRaises(ValueError):
            layers.recorded(data,1,'room','81')

    def test_moving_and_unmoved_identities(self):
        data = self.inputs()
        for name in data:
            for n in data[name][0]['notes']:
                if 'on' in n:
                    n['offLo'] = 81700
        trials = list(chord_motion.mixes(data,1,'strong',('flat','rise'),(64,)))
        (x,flat),(y,r) = trials
        self.assertTrue(np.array_equal(x[:r['start']], y[:r['start']]))
        self.assertEqual([n['id'] for n in r['notes']],[n['id'] for n in flat['notes']])
        events = []
        for i,n in enumerate(r['notes']):
            events.extend([[n['on']+320,0,i+2,n['key'],83,i+1],
                           [n['off']+160,1,i+2,n['key'],0,i+1]])
        def check(ref,trace):
            return chord_motion.evaluate(ref,sorted(trace),r['frames'],48000)[0]
        good = check(flat,events)
        self.assertEqual(good['kept'],5)
        self.assertEqual(good['good'],good['points'])
        fixed = check(r,events)
        self.assertEqual(fixed['other'],fixed['otherN'])
        self.assertLess(fixed['correct'],fixed['n'])
        bad = [e[:] for e in events]
        bad[3][0] = r['start']+4800
        lost = check(r,bad)
        self.assertLess(lost['other'],fixed['other'])
        self.assertEqual(lost['kept'],4)

    def test_every_subset_can_end(self):
        data = self.inputs()
        all_stops = set()
        original,base = layers.layers(data,2,'strong','ring')
        t = base['early']-384
        for m in layers.ALL_MUTES:
            x,r = layers.layers(data,2,'strong',m)
            self.assertTrue(np.array_equal(original[:t],x[:t]))
            cut = frozenset(n['key'] for n in r['notes'] if n['off']==r['early'])
            self.assertEqual(cut,{k for k in layers.KEYS if layers.muted(m,k)})
            self.assertEqual(r['notes'][-1],base['notes'][-1])
            all_stops.add(cut)
        self.assertEqual(len(all_stops),16)
        for gate in (117,226,293):
            x,r = layers.layers(data,2,'strong','keep55',gate)
            self.assertEqual(r['early']-r['target'],gate*48)
            self.assertTrue(np.array_equal(original[:r['early']-384],x[:r['early']-384]))
            self.assertEqual(r['gate'],base['gate'])
        with self.assertRaises(ValueError):
            layers.layers(data,1,'strong','keep48',420)
        with self.assertRaises(ValueError):
            layers.muted('keep36',48)

    def test_one_string_can_stop_alone(self):
        _,r = layers.layers(self.inputs(),1,'strong','81')
        events = []
        for i,n in enumerate(r['notes']):
            events.extend([[n['on']+320,0,i+2,n['key'],83,i+1],
                           [n['off']+160,1,i+2,n['key'],0,i+1]])
        def check(trace):
            return layers.evaluate(r,sorted(trace),r['frames'],48000)[0]
        good = check(events)
        self.assertTrue(good['clean'])
        self.assertEqual(good['ended'],4)
        self.assertEqual((good['uninterrupted'],good['correct']),(4,good['points']))
        # A twenty-millisecond pitch excursion between probes is audible
        # even if the original epoch returns in time for the next one.
        t = r['target']+80*48
        disturbed = check(events+[[t,2,2,8704,0,1],[t+20*48,2,2,8192,0,1]])
        self.assertEqual(disturbed['uninterrupted'],3)
        self.assertEqual(disturbed['steady'][0]['longest'],4)
        self.assertEqual(disturbed['points']-disturbed['correct'],4)
        self.assertTrue(disturbed['clean'])
        events[7][0] = r['stop']
        self.assertEqual(check(events)['changed'],1)
        self.assertFalse(check(events)['clean'])
        events[3][0] = r['early']
        self.assertEqual(check(events)['ringing'],1)

    def test_false_bass_in_negative(self):
        _,r = layers.layers(self.inputs(),1,'F2','81')
        bad = [[r['target']+1440,0,6,36,101,5],[r['gate']+160,1,6,36,0,5]]
        result,_ = layers.evaluate(r,bad,r['frames'],48000)
        self.assertTrue(result['falseC'])
        self.assertFalse(result['clean'])
        self.assertEqual(result['hits'],0)


class Handoff(unittest.TestCase):
    @staticmethod
    def data():
        data = ChordAndBass.inputs()
        notes = []
        for i in range(9):
            t = 5200+i*6300
            notes.append(dict(id=f'p-{i}', key=51, initial=51., style='test',
                              lo=t-60, on=t, hi=t+60, offLo=t+3500,off=t+3800,
                              offHi=t+3820,endType='gate',curve=[[t,51.]]))
        data['P03'] = (dict(card='P03',split='development',notes=notes),
                        np.zeros(62500,np.float32),{})
        return data

    @staticmethod
    def run_case(ref,delay=0,false=False,rate=48000):
        trace = []
        def add(t,k,ch,n,i):
            trace.append([t*rate//48000,k,ch,n,84 if k==0 else 0,i])
        for i,n in enumerate(ref['notes']):
            channel = min(7,2+i)
            add(n['on']+320,0,channel,n['key'],i+1)
            add(n['off']+160+(delay if i==4 else 0),1,channel,n['key'],i+1)
        if false:
            add(ref['join']+5200,0,6,36,28)
            add(ref['join']+8100,1,6,36,28)
        frames = ref['frames']*rate//48000
        return handoff.evaluate(ref,sorted(trace),frames,rate)[0]

    def test_continuous_release(self):
        data = self.data()
        _,ref = handoff.passage(data,1,'low','P03',0)
        for rate in (44100,48000):
            ok = self.run_case(ref,rate=rate)
            self.assertTrue(ok['clean'])
            self.assertEqual((ok['kept'],ok['prior'],ok['by30'],ok['first']),(5,5,8,1))
            stale = self.run_case(ref,rate=rate,delay=8700)
            self.assertEqual((stale['stale160'],stale['bass160'],stale['clean']),(1,1,False))
            self.assertEqual(stale['after160'],1)
            wrong = self.run_case(ref,rate=rate,false=True)
            self.assertEqual((wrong['falseBass'],wrong['fp'],wrong['clean']),(1,1,False))

    def test_overlap_and_keep(self):
        data = self.data()
        for gap,keep in ((-132,False),(-48,False),(0,True),(56,True)):
            _,ref = handoff.passage(data,1,'low','P03',gap,keep)
            self.assertEqual(ref['enter']-ref['join'],gap*48)
            self.assertEqual(ref['notes'][0]['off']-ref['join'],175*48 if keep else 0)
            self.assertTrue(self.run_case(ref)['clean'])
            if keep:
                stale = self.run_case(ref,delay=8700)
                self.assertEqual((stale['stale160'],stale['after80']),(1,0))
        for gap in (-48,18):
            with self.assertRaises(ValueError):
                handoff.passage(data,1,'room','P03',gap,True)
        data['P03'][0]['split'] = 'ineligible'
        with self.assertRaises(ValueError):
            handoff.passage(data,1,'room','P03',0)


class CandidateQualification(unittest.TestCase):
    def test_clipping_is_rejected_before_resampling(self):
        def sample(key):
            notes = [dict(id='note'+str(key), key=key, initial=float(key),
                          lo=11800, on=12000, hi=12200, offLo=140000, curve=[[12000,float(key)]])]
            return dict(split='development', notes=notes), np.full(150000, .60, '<f4'), {}
        data = {'N01':sample(36), 'N02':sample(48)}
        with self.assertRaisesRegex(ValueError, 'Invalid source mix'):
            intervals.pair(data, 0, 'held', ('N02',0), 0)
        x,_ = intervals.pair(data, 0, 'held', ('N02',0), 0, gain_db=-3)
        y,_ = intervals.pair(data, 0, 'held', None, 0, gain_db=-3)
        self.assertTrue(np.array_equal(x[:intervals.ATTACK-9600], y[:intervals.ATTACK-9600]))
        self.assertAlmostEqual(float(x.max()), 1.2 * 10**(-3/20.), places=6)
        self.assertAlmostEqual(float(y.max()), .6 * 10**(-3/20.), places=6)
        with self.assertRaises(ValueError):
            intervals.pair(data, 0, 'held', None, 0, gain_db=-1)

    def test_charge_both_boundaries(self):
        import v05_buffers as buf
        inputs = [[u,0,2,36,96,1] for u in (0,479,480,481,960)]
        rows = list(buf.scheduled(inputs,48000,480))
        self.assertEqual([r[1] for r in rows], [960,960,1440,1440,1920])
        direct = list(buf.scheduled(inputs,48000,0))
        self.assertTrue(all(a==b for a,b,*_ in direct))
        rows = list(buf.scheduled([[441,1,2,36,0,1]],44100,441))
        self.assertEqual(rows,[(480,1440,1,2,36,0,1,0.)])
        for src, row in zip(inputs,direct):
            self.assertEqual(src,[row[0],*row[2:-1]])

    def test_preserve_channel_bend_words(self):
        import v05_buffers as buf
        import json
        sample = dict(events=[[7,2,1,129,2,64],[8,0,1,36,80,13]])
        _, events = buf.unpack(json.dumps(sample))
        self.assertEqual(events,[[7,2,2,8194,0,-1],[8,0,2,36,80,13]])
        for pos, value in ((3,128),(4,130),(5,-1)):
            sample['events'][0] = [7,2,1,129,2,64]
            sample['events'][0][pos] = value
            with self.assertRaises(ValueError):
                buf.unpack(json.dumps(sample))

    def test_receiver_and_repeats(self):
        import v05_listen as listen
        runs = [dict(rate=48000, width=64, trial=1, card='P01', arm=role, wire='expected')
                for role in ('Articulate','Clarity','Original')]
        arms = listen.VERSIONS[1:]
        self.assertIn('Clarity',listen.versions(dict(rows=runs),'P01',arms))
        with self.assertRaises(ValueError):
            listen.versions(dict(rows=runs+runs[:1]),'P01',arms)
        runs[-1]['wire'] = 'changed'
        with self.assertRaises(ValueError):
            listen.versions(dict(rows=runs),'P01',arms)
        data = listen.listening_page(listen.HERE/'phase6-listen.html',[])
        for marker in ('v0.5 Clarity', 'v0.4 Articulate', 'v0.3 Rapid', 'p.currentTime=sec'):
            self.assertIn(marker,data)
        self.assertNotIn('autoplay', data)
        self.assertNotIn('http:', data)
        self.assertNotIn('https:', data)


class ComparisonChecks(unittest.TestCase):
    def test_late_callback_reaches_the_following_boundary(self):
        from io import StringIO
        from unittest.mock import Mock
        from v05_paced import delivered
        path = Mock()
        times = np.array([[480,0,500000],[960,9000000,1000001]],dtype=np.int64)
        path.open.return_value = StringIO('479,480,0,65535,2,129,8,-1,64\n480,960,0,1,2,36,0,2,0\n')
        self.assertEqual(list(delivered(path,times,480)), [
            (479,960,2,2,8200,0,-1,0.), (480,1920,1,2,36,0,2,0.)])
        for bad in ('480,480,0,1,2,36,0,2,0', '960,1440,0,1,2,36,0,2,0',
                    '0,480,0,65535,2,129,-1,-1,64', '10,480,1,0,2,36,0,2,0'):
            path.open.return_value = StringIO(bad)
            with self.assertRaises(ValueError):
                list(delivered(path,times,480))

    def test_paired_sources_and_repeat_denominator(self):
        from v05_summary import pair, totals
        a = dict(rate=44100, pcm='same', flags=ARTICULATE)
        b = dict(a,flags=None)
        self.assertEqual(pair([a,b]), [[a],[b]])
        for edited in (dict(b, pcm='other'), dict(b,rate=48000), a):
            with self.assertRaises(ValueError):
                pair([a,edited])
        notes = [dict(copy=i, by20=i==0, by30=i<2, early=False, merged=i==2, clean=i<2)
                 for i in range(3)]
        x = totals('Joined', [dict(notes=notes, copies=3, fp=1, open=0)])
        self.assertEqual(x, dict(n=2, by20=0, by30=1, early=0, merged=1, clean=1, fp=1, open=0))

    def test_all_review_modes_have_a_matching_control(self):
        from v05_review import VIEWS, link, render
        page = render({})
        self.assertEqual(len(VIEWS),10)
        for key in VIEWS:
            self.assertIn('<option value="'+key+'">',page)
        starts = {2:(400,18,'Pluck')}
        score = dict(starts=1, matched=[dict(hit=True, seq=2, requested=400,voice=18)],
                     extras=[], gaps=[])
        link(score,starts)
        with self.assertRaises(ValueError):
            link(dict(score,extras=[dict(seq=2)]),starts)
        with self.assertRaises(ValueError):
            link(score,{2:(399,18,'Pluck')})


class OfflineAudit(unittest.TestCase):
    def test_shared_harmonics_are_ambiguous(self):
        x = np.zeros(48000)
        note = dict(initial=60)
        self.assertFalse(harmonic_views(x, note, [60], 24000))
        diagnostic = harmonic_views(x, note, [72], 24000)
        self.assertTrue(all(h % 2 for h in diagnostic['orders']))
        self.assertTrue(all(r['separate'] == 0 for r in diagnostic['samples']))

    def test_boundaries(self):
        x = np.zeros(100)
        self.assertFalse(harmonic_views(x, dict(initial=48), [], 0))
        with self.assertRaises(ValueError):
            window(x, -1, 1)
        with self.assertRaises(ValueError):
            window(x, 50, 60)
        with self.assertRaises(ValueError):
            harmonic_views(x, dict(initial=48), [], 50, width=100)


if __name__ == '__main__':
    unittest.main()
