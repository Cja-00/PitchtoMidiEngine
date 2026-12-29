"""Unit checks for the rapid-playing measurements. No DAW or DI required."""
import unittest
from unittest.mock import patch
import numpy as np

from phase6_score import decode
from v03_eval import annotate, delivered, folder, MS, RATE, source
from v03_clock import event_key
from v03_contacts import excerpt as date_a, trace
from v03_review import changes, point
from v03_levels import level
from v03_spacing import excerpt, diagnostics, total
from v03_live import voices
from v03_sound import longest, rests, live
from v03_wire import at_end, ends
from stage import prepare, replace, BASE


def reference():
    notes=[]
    for i,key in enumerate((55,57)):
        start=(50+200*i)*MS
        end=start+125*MS
        notes.append(dict(id=str(i),key=key,initial=key,lo=start,on=start,hi=start,
                          offLo=end,off=end,offHi=end,style='fast',endType='drop'))
    return dict(card='P01',rate=RATE,split='development',frames=500*MS,notes=notes,source='test')


def stream(end=175):
    for t,k,key,ident in [(60,0,55,1),(end,1,55,1),(263,0,57,2),(373,1,57,2)]:
        yield t*MS,t*MS,k,2,key,80 if not k else 0,ident,0.


class ClockTests(unittest.TestCase):
    def test_wrapped_and_truncated(self):
        rows=[(62,0,2,36,70,1),(63,2,2,8192,0,1),(129,1,2,36,0,1)]
        self.assertEqual([(u,t) for u,t,*_ in delivered(rows,130)],[(63,128),(64,192)])
        self.assertEqual([(u,t) for u,t,*_ in delivered(rows,130,17,clock='block')],[(46,47),(47,111)])
        self.assertEqual([(u,t) for u,t,*_ in delivered(rows,130,17,clock='requested')],[(46,46),(47,47)])
        with self.assertRaises(ValueError):
            list(delivered(rows,130,64))

    def test_block_edges(self):
        self.assertEqual(ends(300,0).tolist(),[32,160,224,300])
        self.assertEqual(ends(128,64).tolist(),[64,128])
        self.assertEqual(ends(129,64).tolist(),[64,128,129])
        self.assertEqual(ends(2250,-1).tolist(),ends(2250,-1).tolist())
        self.assertEqual(sorted(np.diff(np.r_[0,ends(880,-1)[:7]])),[32,48,64,96,128,192,256])
        row=[[64,0,2,55,96,1]]
        self.assertEqual(next(at_end(row,ends(256,64),44100))[:2],(70,140))

    def test_wire_id_and_bend(self):
        a=(24,30,2,2,8192,0,4,0.)
        self.assertEqual(event_key(a),event_key((24,40,2,2,8192,0,-1,0.)))
        self.assertNotEqual(event_key(a),event_key((24,30,2,2,8193,0,-1,0.)))
        self.assertNotEqual(event_key((24,30,0,2,48,80,4,0.)),event_key((24,30,0,2,48,80,5,0.)))

    def test_no_other_source(self):
        with patch('v03_eval.load_card',side_effect=AssertionError):
            for card in ('B01','N03','N04','N05','N07','R01','../P01'):
                with self.assertRaises(ValueError):
                    source(card)
        with self.assertRaises(ValueError):
            folder('../v03-no')

    def test_score_matches_prior(self):
        n=reference()
        s=annotate(n,decode(stream()))
        self.assertEqual(s['gaps'][0]['quiet'],75)
        self.assertTrue(s['gaps'][0]['uncut'])
        self.assertEqual(s['earlyTone'],2)
        s=annotate(n,decode(stream(140)))
        self.assertFalse(s['gaps'][0]['uncut'])
        self.assertEqual(rests(np.zeros(n['frames']),n,s,RATE)['uncut10'],0)
        with self.assertRaises(ValueError):
            annotate(n,decode(list(stream())[1:]))

    def test_distinct_id_required(self):
        ref=reference()
        ref['notes'][1]['key']=55
        ref['notes'][1]['initial']=55
        for n in ref['notes']:
            n['copy']=0
        s,rows=diagnostics(ref,[[60*MS-1,0,2,55,80,1],[370*MS-1,1,2,55,0,1]],ref['frames'],RATE)
        self.assertEqual(s['merged'],1)
        self.assertFalse(rows[1]['clean'])
        t=total([dict(notes=rows,fp=0,open=0)])
        self.assertEqual((t['n'],t['clean']),(2,1))

    def test_live_expression_and_timing(self):
        a=dict(on=2100.,off=2275.,key=48,note=1,velocity=96,cc={'-2':[(0,0),(20,256)]})
        b=dict(a,on=2150.,note=2,key=55)
        items=voices([a,b],2,300*MS)
        self.assertEqual(items[0]['points'],[[100*MS,48.],[120*MS,49.5]])
        self.assertNotEqual(items[0]['ch'],items[1]['ch'])
        with self.assertRaises(ValueError):
            voices([dict(a,cc={})],2,300*MS)


class SignalTests(unittest.TestCase):
    def test_gap_edges(self):
        self.assertEqual(longest(np.array([0,0,.5,0]),.01),2)
        self.assertEqual(longest(np.array([.01,-.01]),.01),0)
        self.assertEqual(longest(np.array([0,0,0]),.01),3)
        self.assertEqual(longest(np.array([]),.01),0)

    def test_clipping(self):
        x=np.full(100,.6,'f')
        self.assertTrue(np.array_equal(level(x,0),x))
        with self.assertRaises(ValueError):
            level(x,6)

    def test_crops(self):
        r=reference()
        x=np.full(r['frames'],.25,'f')
        for gap in [0,4,18]:
            y,d=excerpt(r,x,'fast',60,gap,3)
            self.assertEqual(len(d['notes']),6)
            a,b=(n['on'] for n in d['notes'][:2])
            self.assertEqual(b-a,60*MS)
            self.assertTrue(np.isclose(np.max(y),.25))
            self.assertEqual(bool((y[a:b]==0).any()),bool(gap))
        for bad in [dict(r,split='reserve'),dict(r,card='B01')]:
            with self.assertRaises(ValueError):
                excerpt(bad,x,'fast',60,0,3)
        with self.assertRaises(ValueError):
            excerpt(r,x,'fast',120,0,1)


class ReviewTests(unittest.TestCase):
    def test_paired_counts_keep_misses_and_cutoffs(self):
        miss=dict(hit=False)
        hit=dict(hit=True, beforeOff=True, ms=20)
        a=[miss, hit, hit, miss]
        b=[hit, dict(hit,ms=20.01), hit, dict(hit,beforeOff=False)]
        result=changes(a,b)
        self.assertEqual(result[20], dict(kept=1, lost=1, gained=1, neither=1))
        self.assertEqual(result[30], dict(kept=2, lost=0, gained=1, neither=1))
        with self.assertRaises(ValueError):
            changes(a, b[:-1])

    def test_unmatched_pick_has_no_sender_and_no_false_rest_credit(self):
        s=annotate(reference(),decode([]))
        m=s['matched'][0]
        gaps={m['id']:dict(length=75,quiet=69,uncut=False)}
        row=point(m,{},gaps)
        self.assertNotIn('reason',row)
        self.assertFalse(row['hit'])
        self.assertFalse(row['gap']['eligible'])

    def test_contact_diagnostics_observe_start_and_end(self):
        events=[[109,0,2,48,66,1],[111,1,2,48,0,1]]
        log=b'109,8,1,2,48,0,0,48.1\n'
        with patch('v03_contacts.replay',return_value=({'events':events}, log)):
            result=trace(None,np.zeros(150),RATE,10,127)
            self.assertEqual(result['reasons'],{'Short period':1})
            self.assertEqual(result['notes'][0]['start'],100)
            self.assertEqual(result['notes'][0]['end'],102)
            self.assertEqual(result['open'],0)
            events[1][2]=3
            with self.assertRaises(ValueError):
                trace(None,np.zeros(150),RATE,10,127)
        for name in ('N06', 'R01', '../N06-06', 'Z01-02-decay-partial'):
            with self.assertRaises(ValueError):
                date_a(name)


class StagingTests(unittest.TestCase):
    def test_distinct_api(self):
        original=(BASE/'api.hpp').read_text(encoding='utf8')
        out=prepare('api.hpp',original)
        for k in ('PitchtoMidiEngine v0.3','0.3.0','0x504d4503','Rapid','Ensemble (v0.2)'):
            self.assertIn(k,out)
        self.assertNotIn('0x504d4503',original)
        with self.assertRaises(ValueError):
            replace('twotwo','two','three')

    def test_local_patch_guard(self):
        data=b'begin'+live.LINE+b'end'
        self.assertEqual(live.release(data,-5),data)
        self.assertEqual(len(live.release(data,live.FALL)),len(data))
        with self.assertRaises(ValueError):
            live.release(data*2,live.FALL)
        with self.assertRaises(ValueError):
            live.release(data,-3)


if __name__=='__main__':
    unittest.main()
