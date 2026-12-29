"""Small, in-memory checks independent of the DAW, plugins and private media."""
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import phase6_live_midi as route
import phase6_live_replay as replay
import phase6_alignment as alignment


def clip():
    return ET.fromstring("""
    <MidiClip Time="0">
      <CurrentStart Value="0"/>
      <Loop><StartRelative Value="0"/><LoopOn Value="false"/></Loop>
      <Notes>
        <KeyTracks>
          <KeyTrack>
            <MidiKey Value="36"/>
            <Notes><MidiNoteEvent Time="1" Duration="2" IsEnabled="true" Velocity="89" NoteId="7"/></Notes>
          </KeyTrack>
        </KeyTracks>
        <PerNoteEventStore><EventLists>
          <PerNoteEventList NoteId="7" CC="-2"><Events>
            <PerNoteEvent TimeOffset="0" Value="-7"/>
            <PerNoteEvent TimeOffset=".25" Value="0"/>
          </Events></PerNoteEventList>
        </EventLists></PerNoteEventStore>
      </Notes>
    </MidiClip>""")


class LiveTest(unittest.TestCase):
    def test_units(self):
        row,=route.read_notes(clip())
        self.assertEqual([row[k] for k in ("on","off","key","velocity","note")],
                         [500.,1500.,36,89,7])
        self.assertEqual(row["cc"]["-2"],[(0.,-7.),(125.,0.)])

    def test_ambiguous_offsets_or_lanes(self):
        for path,key,bad in [("CurrentStart","Value","1"),("Loop/LoopOn","Value","true"),
                             (".//MidiNoteEvent","Duration","0"),(".//MidiNoteEvent","IsEnabled","false")]:
            data=clip()
            data.find(path).set(key,bad)
            with self.assertRaises(ValueError):
                route.read_notes(data)
        data=clip()
        lists=data.find(".//EventLists")
        lists.append(lists[0])
        with self.assertRaises(ValueError):
            route.read_notes(data)

    def test_failures_stay_visible(self):
        notes=route.read_notes(clip())
        def expected(c):
            if c!="P05":
                return []
            e=dict(card=c,key=36,on=502.,off=1520.,velocity=91,initial=12)
            return [e,dict(e,key=37),dict(e,on=520.)]
        with patch.object(route,"reference",expected):
            result=route.compare(notes+[dict(notes[0],note=9,on=570.)])
        self.assertEqual(len(result["matched"]),1)
        self.assertEqual(len(result["missing"]),2)
        self.assertEqual(result["extra"],[9])
        row=result["matched"][0]
        self.assertEqual([row[k] for k in ("deltaOn","deltaOff","deltaVelocity","firstError")],
                         [-2.,-20.,-2.,-19.])

    def test_sender_pairing_requires_every_field(self):
        note,=route.read_notes(clip())
        voice=dict(on=24000,off=72000,key=36,id=5,ch=2,velocity=89,
                   initial=36-7*48/8192,points=[[24000,36]])
        ok=replay.match([note],[voice])
        self.assertEqual(ok["exact"],1)
        for field,value,tally in (("velocity",90,"sameVelocity"),("initial",36.,"samePitch"),
                                  ("key",35,"sameKeyStart"),("on",24001,"sameKeyStart"),
                                  ("off",72001,"sameRelease")):
            changed=replay.match([note],[{**voice,field:value}])
            self.assertEqual(changed["exact"],0)
            self.assertEqual(changed[tally],0)
        for copy in ([note,note],[dict(note,on=500.01)]):
            with self.assertRaises(ValueError):
                replay.match(copy,[voice])

    def test_prefix_offsets_and_unclosed_voice(self):
        e=(b"70,128,0,65535,2,129,7,-1,64\n70,128,0,0,2,48,76,3,0\n"
           b"128,200,0,1,2,48,0,3,0\n128,200,0,65535,2,129,0,-1,64\n")
        events,vs=replay.wire(e,64,200)
        self.assertEqual([v[0] for v in events],[6,6,64,64])
        self.assertEqual(vs[0]["initial"],48+7*48/8192)
        for bad in (e.replace(b",128,0,0",b",127,0,0"),e.replace(b"70,128",b"60,128"),
                    e.replace(b",0,0,2",b",0,0,1"),e.split(b"128,200")[0]):
            with self.assertRaises(ValueError):
                replay.wire(bad,64,200)
        _,cut=replay.wire(e.split(b"128,200")[0],64,200,require_closed=False)
        self.assertIsNone(cut[0]["off"])

    def test_voicings_offsets_and_nominal_pitch(self):
        keys=[48,55,64,71]
        def matches(*pitch):
            return alignment.exact([dict(pitch=v) for v in pitch],keys)
        self.assertTrue(matches(71.2,64.3,47.5,55.5))
        self.assertFalse(matches(36,55,64,71))
        self.assertFalse(matches(48,55,64,71,71))
        self.assertFalse(matches(48,55,64.51,71))
        for c,n in (("P02",384),("P05",384),("P04",48)):
            self.assertEqual(len(set(alignment.alignments(c))),n)
        for c in ("N01","R01"):
            with self.assertRaises(ValueError):
                alignment.alignments(c)


if __name__=="__main__":
    unittest.main()
