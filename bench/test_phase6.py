"""No private input is required for the Session B event and clock checks."""
import itertools
import random
import unittest
import numpy as np
from phase6_score import MS, RATE, assign, boundary, decode, replayed, score


def ref(*entries, end=600):
    notes = []
    for i, (key, a, b) in enumerate(entries):
        notes.append(dict(id=str(i), key=key, initial=key, lo=a*MS, on=a*MS, hi=a*MS,
                          offLo=b*MS, off=b*MS, offHi=b*MS, style="fixture",
                          endType="file-cut" if b == end else "stop"))
    return dict(card="test", notes=notes, frames=end*MS, rate=RATE)


def e(t, kind, key, member=2, ident=1, val=80):
    return t*MS, t*MS, kind, member, key, val, ident, 0.


class ClockTests(unittest.TestCase):
    def test_carry_and_last_block(self):
        raw = [(62,0,2,36,79,1), (63,2,2,8192,0,1), (87,1,2,36,0,1)]
        self.assertEqual([r[:2] for r in replayed(raw,88)], [(63,64),(64,88)])
        t = np.array([[64,0,0], [128,1,0], [192,800000,600000]], dtype=np.int64)
        self.assertEqual(boundary(t,64).tolist(), [64,192,320])
        t[2,2] = -1
        with self.assertRaises(ValueError):
            boundary(t,64)
        with self.assertRaises(ValueError):
            boundary(np.array([[64,0,5000000], [128,0,0]]),64)

    def test_bad_wire(self):
        for row in [(50,49,0,2,55,85,1,0.), e(2,2,16384),e(4,0,60,0),e(6,0,60,val=130)]:
            with self.assertRaises(ValueError):
                decode([row])
        with self.assertRaises(ValueError):
            decode([e(2,0,60),e(1,1,60)])
        _, bad, _ = decode([e(1,0,60),e(1,0,62,3),e(2,0,55),e(3,1,60)])
        self.assertEqual(bad,dict(memberChange=2,occupiedMember=1,orphanOff=1))

    def test_bend_reset_and_rpn(self):
        rows = [e(0,3,101,val=0),e(0,3,100,val=0),e(0,3,6,val=48),e(1,2,9216),
                e(1,0,54),e(10,1,54),e(10,0,60,ident=2)]
        vs, bad, setup = decode(rows)
        self.assertEqual(setup["(2, 0, 0)"],48)
        self.assertEqual(bad["inheritedBend"],1)
        self.assertEqual([v["initial"] for v in vs],[60,66])
        rows.insert(-1,e(10,2,8192))
        vs, bad, _ = decode(rows)
        self.assertEqual(vs[-1]["initial"],60)
        self.assertFalse(bad)


class AssignmentTests(unittest.TestCase):
    def test_wrong_pitch_cannot_be_repaired(self):
        r = ref((36,100,220))
        data = [e(104,0,48),e(110,2,6144),e(219,1,48)]
        s = score(r,decode(data))
        self.assertEqual((s["fp"],s["fn"],s["tp"]),(1,1,0))
        self.assertIn("octave",s["extras"][0]["tags"])
        self.assertEqual(s["correct"],0.)
        self.assertGreater(s["presence"],.8)
        s = score(r,decode([e(104,0,48),e(107,1,48),e(108,0,36,ident=2),e(220,1,36,ident=2)]))
        self.assertEqual((s["fp"],s["fn"],s["by"],s["clean"]),(1,0,[0,1,1,1,1,1,1],[0]*7))

    def test_boundaries_and_end(self):
        data = [e(130,0,36),e(195,1,36),e(280,0,36,ident=2)]
        s = score(ref((36,100,180),(36,200,600)),decode(data))
        self.assertEqual(s["by"],[0,0,0,0,1,1,2])
        self.assertEqual((s["open"],s["hanging"]),(1,0))
        self.assertIsNone(s["matched"][1]["release"])
        s = score(ref((36,100,200)),decode([e(130,0,36)]))
        self.assertEqual((s["open"],s["hanging"]),(1,1))
        s = score(ref((36,100,200)),decode([e(181,0,36)]))
        self.assertEqual(s["fn"],1)
        self.assertIn("late",s["extras"][0]["tags"])
        s = score(ref((36,100,120)),decode([e(125,0,36)]))
        self.assertEqual(s["by"],[0]*7)

    def test_repeated_strike_and_break(self):
        r = ref((36,100,130),(36,130,260))
        s = score(r,decode([e(130,0,36),e(260,1,36)]))
        self.assertFalse(s["matched"][0]["hit"])
        self.assertTrue(s["matched"][1]["hit"])
        s = score(r,decode([e(105,0,36),e(260,1,36)]))
        self.assertEqual((s["merged"],s["late"]),(1,1))
        self.assertLess(s["correct"],s["presence"])

    def test_joint_and_group(self):
        r = ref((36,100,450),(55,200,400))
        for n in r["notes"]:
            n["group"]="test"
        events = [e(125,0,36),e(230,0,55,3,2),e(400,1,55,3,2),e(450,1,36)]
        s = score(r,decode(events))
        self.assertTrue(s["joint"][0]["success"])
        self.assertTrue(s["groups"][0]["30"])
        events.insert(2,e(260,2,9216))
        s = score(r,decode(events))
        self.assertFalse(s["joint"][0]["success"])
        self.assertTrue(s["joint"][0]["upper30"])

    def test_bass_independent_of_upper_and_late_bass(self):
        r = ref((36,100,450),(55,200,400))
        bass = [e(125,0,36),e(450,1,36)]
        j = score(r,decode(bass))["joint"][0]
        self.assertTrue(j["bassStable"])
        self.assertFalse(j["success"] or j["upper30"])
        # An excursion before the upper is emitted is still inside the overlap.
        rows = [bass[0],e(205,2,9216),e(220,2,8192),e(230,0,55,3,2),e(400,1,55,3,2),bass[1]]
        j = score(r,decode(rows))["joint"][0]
        self.assertTrue(j["upper30"])
        self.assertFalse(j["bassStable"] or j["success"])
        self.assertEqual(j["spacingError"],5)
        r = ref((55,100,400),(36,130,450))
        rows = [e(125,0,55,3,2),e(178,0,36),e(400,1,55,3,2),e(450,1,36)]
        j = score(r,decode(rows))["joint"][0]
        self.assertTrue(j["laterBassLate"] and j["bassStable"] and j["success"])
        self.assertFalse(j["bass30"])

    def test_swaps_and_curve_gap(self):
        r = ref((60,100,200),(66,100,200))
        r["notes"][1]["curve"] = [[100*MS,66],[180*MS,None]]
        rows = [e(100,0,60),e(100,0,66,3,2),e(110,2,9216),e(110,2,7168,3,2)]
        s = score(r,decode(rows))
        self.assertEqual((s["swaps"],s["valid"]),(1,36))
        r["notes"][0]["off"]=r["frames"]
        with self.assertRaises(ValueError):
            score(r,decode(rows))

    def test_against_small_exhaustive_optimizer(self):
        rng = random.Random(329012)
        for _ in range(200):
            n,m=rng.randint(1,4),rng.randint(0,5)
            ns = [dict(key=i,initial=rng.randint(0,4)*.25+48,lo=(t-4)*MS,on=t*MS)
                  for i,t in enumerate(sorted(rng.sample(range(100,231),n)))]
            vs = [dict(initial=rng.randint(0,4)*.25+48,on=t*MS)
                  for t in sorted(rng.sample(range(100,281),m))]
            def loss(pairs):
                return (-len(pairs),sum(abs(ns[i]["on"]-vs[j]["on"]) for i,j in pairs.items()),
                        sum(abs(ns[i]["initial"]-vs[j]["initial"]) for i,j in pairs.items()))
            options = [[None]+[j for j,v in enumerate(vs) if a["lo"]<=v["on"]<=a["on"]+80*MS
                               and abs(a["initial"]-v["initial"])<=.5] for a in ns]
            all_costs=[]
            for choice in itertools.product(*options):
                used={i:j for i,j in enumerate(choice) if j is not None}
                if len(set(used.values()))==len(used):
                    all_costs.append(loss(used))
            self.assertEqual(loss(assign(ns,vs,80,50)),min(all_costs))


if __name__ == "__main__":
    unittest.main()
