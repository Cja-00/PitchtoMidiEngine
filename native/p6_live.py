"""Make separate private Sets on the documented Live 11 test rig.

Uses the known empty v0.1 test Set. Optionally reuse the audio clip layout
from the earlier probe for a local reference run. Keeps the Surge device
byte for byte, including MPE settings. No DAW startup, writes to existing
projects, generic conversion or copies in the package.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import wave
from xml.etree import ElementTree as ET

MUSIC=Path.home()/"Music"
SOURCE=MUSIC/"PitchtoMidiEngine v0.1 Project/PitchtoMidiEngine v0.1.als"
OUT=MUSIC/"PitchtoMidiEngine P6 Project"
EXPECTED="8a7d7c4453022ba3574fcb21af36af771e1119dbe5295c2d3af2e43cbf71d45b"
BEFORE=(0x533F163D,0xDEEA4F17,0xA23FC378,0xEC2DF28F)
AFTER=(0x1376AAEB,0x26DE4979,0x9BE45240,0xE4D9572E)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def fields(words):
    return struct.unpack("<4i",struct.pack("<4I",*words))


def exact(data,a,b,n):
    if data.count(a)!=n:
        raise ValueError("Unexpected local template")
    return data.replace(a,b)


def value(element,path):
    return element.find(path).attrib["Value"]


def sequencer(xml,track,changes):
    a=xml.index("<MainSequencer>",xml.index(f'<AudioTrack Id="{track}">'))
    b=xml.index("</MainSequencer>",a)
    part=xml[a:b]
    for old,new in changes:
        part=exact(part,old,new,1)
    return xml[:a]+part+xml[b:]


def recorded(template):
    probe=SOURCE.with_name("Probe - Channel bends.als").read_bytes()
    if digest(probe)!="cf9d712fc3651c9dfcb7f1108281f23916cd1b27c6dd5f3a1bfb3fc9f854ba91":
        raise ValueError("Unexpected probe template")
    probe_xml=ET.fromstring(gzip.decompress(probe))
    example=probe_xml.find('LiveSet/Tracks/AudioTrack[@Id="8"]/DeviceChain/MainSequencer/Sample/ArrangerAutomation/Events/AudioClip')
    root=ET.fromstring(template)
    if (example is None or value(root,"LiveSet/MasterTrack/DeviceChain/Mixer/Tempo/Manual")!="120"
            or value(root,"LiveSet/Transport/LoopOn")!="false"):
        raise ValueError("Need the known original clock")
    out=Path(__file__).resolve().parents[1]/"bench-out"
    sources={}
    events=ET.Element("Events")
    start=4
    for i,c in enumerate(("P05","P02","P01","P03","P04")):
        source=out/"session-b"/"mono"/(c+".wav")
        meta=json.loads((out/"p6"/"ref"/"development"/(c+".json")).read_bytes())
        with wave.open(str(source),"rb") as f:
            n=f.getnframes()
            if (f.getparams()[:3]!=(1,3,48000) or n!=meta["frames"] or meta["split"]!="development"
                    or meta["card"]!=c or digest(source.read_bytes())!=meta["source"]):
                raise ValueError("Expected the development DI")
        rel="Samples/Imported/"+c+".wav"
        sources[rel]=source
        clip=ET.fromstring(ET.tostring(example))
        clip.set("Id",str(i))
        clip.set("Time",str(start))
        duration=n/24000
        for path,val in {"CurrentStart":start,"CurrentEnd":start+duration,"Loop/LoopEnd":duration,
                         "Loop/OutMarker":duration,"Loop/HiddenLoopEnd":duration,"TakeId":-1,
                         "Name":c,"IsWarped":"false","Fade":"false","Sync":"false",
                         "SampleRef/FileRef/RelativePath":rel,"SampleRef/FileRef/Path":(OUT/rel).as_posix(),
                         "SampleRef/LastModDate":int(source.stat().st_mtime),"SampleRef/DefaultDuration":n}.items():
            clip.find(path).set("Value",str(val))
        events.append(clip)
        print(c,"from",start/2,"to",(start+duration)/2,"seconds")
        start+=4*int(duration//4+2)
    xml=sequencer(template,14,[('<MonitoringEnum Value="0" />','<MonitoringEnum Value="2" />'),
                              ('<Events />',ET.tostring(events,encoding="unicode"))])
    ts=ET.fromstring(xml).find("LiveSet/Tracks")
    if (len(ts[0].findall(".//AudioClip"))!=5 or
            value(ts[0],"DeviceChain/MainSequencer/Recorder/IsArmed")!="false" or
            value(ts[3],"DeviceChain/MainSequencer/Recorder/IsArmed")!="true" or
            ET.tostring(ts[1])!=ET.tostring(root.find("LiveSet/Tracks")[1])):
        raise ValueError("Diagnostic routing changed")
    return gzip.compress(xml.encode("utf8"),mtime=0),sources


def local_sets():
    source=SOURCE.read_bytes()
    if digest(source)!=EXPECTED:
        raise ValueError("Different template. Create the P6 test in a new Set manually.")
    original=gzip.decompress(source).decode("utf8")
    tracks=ET.fromstring(original).find("LiveSet/Tracks")
    if tracks.findall(".//AudioClip") or tracks.findall(".//MidiClip") or len(tracks)!=6:
        raise ValueError("Expected the empty documented template")
    synth=ET.tostring(tracks[1].find(".//PluginDevice"))
    data=original
    for i,(a,b) in enumerate(zip(fields(BEFORE),fields(AFTER))):
        data=exact(data,f'<Fields.{i} Value="{a}" />',f'<Fields.{i} Value="{b}" />',2)
    state=lambda version:struct.pack("<7i",version,1,0,12,10,0,0).hex().upper()
    data=exact(data,state(0x504d4501),state(0x504d4502),2)
    data=exact(data,'PitchtoMidiEngine" />','PitchtoMidiEngine P6" />',4)
    # The diagnostic Set is silent at the master. Record only the synth's
    # post-mixer signal internally on track 4. Never arm the DI track.
    test=exact(data,'<Manual Value="0.1995262355" />','<Manual Value="0" />',1)
    start=test.index("<AudioInputRouting>")
    end=test.index("</AudioInputRouting>",start)
    routing=exact(test[start:end],"AudioIn/External/M1","AudioIn/None",1)
    routing=exact(routing,'Value="Ext. In"','Value="No Input"',1)
    routing=exact(routing,'Value="2"','Value=""',1)
    test=test[:start]+routing+test[end:]
    result={}
    for file,xml in (("PitchtoMidiEngine P6.als",data),("P6 Route Check.als",test)):
        root=ET.fromstring(xml)
        ts=root.find("LiveSet/Tracks")
        device=ts[0].find(".//PluginDevice")
        uids=device.findall(".//Vst3PluginInfo//Uid")
        if (ET.tostring(ts[1].find(".//PluginDevice"))!=synth or len(uids)!=2 or
                any(tuple(int(f.get("Value")) for f in uid)!=fields(AFTER) for uid in uids) or
                value(device,".//Vst3PluginInfo/Name")!="PitchtoMidiEngine P6" or
                value(ts[1],"DeviceChain/MidiInputRouting/Target")!="MidiIn/Track.14/DeviceOut.0.-1" or
                value(ts[3],"DeviceChain/AudioInputRouting/Target")!="AudioIn/Track.12/TrackOut" or
                any(e.get("Value")=="true" for e in ts.findall(".//IsArmed"))):
            raise ValueError("Unexpected routing or a changed receiver")
        if xml==test and (value(root,"LiveSet/MasterTrack/DeviceChain/Mixer/Volume/Manual")!="0" or
                          value(ts[0],"DeviceChain/AudioInputRouting/Target")!="AudioIn/None"):
            raise ValueError("Diagnostic isolation failed")
        result[file]=gzip.compress(xml.encode("utf8"),mtime=0)
    test=sequencer(test,8,[('<IsArmed Value="false" />','<IsArmed Value="true" />')])
    result["P6 Route Check.als"]=gzip.compress(test.encode("utf8"),mtime=0)
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--create",action="store_true",help="Create one new isolated local project folder")
    ap.add_argument("--recorded",action="store_true",help="Include the separate five-card local diagnostic Set")
    args=ap.parse_args()
    sets=local_sets()
    sources={}
    if args.recorded:
        sets["P6 DI Check.als"],sources=recorded(gzip.decompress(sets["P6 Route Check.als"]).decode("utf8"))
    if args.create:
        module=Path.home()/"AppData/Local/Programs/Common/VST3/PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3"
        tested=Path("bench-out/p6-package/validated-module.sha256").read_text().strip().lower()
        if tested!=digest(module.read_bytes()):
            raise ValueError("Install the validated local copy first")
        OUT.mkdir()
        (OUT/"Ableton Project Info").mkdir()
        if sources:
            (OUT/"Samples/Imported").mkdir(parents=True)
            for rel,src in sources.items():
                with (OUT/rel).open("xb") as f:
                    f.write(src.read_bytes())
                if digest((OUT/rel).read_bytes())!=digest(src.read_bytes()):
                    raise ValueError("Incorrect DI copy")
    for file,data in sets.items():
        print(file,digest(data))
        if args.create:
            with (OUT/file).open("xb") as f:
                f.write(data)
            if (OUT/file).read_bytes()!=data or digest(SOURCE.read_bytes())!=EXPECTED:
                raise ValueError("Unexpected file change")
    if args.create:
        print("Separate local Sets at",OUT)


if __name__=="__main__":
    main()
