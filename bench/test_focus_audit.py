"""Numerical checks for the post-build evidence reader. No DI files required."""
import unittest

from focus_audit import CLARITY, align, influence, risk, longest_run
from v06_eval import RATE, delivered
from phase6_score import decode


class Controls(unittest.TestCase):
    def test_pair_on_audio_even_if_rows_are_reordered(self):
        rows = [dict(flags=flag, pcm=pcm, rate=RATE, key=pcm)
                for flag,pcm in ((None,'b'),(CLARITY,'a'),(CLARITY,'b'),(None,'a'))]
        pairs = list(align(rows))
        self.assertEqual(len(pairs),2)
        self.assertTrue(all(t['Focus']['key']==t['Clarity']['key'] for t in pairs))
        with self.assertRaises(ValueError):
            list(align(rows[:-1]))
        with self.assertRaises(ValueError):
            list(align([dict(rows[0],key='c'),*rows[1:]]))

    def test_exposure_and_parent_deletion(self):
        a = [dict(group=k,Clarity=dict(n=n,h=x),Focus=dict(n=n,h=y)) for k,n,x,y in
             [('a',10,7,8),('a',10,8,10),('b',5,5,4),('c',25,16,16)]]
        r = influence(a,'h',lambda t:t['group'],'n')
        self.assertEqual(r['den'],50)
        self.assertEqual((r['increase'],r['decrease']), (3,1))
        self.assertEqual((r['positive'],r['negative'],r['parents']), (1,1,3))
        self.assertEqual(r['per100'],4)
        self.assertEqual(r['omitOne'],[-3.333,8])
        a[0]['Focus']['n']=9
        with self.assertRaises(ValueError):
            influence(a,'h',lambda t:t['group'],'n')

    def test_run_is_contiguous(self):
        self.assertEqual(longest_run([True,True,False,True,True,True,False]),3)
        self.assertEqual(longest_run([]),0)


class Continuity(unittest.TestCase):
    def check_trace(self, events, override=None):
        ref = dict(frames=15000, notes=[dict(on=0, off=12000, key=36,
                   curve=[[t,36.] for t in range(0,12000,240)])])
        vs,_,_ = decode(delivered(events,ref['frames']))
        v = vs[0]
        m = dict(hit=True, key=36, d=v['on'], actualOff=v['off'], ch=v['ch'],
                 seq=0, voice=v['id'])
        m.update(override or {})
        extras=[dict(pitch=e['initial'],seq=e['seq'],on=e['on']) for e in vs[1:]]
        return risk(ref,dict(events=events,result=dict(matched=[m],extras=extras)),RATE)

    def test_replacement_on_same_member_is_still_a_loss(self):
        row = self.check_trace([(0,0,2,36,42,1), (5999,1,2,36,0,1),
                                (5999,0,2,36,45,2), (12000,1,2,36,0,2)])
        self.assertEqual((row['held'],row['samePitchExtra'],row['newPitch']),(0,1,0))
        self.assertLess(row['correct'],row['points'])

    def test_new_note_and_pitch_drift_are_different(self):
        add = self.check_trace([(0,0,2,36,42,1), (5999,0,3,48,45,2),
                                (8200,1,3,48,0,2), (12000,1,2,36,0,1)])
        self.assertEqual((add['newPitchWithBass'],add['held'],add['offPitch20']),(1,1,0))
        shift = self.check_trace([(0,0,2,36,42,1), (5999,2,2,8704,0,0),
                                  (8200,2,2,8192,0,0), (12000,1,2,36,0,1)])
        self.assertEqual((shift['held'],shift['entire'],shift['largeShift20'],shift['newPitch']),
                         (1,0,1,0))

    def test_wrong_voice_and_orphan_off_rejected(self):
        with self.assertRaises(ValueError):
            self.check_trace([(0,0,2,36,42,1),(12000,1,2,36,0,1)],dict(voice=3))
        with self.assertRaises(ValueError):
            self.check_trace([(0,0,2,36,42,1),(12000,1,2,36,0,2)])


if __name__=='__main__':
    unittest.main()
