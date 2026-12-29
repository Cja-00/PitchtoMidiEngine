"""Private Live 11 test Sets. Only the documented empty local template.

The receiver remains the user's own installed Surge XT Init Saw instance.
The short-release copy changes a single amplitude-envelope value in that
copy. No synth state, project or recorded signal goes in the package.
"""
import argparse
import gzip
from pathlib import Path
import re
import struct
import sys
from xml.etree import ElementTree as ET

if __package__:
    from .stage import IDENTITY, BASE, OUT, PRODUCT, MODULE, STATE
else:
    from stage import IDENTITY, BASE, OUT, PRODUCT, MODULE, STATE
sys.path.insert(0,str(BASE))
import p6_live as original

PROJECT = Path.home()/"Music"/(PRODUCT+" Project")
PLAYER = PRODUCT+".als"
COMPARE = PRODUCT+" Original Release.als"
ROUTE = "v0.4 Route Check.als"
DI = "v0.4 DI Check.als"
FALL = -6.5
LINE = b'<a_env1_release type="2" value="-5.00000000000000" deform_type="0" />'


def surge_state(data):
    tracks=ET.fromstring(data).find("LiveSet/Tracks")
    device=tracks[1].find(".//PluginDevice")
    if (len(device.findall(".//ProcessorState"))!=1 or
        original.value(device,".//Vst3PluginInfo/Name")!="Surge XT"):
        raise ValueError("Need the verified receiver")
    blob=bytes.fromhex(device.find(".//ProcessorState").text)
    if (blob[:4]!=b"sub3" or len(blob)!=52046 or b'<mpeEnabled v="1"' not in blob or
        b'<mpePitchBendRange v="48"' not in blob or b'<scenemode type="0" value="0"' not in blob):
        raise ValueError("Unexpected receiver state")
    return blob


def release(blob, fall):
    if fall not in (-5,FALL,-7):
        raise ValueError("Unsupported comparison")
    line=LINE.replace(b"-5.00000000000000",f"{fall:.14f}".encode("ascii"))
    out=original.exact(blob,LINE,line,1)
    if len(blob)!=len(out):
        raise ValueError("Patch size changed")
    return out


def processor(data):
    """Return the local receiver state from a compressed private Set."""
    return surge_state(gzip.decompress(data))


def adapt(template,short,diagnostic):
    data=gzip.decompress(template).decode("utf8")
    old=surge_state(data)
    for i,(a,b) in enumerate(zip(original.fields(original.AFTER),original.fields(IDENTITY))):
        data=original.exact(data,f'<Fields.{i} Value="{a}" />',f'<Fields.{i} Value="{b}" />',2)
    def sender(version):
        return struct.pack("<7i",version,1,0,12,10,0,0).hex().upper()
    data=original.exact(data,sender(0x504d4502),sender(STATE),2)
    data=original.exact(data,'PitchtoMidiEngine P6" />',PRODUCT+'" />',4)
    new=release(old,FALL if short else -5)
    if short:
        entries=[m for m in re.finditer(r'<ProcessorState>([\s0-9a-fA-F]+)</ProcessorState>',data)
                 if bytes.fromhex(m[1])==old]
        if len(entries)!=1:
            raise ValueError("Ambiguous patch")
        entry=entries[0]
        digits=iter(new.hex().upper())
        encoded="".join(x if x.isspace() else next(digits) for x in entry[1])
        data=data[:entry.start(1)]+encoded+data[entry.end(1):]
    root=ET.fromstring(data)
    tracks=root.find("LiveSet/Tracks")
    armed=[int(t.get("Id")) for t in tracks if t.find('.//IsArmed[@Value="true"]') is not None]
    device=tracks[0].find(".//PluginDevice")
    uids=device.findall(".//Vst3PluginInfo//Uid")
    if not (surge_state(data)==new and len(uids)==2 and
        all(tuple(int(i.get("Value")) for i in uid)==original.fields(IDENTITY) for uid in uids)
        and original.value(device,".//Vst3PluginInfo/Name")==PRODUCT
        and original.value(tracks[1],"DeviceChain/MidiInputRouting/Target")=="MidiIn/Track.14/DeviceOut.0.-1"
        and original.value(tracks[3],"DeviceChain/AudioInputRouting/Target")=="AudioIn/Track.12/TrackOut"
        and original.value(tracks[0],"DeviceChain/AudioInputRouting/Target")==
            ("AudioIn/None" if diagnostic else "AudioIn/External/M1")
        and original.value(root,"LiveSet/MasterTrack/DeviceChain/Mixer/Volume/Manual")==
            ("0" if diagnostic else "0.1995262355")
        and armed==([8] if diagnostic else [])
        and all(original.value(t,"DeviceChain/MainSequencer/MonitoringEnum")=="0" for t in tracks[:2])):
        raise ValueError("Unexpected device, monitoring, route, level or arming")
    return gzip.compress(data.encode("utf8"),mtime=0)


def sets(checks=False):
    pool=original.local_sets()
    empty=pool["PitchtoMidiEngine P6.als"]
    output={PLAYER:adapt(empty,True,False),COMPARE:adapt(empty,False,False)}
    sources={}
    if checks:
        output[ROUTE]=adapt(pool["P6 Route Check.als"],True,True)
        # Reuse the established development-only loader with a private path.
        before=original.OUT
        try:
            original.OUT=PROJECT
            output[DI],sources=original.recorded(gzip.decompress(output[ROUTE]).decode("utf8"))
        finally:
            original.OUT=before
        if processor(output[DI])!=processor(output[PLAYER]):
            raise ValueError("Player and check patches must agree")
    return output,sources


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--checks",action="store_true")
    ap.add_argument("--create",action="store_true")
    args=ap.parse_args()
    output,sources=sets(args.checks)
    for name,data in output.items():
        print(name,original.digest(data))
    if not args.create:
        return
    installed=Path.home()/"AppData/Local/Programs/Common/VST3"/MODULE
    if original.digest(installed.read_bytes())!=(OUT/"v04-package/validated-module.sha256").read_text().strip().lower():
        raise ValueError("Install the validated module first")
    PROJECT.mkdir()
    (PROJECT/"Ableton Project Info").mkdir()
    if sources:
        (PROJECT/"Samples/Imported").mkdir(parents=True)
    for name in list(output)+list(sources):
        path=PROJECT/name
        if not path.resolve().is_relative_to(PROJECT.resolve()):
            raise ValueError("File outside the private project")
        data=sources[name].read_bytes() if name in sources else output[name]
        with path.open("xb") as f:
            f.write(data)
        if path.read_bytes()!=data:
            raise IOError(str(path))
    if original.digest(original.SOURCE.read_bytes())!=original.EXPECTED:
        raise ValueError("Template changed")
    print("Created",PROJECT)


if __name__=="__main__":
    main()
