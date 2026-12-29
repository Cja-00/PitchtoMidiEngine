"""Synthetic unit checks. Uses no private inputs or installed plugins."""
import unittest
import numpy as np
from session_b import RATE, SEALED, TUNING, load_card
from session_b_map import regions, marker
from session_b_score import notes, coverage, timing, attacks
from session_b_lines import anchors


class SessionB(unittest.TestCase):
    def test_no_reserved_audio(self):
        for card in SEALED | TUNING | {"other"}:
            with self.assertRaises(ValueError):
                load_card(card)

    def test_mark_and_decay(self):
        x=np.zeros(RATE*3)
        x[RATE//2:]=.15*np.sin(np.arange(5*RATE//2)*2*np.pi*220/RATE)
        self.assertEqual(regions(x),[(RATE//2,3*RATE)])
        self.assertEqual(marker(x,.5,57)["sample"],RATE//2)
        a=anchors(x)
        self.assertGreater(len(a),220)
        self.assertLess(abs(np.median(a[:,1])-57),.1)
        self.assertEqual(len(anchors(x*0)),0)

    def test_member_pitch_and_reuse(self):
        vs=notes([(0,0,2,48,0,1),(0,0,3,55,0,2),(480,2,2,9216,0,1),
                  (960,1,2,48,0,1),(960,2,2,8192,0,1),(960,0,2,48,0,3),
                  (1440,3,3,120,0,0)],1920)
        p=coverage(vs,0,1920)
        np.testing.assert_equal(p,[[48,54,np.nan,np.nan],[55,55,55,np.nan],[np.nan,np.nan,48,48]])
        self.assertEqual([v["id"] for v in vs],[1,2,3])

    def test_first_correct_unrepaired(self):
        a=round(.35*RATE)
        refs={"test":{"attacks":[dict(sample=a,key=48)]}}
        marks=[dict(card="test",key=48,originalStart=0,start=0)]
        vs=notes([(a-1,0,2,48,0,1),(a,0,3,49,0,2),(a+10,2,3,8021,0,2),
                  (a+1440,0,4,48,0,3),(a+1488,1,4,48,0,3),(a+3840,0,4,48,0,4)],2*RATE)
        result=attacks(marks,vs,refs)
        self.assertEqual(timing(result)["by30"],1)
        self.assertEqual(result[0]["ms"],30.)
        self.assertEqual(result[0]["heldMs"],80.)
        self.assertEqual(timing(attacks(marks,vs[:2],refs))["by80"],0)


if __name__=="__main__":
    unittest.main()
