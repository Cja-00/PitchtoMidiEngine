"""Compare Live's saved arrangement with the isolated sender on the same DI.
This is an internal route check. It cannot measure physical latency.
"""
from collections import Counter
from xml.etree import ElementTree as ET
import gzip
import statistics
from pathlib import Path
from phase6_capture import WORK, read, write, sha
from phase6_live_sound import PROJECT, START
from phase6_score import captured, decode

SEQ="DeviceChain/MainSequencer/"
MIDI=SEQ+"ClipTimeable/ArrangerAutomation/Events/MidiClip"
AUDIO=SEQ+"Sample/ArrangerAutomation/Events/AudioClip"
RATE=48000


def value(root, path):
    return root.find(path).attrib["Value"]


def read_notes(clip):
    if (float(clip.get("Time"))!=0 or float(value(clip,"CurrentStart"))!=0 or
            float(value(clip,"Loop/StartRelative"))!=0 or value(clip,"Loop/LoopOn")!="false"):
        raise ValueError("Expected an uninterrupted clip from timeline origin")
    notes={}
    for track in clip.findall("Notes/KeyTracks/KeyTrack"):
        key=int(value(track,"MidiKey"))
        for n in track.findall("Notes/MidiNoteEvent"):
            ident=int(n.attrib["NoteId"])
            if ident in notes or n.get("IsEnabled")!="true":
                raise ValueError("Disabled or duplicate recorded note")
            on=float(n.get("Time"))*500
            off=on+float(n.get("Duration"))*500
            if off<=on:
                raise ValueError("Empty note")
            notes[ident]=dict(on=on,off=off,key=key,velocity=float(n.get("Velocity")),
                              note=ident,cc={})
    for lane in clip.findall("Notes/PerNoteEventStore/EventLists/PerNoteEventList"):
        cc=lane.attrib["CC"]
        v=notes[int(lane.attrib["NoteId"])]["cc"]
        if cc in v:
            raise ValueError("Repeated expression lane")
        v[cc]=[(float(e.get("TimeOffset"))*500,float(e.get("Value")))
               for e in lane.findall("Events/PerNoteEvent")]
    return sorted(notes.values(),key=lambda n:(n["on"],n["key"]))


def arrangement(name):
    path=PROJECT/(name+".als")
    root=ET.fromstring(gzip.decompress(path.read_bytes())).find("LiveSet")
    tracks=root.find("Tracks")
    if ([x.tag for x in tracks[:4]]!=["AudioTrack","MidiTrack","MidiTrack","AudioTrack"] or
            float(value(root,"MasterTrack/DeviceChain/Mixer/Tempo/Manual"))!=120 or
            # Live saves the displayed -inf endpoint at its fader minimum.
            float(value(root,"MasterTrack/DeviceChain/Mixer/Volume/Manual")) not in
                (0.,.0003162277571) or
            value(root,"Transport/LoopOn")!="false" or
            value(tracks[0],"DeviceChain/AudioInputRouting/Target")!="AudioIn/None"):
        raise ValueError("Expected the silent, isolated test Set")
    clip,=tracks[2].findall(MIDI)
    synth,=tracks[3].findall(AUDIO)
    pathref=value(synth,"SampleRef/FileRef/RelativePath")
    if (float(value(synth,"CurrentStart"))!=0 or float(value(synth,"Loop/StartRelative"))!=0
            or not pathref.startswith("Samples/Recorded/")):
        raise ValueError("Unexpected post-mixer clip or start time")
    sources={}
    for src in tracks[0].findall(AUDIO):
        card=value(src,"Name")
        if (card in sources or card not in START or value(src,"IsWarped")!="false"
                or float(value(src,"CurrentStart"))!=START[card]*2
                or float(value(src,"Loop/StartRelative"))!=0
                or value(src,"SampleRef/FileRef/RelativePath")!="Samples/Imported/"+card+".wav"
                or sha(PROJECT/"Samples/Imported"/(card+".wav"))!=
                    read(WORK/"ref/development"/(card+".json"))["source"]):
            raise ValueError("Unexpected arrangement source")
        sources[card]=START[card]
    return dict(path=path.name,hash=sha(path),take=pathref,sources=sources,
                duration=float(value(clip,"CurrentEnd"))/2,notes=read_notes(clip))


def probe(route):
    rows=route["notes"]
    template=[(60,0,1800,[0,-171,0]),(64,200,1200,[0,341]),(69,1200,2000,[0])]
    origin=rows[0]["on"]
    result=[]
    for n,(key,on,off,bends) in zip(rows,template,strict=True):
        lane=[]
        for t,v in n["cc"].get("-2",[]):
            if not lane or lane[-1]!=v:
                lane.append(v)
        result.append(dict(key=n["key"],onError=n["on"]-origin-on,offError=n["off"]-origin-off,
                      bends=lane,passed=n["key"]==key and n["velocity"]==96 and bends==lane
                      and max(abs(n["on"]-origin-on),abs(n["off"]-origin-off))<.03))
    return result


def reference(card):
    voices,issues,_=decode(captured(WORK/"Built/1p6",card,
                                read(WORK/"ref/development"/(card+".json")),"requested"))
    if issues or any(v["off"] is None for v in voices):
        raise ValueError("Need an intact reference sender stream")
    start=1000*START[card]
    return [dict(card=card,id=v["id"],key=v["key"],velocity=v["velocity"],
                 on=start+v["on"]/48,off=start+v["off"]/48,
                 initial=round(8192*(v["initial"]-v["key"])/48),
                 points=len(v["points"])) for v in voices]


def compare(rows):
    """Pair the nearest unused On of the same key within 40 ms. No time shift."""
    expected=[n for card in START for n in reference(card)]
    pool={n["note"]:n for n in rows}
    pairs=[]
    missing=[]
    for e in expected:
        gap,i=min(((abs(v["on"]-e["on"]),i) for i,v in pool.items()
                   if v["key"]==e["key"]),default=(1e9,-1))
        if gap>40:
            missing.append(e)
            continue
        n=pool.pop(i)
        pitches=n["cc"].get("-2",[])
        pairs.append(dict(**e,note=i,deltaOn=n["on"]-e["on"],deltaOff=n["off"]-e["off"],
                          deltaVelocity=n["velocity"]-e["velocity"],pitchPoints=len(pitches),
                          firstError=pitches[0][1]-e["initial"] if pitches else None))
    summary={}
    for c in START:
        subset=[p for p in pairs if p["card"]==c]
        line=dict(reference=sum(v["card"]==c for v in expected),paired=len(subset),
                  velocityExact=sum(not v["deltaVelocity"] for v in subset),
                  startsWithBend=sum(v["initial"]!=0 for v in subset),
                  initialExact=sum(v["firstError"]==0 for v in subset),
                  pitchLanes=sum(v["pitchPoints"]>0 for v in subset))
        for k in ["deltaOn","deltaOff","deltaVelocity","firstError"]:
            obs=[v[k] for v in subset if v[k] is not None]
            line[k]=[min(obs),statistics.median(obs),max(obs)] if obs else None
        summary[c]=line
    return dict(matched=pairs,missing=missing,extra=list(pool),summary=summary,
                laneCounts=dict(Counter(k for n in rows for k in n["cc"])))


def main():
    route=arrangement("P6 Route Paired")
    recorded=arrangement("P6 DI Paired")
    if route["sources"] or recorded["sources"]!=START or recorded["duration"]<277:
        raise ValueError("Unexpected DI session")
    checks=probe(route)
    report=compare(recorded["notes"])
    print("Probe",checks)
    print("Total",len(recorded["notes"]),"matched",len(report["matched"]),
          "missing",len(report["missing"]),"extra",len(report["extra"]),report["laneCounts"])
    for card,d in report["summary"].items():
        print(card,d)
    dest=WORK/"LiveMIDI"
    dest.mkdir()
    write(dest/"report.json",dict(route=route,recorded=recorded,checks=checks,report=report,
          analysis=sha(Path(__file__)),sender=sha(WORK/"Built/1p6/run.json")))


if __name__=="__main__":
    main()
