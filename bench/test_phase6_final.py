"""Audit the entire final runner on a disposable silent clock fixture."""
from contextlib import ExitStack, chdir, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave
import numpy as np

import phase6_final as trial
import phase6_report as report
import phase6_seal as gate
from phase6_capture import sha, write, digest
from session_b import RATE, load_card

FRAMES=6400


class Audit(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        folder=Path(stack.enter_context(TemporaryDirectory())).resolve()
        stack.enter_context(chdir(folder))
        stack.enter_context(redirect_stdout(StringIO()))
        root=folder/"demo"
        (root/"mono").mkdir(parents=True)
        test=root/"trial"
        for module,values in [
            (gate,dict(ROOT=root,TRIAL=test,REF=test/"references")),
            (report,dict(ROOT=root)),(trial,dict(ROOT=root,WORK=folder,SOURCES=(),PACKAGE=folder))
        ]:
            stack.enter_context(patch.multiple(module,**values))
        # No live plugin, repository file, Session B PCM or reference is used.
        versions={s:dict(plugin=s,binary="fixture",host="clock",preset=None) for s in trial.ARMS}
        stack.enter_context(patch.object(trial,"versions",return_value=versions))
        self.calls=[]
        stack.enter_context(patch.object(trial,"capture",side_effect=self.capture))
        (folder/"bench").mkdir()
        for p in ["bench/phase6_reserve_labels.py","payload.json","validated-module.sha256"]:
            (folder/p).write_text("dummy",encoding="ascii")
        (folder/"ref/development").mkdir(parents=True)
        for i in range(9):
            write(folder/"ref/development"/f"{i}.json",{})
        rows=[]
        for i,key in enumerate(gate.CARDS):
            file=root/"mono"/(key+".wav")
            with wave.open(str(file),"wb") as f:
                f.setparams((1,3,RATE,0,"NONE",""))
                f.writeframes(bytes([i])+bytes(3*FRAMES-1))
            rows.append(dict(card=key,role="reserve",rate=RATE,frames=FRAMES,sha256=sha(file),exportHash=str(i)))
        write(root/"audit.json",dict(files=rows))
        trial.lock()
        for key in gate.CARDS:
            x=gate.annotation(key)
            self.assertEqual(len(x),FRAMES)
            note=dict(id=key+"-1",style="fixture",key=48,initial=48,on=480,lo=480,hi=480,off=4800,
                      offLo=4800,offHi=4800,endType="natural",confidence="clear")
            write(gate.REF/(key+".json"),dict(card=key,frames=FRAMES,rate=RATE,split="reserve",
                decay="natural",source=sha(root/"mono"/(key+".wav")),notes=[note]))

    def capture(self,dest,runner,cards,source,frozen):
        dest.mkdir()
        card,=cards
        self.calls.append((runner,card))
        x=source(card)
        (dest/(card+".txt")).write_text("effect=fixture\npower=0\ndeclaredLatency=0\npaced=1 test\nprocessed=6400\n")
        (dest/(card+".csv")).write_text("512,576,0,0,2,48,80,1,0\n4800,4864,0,1,2,48,0,1,0\n")
        np.array([(t,0,1) for t in range(64,FRAMES+1,64)],dtype="<i8").tofile(dest/(card+".clock"))
        row=dict(frames=FRAMES,input=digest(x.tobytes()),starts=1,
                 timing=sha(dest/(card+".clock")),events=sha(dest/(card+".csv")),log=sha(dest/(card+".txt")))
        write(dest/"run.json",dict(**frozen,rate=RATE,width=64,pace=True,start="a",end="b",cards={card:row}))

    def test_full_once(self):
        with self.assertRaises(ValueError):
            load_card("B01")
        with self.assertRaises(ValueError):
            gate.annotation("P01")
        with self.assertRaises(FileNotFoundError):
            trial.evaluate()
        trial.seal()
        with self.assertRaises(ValueError):
            gate.annotation("N03")
        trial.evaluate()
        trial.verify()
        self.assertEqual(self.calls,[(k,c) for k in gate.ORDER for c in gate.CARDS])
        result=gate.load(gate.TRIAL/"comparison-0/report/report.json")
        self.assertEqual(result["runs"]["3p6"]["scheduled"]["tp"],6)
        self.assertIn("requested",result["runs"]["3p6"])
        self.assertNotIn("requested",result["runs"]["2mg3"])
        self.assertEqual(result["runs"]["3p6"]["scheduled"]["primaryPairs"]["total"],0)
        with self.assertRaises(ValueError):
            trial.evaluate(True)
        with self.assertRaises(ValueError):
            gate.source("N03","comparison",1)
        for path in (gate.TRIAL/"claims/1-N03.json",gate.TRIAL/"comparison-0/report/3p6-scheduled/N05.json"):
            old=path.read_bytes()
            if "claims" in path.parts:
                data=gate.load(path)
                data["plugin"]="wrong"
                write(path,data)
            else:
                path.write_bytes(old+b"\n")
            with self.assertRaises(ValueError):
                trial.verify()
            path.write_bytes(old)
        (trial.path_for(1,"N03")/"N03.csv").write_text("changed")
        with self.assertRaises(ValueError):
            trial.verify()

    def test_modified_reference_and_journal(self):
        trial.seal()
        q=gate.REF/"N04.json"
        data=q.read_bytes()
        q.write_bytes(data+b"\n")
        with self.assertRaises(ValueError):
            trial.evaluate()
        self.assertFalse(self.calls)
        q.write_bytes(data)
        (gate.TRIAL/"journal"/"000001.json").write_text("{}")
        with self.assertRaises((ValueError,KeyError)):
            trial.evaluate()
        self.assertFalse(self.calls)

    def test_claim_not_replayed(self):
        trial.seal()
        gate.unique(gate.TRIAL/"started.json",dict(seal=sha(gate.TRIAL/"seal.json")))
        gate.source("R01","comparison",4)
        with self.assertRaises(FileExistsError):
            gate.source("R01","comparison",4)
        trial.evaluate(True)
        trial.verify()
        self.assertEqual(len(self.calls),35)
        self.assertEqual(gate.load(gate.TRIAL/"completed.json")["missing"],[[4,"R01"]])

    def test_missing_or_edited_input(self):
        path=gate.ROOT/"mono/N03.wav"
        path.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            gate.annotation("N03")
        with self.assertRaises(ValueError):
            gate.source("R01","unknown")

    def test_locked_development_labels(self):
        Path("ref/development/0.json").write_text("changed")
        with self.assertRaises(ValueError):
            trial.seal()


if __name__=="__main__":
    unittest.main()
