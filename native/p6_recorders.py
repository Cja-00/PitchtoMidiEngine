"""Add two private, silent test Sets with internal MIDI and post-Surge recording.

Check the exact known templates again. No physical input or external MIDI.
No application launch. The existing player project and inputs are read only.
"""
import argparse
import gzip
from xml.etree import ElementTree as ET

from p6_live import OUT, digest, exact, local_sets, recorded, value


def paired(data):
    s=gzip.decompress(data).decode("utf8")
    a=s.index("<MainSequencer>",s.index('<MidiTrack Id="13">'))
    b=s.index("</MainSequencer>",a)
    changed=exact(s[a:b],'<IsArmed Value="false" />','<IsArmed Value="true" />',1)
    s=s[:a]+changed+s[b:]
    master=ET.fromstring(s).find("LiveSet")
    tracks=master.find("Tracks")
    if not (value(master,"MasterTrack/DeviceChain/Mixer/Volume/Manual")=="0"
            and value(tracks[0],"DeviceChain/AudioInputRouting/Target")=="AudioIn/None"
            and value(tracks[2],"DeviceChain/MidiInputRouting/Target")=="MidiIn/Track.14/DeviceOut.0.-1"
            and value(tracks[2],"DeviceChain/MidiOutputRouting/Target")=="MidiOut/None"
            and value(tracks[3],"DeviceChain/AudioInputRouting/Target")=="AudioIn/Track.12/TrackOut"
            and sum(e.get("Value")=="true" for e in tracks.findall(".//IsArmed"))==2
            and all(value(t,"DeviceChain/MainSequencer/Recorder/IsArmed")=="true" for t in tracks[2:4])):
        raise ValueError("Invalid test isolation")
    return gzip.compress(s.encode("utf8"),mtime=0)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--create",action="store_true")
    args=ap.parse_args()
    route=local_sets()["P6 Route Check.als"]
    clips,files=recorded(gzip.decompress(route).decode("utf8"))
    if any((OUT/leaf).read_bytes()!=src.read_bytes() for leaf,src in files.items()):
        raise ValueError("Different imported DI")
    for part,original in [("Route",route),("DI",clips)]:
        if (OUT/f"P6 {part} Check.als").read_bytes()!=original:
            raise ValueError("Diagnostic Set changed")
        path=OUT/f"P6 {part} Paired.als"
        data=paired(original)
        if args.create:
            with path.open("xb") as f:
                f.write(data)
            if path.read_bytes()!=data:
                raise ValueError("Unexpected written Set")
        print(path,digest(data))


if __name__=="__main__":
    main()
