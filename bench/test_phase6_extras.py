"""Reporting and listening helper checks. No audio files, plugin or real reserve."""
from collections import Counter
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np
import phase6_buffer as buffer
import phase6_budget as cost
import phase6_follow as follow
import phase6_listen as listen
import phase6_timing as timing
import phase6_view as view


class BufferTests(unittest.TestCase):
    def test_explicit_next_boundary_and_short_tail(self):
        self.assertEqual(buffer.earliest(64,64),128)
        self.assertEqual(buffer.earliest(65,64),128)
        self.assertEqual(buffer.earliest(128,64),192)
        ref = dict(frames=481,notes=[dict(on=0,lo=0,initial=48.,key=48,offHi=200)])
        # Sample 63 -> block end 64 -> 128. Sample 64 -> end 128 -> 192.
        self.assertEqual(buffer.curve(ref,[(0,63,48.)],64),[1]*7)
        ref["notes"][0]["offHi"]=192
        self.assertEqual(buffer.curve(ref,[(0,64,48.)],64),[0]*7)
        with self.assertRaises(ValueError):
            buffer.curve(ref,[(0,481,48.)],64)

    def test_follow_ons_even_when_the_match_changed(self):
        block=dict(starts=2,matched=[dict(hit=True,seq=1,d=64,initial=60.)],
                   extras=[dict(seq=2,on=128,pitch=61.)])
        scheduled=dict(starts=2,matched=[dict(hit=True,seq=2,d=256,initial=61.)],
                       extras=[dict(seq=1,on=128,pitch=60.)])
        self.assertEqual(buffer.slips(block,scheduled),{0:1,1:1})
        scheduled["extras"][0]["seq"]=2
        with self.assertRaises(ValueError):
            buffer.slips(block,scheduled)


class CostTests(unittest.TestCase):
    def test_actual_period_and_partial_last_block(self):
        def summary(warm,steady):
            return dict(warm=dict(blocks=1,over=0,slip=0),
                        steady=dict(blocks=4,over=warm,slip=steady))
        # One sample per second, including exactly 30 s of warmup.
        end=np.array([30,62,94,126,130],dtype=np.int64)
        wall=np.zeros(len(end),dtype=np.int64)
        wait=wall.copy()
        result=timing.audit_clock(end,wall,wait,1,32,summary(0,0),[])
        self.assertEqual(result["worstSlip"]["end"],130)
        self.assertEqual(result["maxSuccessiveOver"],0)
        wall[-1]=5_000_000_000
        wait[1:3]=33_000_000_000
        result=timing.audit_clock(end,wall,wait,1,32,summary(1,3),[])
        self.assertEqual(result["partialOver"],1)
        self.assertEqual(result["maxSuccessiveOver"],1)
        self.assertEqual(result["maxSuccessiveSlip"],2)
        self.assertEqual(result["worstRegularP99"],0.)
        with self.assertRaises(ValueError):
            timing.audit_clock(end,wall,wait,1,32,summary(0,0),[])

    @unittest.skipUnless(os.name=="nt","Windows child counters")
    def test_child_only_accounting(self):
        cmd=[sys.executable,"-c","import sys; print('ready',flush=True); sys.stdin.read(1)"]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(),b"ready")
                snap=cost.memory_reader(child)()
                self.assertGreater(snap["resident"],0)
                self.assertGreaterEqual(snap["peak"],snap["resident"])
                self.assertGreater(snap["private"],0)
                self.assertGreaterEqual(snap["peakCommit"],snap["private"])
            finally:
                child.communicate(input=b"q",timeout=10)
            self.assertGreaterEqual(cost.child_time(child),0.)

    def test_memory_observer_finishes(self):
        stop=Mock()
        stop.wait.side_effect=[False,False,True]
        reader=Mock(side_effect=[dict(resident=1),dict(resident=2)])
        rows=[]
        cost.watch_memory(stop,reader,rows,0)
        self.assertEqual([r["resident"] for r in rows],[1,2])
        self.assertEqual(reader.call_count,2)
        stop.wait.assert_called_with(15)

    def test_periods_and_tail(self):
        for rate in (48000,44100):
            for width in (32,64,128,256):
                end=rate*120
                samples=np.minimum(end,np.arange(width,end+width,width))
                t=np.zeros((len(samples),3),dtype=np.int64)
                t[:,0]=samples
                t[0,2]=t[-1,2]=9_000_000
                t[len(t)//2,1]=9_000_000
                s=cost.stats(t,rate,30)
                self.assertEqual(s["warm"]["over"],1)
                self.assertEqual(s["steady"]["over"],1)
                self.assertEqual(s["steady"]["slips"],2)
                self.assertEqual(s["steady"]["worstEnd"],end)
                self.assertEqual(s["steady"]["worstWidth"],end%width or width)
                self.assertEqual(sum(s[k]["blocks"] for k in ("warm","1","2","3")),len(t))
                with self.assertRaises(ValueError):
                    cost.stats(t[:-1],rate,30)

    def test_preserve_empty_period_and_reset(self):
        bs=b"1,64,0,0,2,48,60,2,0\n191,192,0,1,2,48,0,2,0\n400,448,0,65535,2,123,0,-1,0\n"
        info=cost.observe(bs,64,48000,30)
        self.assertEqual(info["copies"],[1,0,0,0])
        self.assertEqual(info["resets"],[(400,2,123)])
        self.assertEqual(info["open"],0)
        with self.assertRaises(ValueError):
            cost.observe(bs.replace(b"191,192",b"191,256"),64,48000,30)


class NeighbourTests(unittest.TestCase):
    def test_retention_and_missing_entries(self):
        a=dict(id="a",on=0,off=12000,offHi=12000,p6=dict(d=5,actualOff=6000,ch=2))
        b=dict(id="b",on=4800,off=15000,offHi=15000,p6=dict(d=6240,ch=3))
        def change():
            return follow.neighbours([a,b],"p6",lambda _:True,lambda a,b:True)
        self.assertEqual(change()["pairs"],1)
        self.assertEqual(change()["kept"],0)
        a["p6"]["actualOff"]=6240
        self.assertEqual(change()["kept"],0)   # exclusive Off
        a["p6"]["actualOff"]=6241
        self.assertEqual(change()["separate"],1)
        b["p6"]["ch"]=2
        self.assertEqual(change()["separate"],0)
        b["p6"]={}
        self.assertEqual(change()["kept"],1)
        self.assertEqual(change()["timely"],0)
        a["p6"]={}
        self.assertEqual(change()["pairs"],1)
        self.assertEqual(change()["prior"],0)

    def test_gaps_do_not_assume_an_empty_channel(self):
        self.assertEqual(follow.longest_silence(10,100,[(0,10),(20,20),(100,180)]),90)
        self.assertEqual(follow.longest_silence(10,100,[(0,50),(30,101)]),0)
        self.assertEqual(follow.longest_silence(10,100,[(65,120),(0,20),(16,25)]),40)

    def test_off_on_one_and_survival_of_other(self):
        a=dict(id="a",role="upper",style="mute-upper",endType="mute",on=0,off=12000,
               offLo=11520,offHi=12480,p6=dict(d=12,actualOff=12000,ch=3))
        b=dict(id="b",role="bass",endType="fade",on=150,off=36000,p6=dict(d=250,ch=2))
        def results():
            return follow.mutes([a,b],"p6")["mute-upper"]
        self.assertEqual(results()["both"],1)
        b["p6"]["actualOff"]=16800
        self.assertEqual(results()["both"],0)
        self.assertEqual(results()["mute"],1)
        a["p6"].pop("actualOff")
        self.assertEqual(results()["mute"],0)


class ListeningTests(unittest.TestCase):
    def test_counterbalanced_envelopes(self):
        dual=listen.trials(True)
        self.assertEqual(len(listen.trials(False)),6)
        self.assertEqual(len(dual),12)
        self.assertEqual(Counter(p for _,p,_ in dual[:6]),{"short":3,"pad":3})
        for (i,a,x),(j,b,y) in zip(dual[:6],dual[6:],strict=True):
            self.assertEqual(i,j)
            self.assertNotEqual(a,b)
            self.assertNotEqual(max(x,key=x.count),max(y,key=y.count))
            self.assertLessEqual(sum(r==s for r,s in zip(x,y)),1)
        for patch in ("short","pad"):
            for col in zip(*(r for _,p,r in dual if p==patch)):
                self.assertEqual(Counter(col),{k:2 for k in listen.ARMS})

    def test_balance(self):
        sequence=listen.order()
        self.assertEqual(len(sequence),len(listen.EXCERPTS))
        self.assertEqual(listen.order(),sequence)
        self.assertEqual(len({(i,j) for row in sequence for i,a in enumerate(row)
                              for j,b in enumerate(row) if a==b and i<j}),5)
        for row in sequence:
            self.assertEqual(set(row),set(listen.ARMS))
        for col in zip(*sequence):
            self.assertEqual(Counter(col),Counter({a:2 for a in listen.ARMS}))

    def test_setup_and_scheduling(self):
        config=listen.setup()
        self.assertEqual([r[0] for r in config],list(range(-64*59,0,64)))
        self.assertEqual([r[2] for r in config if r[3]==6 and r[4]==48],list(range(2,10)))
        x=np.zeros(128,dtype="<f4")
        raw=listen.digest(x.tobytes())
        run=dict(cards={"P05":dict(input=raw,events="trace")})
        ref=dict(split="development",source="di")
        events=[(1,64,2,3,8192,0,-1,0.),(1,64,0,3,48,64,5,0.)]
        with (patch.object(listen,"artifacts",return_value={}),
              patch.object(listen,"read",side_effect=[run,ref,run,ref]),
              patch.object(listen,"captured",return_value=events)):
            stream,info=listen.schedule("P05","p6",x)
            self.assertEqual(len(stream),12+24*61)
            self.assertEqual(info["open"],1)
            self.assertEqual(info["counts"],[1,0,1,59])
            self.assertEqual(np.frombuffer(stream[-24:],"<i4").tolist(),[64,0,3,48,64,5])
            events.append((91,128,3,2,120,0,-1,0.))
            with self.assertRaises(ValueError):
                listen.schedule("P05","p6",x)

    def test_one_gain_per_source(self):
        # Only non-audio level statistics. Avoid changing relative dynamics.
        clips=[dict(a=np.full(9600,.09),b=np.full(9600,.27)),
               dict(a=np.full(9600,.03),b=np.full(9600,.09))]
        gains=listen.levels(clips)
        self.assertAlmostEqual(gains["a"]["gain"]/gains["b"]["gain"],3)
        self.assertLessEqual(max(k["peak"]*k["gain"] for k in gains.values()),.24001)


class ReviewTests(unittest.TestCase):
    def test_local_json_only(self):
        note={"text":"</script> < > &"}
        doc=view.render(note)
        data=doc.split('id="study">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data),note)
        self.assertNotIn("<",data)
        self.assertNotIn("http:",doc)
        self.assertNotIn("https:",doc)
        self.assertIn("default-src 'none'",doc)


if __name__=="__main__":
    unittest.main()
