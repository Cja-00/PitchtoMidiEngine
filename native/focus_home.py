"""Create a private offline comparison kit from the verified v0.6 installation.

The experiment data, installers, recordings and third-party software are
neither needed nor included. This command never changes an installation.
"""
import argparse
import gzip
import io
import json
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
import zipfile

import focus_player as player
from focus_player import need, sha

TARGET=Path('bench-out/v06-home/PitchtoMidiEngine-0.6.0-Home-Windows-x64.zip')
SHEET=Path('docs/44-v0.6-home.html')
TOP='PitchtoMidiEngine v0.6 Home/'
STATES={
    'PitchtoMidiEngine v0.6.als':
        '69aeb5bceab5dbd9cc8c114a8e3406e86730a1e990e9a756d1c5b7c19f20227c',
    'PitchtoMidiEngine v0.6 Original Release.als':
        '75333e8030b236819214963cef10d405d73ae980879300a484f38dadec7cc8ef',
}
NOTES=r"""PITCHTOMIDIENGINE v0.6.0 FOCUS
Private home comparison  /  Windows x64

On the development laptop, use the installed copies in Music.
On a second PC, extract the entire archive to a local folder. You need
Ableton Live and the Surge XT VST3. The reference versions are Live 11
Intro 11.3.43 and Surge XT 1.3.4. They are separate installations.

1. With Live closed, copy the whole PitchtoMidiEngine v0.6.vst3 folder
   from Plugin into the user's VST3 folder. In File Explorer this is
   %LOCALAPPDATA%\Programs\Common\VST3
   Keep Contents and all the licence notices inside the bundle.
   Leave older versions in place. Avoid installing a second copy of v0.6.

2. Keep the PitchtoMidiEngine v0.6 Project folder together. Copy it to
   Music if convenient. Start Live with its usual VST3 scan. Check that
   PitchtoMidiEngine v0.6 and Surge XT are available. Use a fresh project
   copy if you plan to save changes. Both Live Sets contain device settings.
   They contain no clips. The main Set has the shorter amp release.

3. Open PitchtoMidiEngine v0.6.als. Turn the monitors down first. Feed
   clean mono guitar to the DI track, saved on input 2. Both monitors
   should say In. For live play, leave transport stopped and tracks
   unarmed. Use Mute, +0 dB, 16 ms and Channel bends on the sender.
   Keep the saved Surge MPE setting and 48-semitone member range.
   The Original Release Set is for listening to longer synth tails.

4. Open Home test.html offline. Choose the six-minute route or take
   about 18 minutes for everything. Play each test on both trackers.
   Open the DI device with the wrench and switch Tracker between Focus
   and Clarity (v0.5) with the strings muted. Switching cuts live voices.
   No separate v0.5 install is needed for this comparison. Copy your
   notes out of the worksheet before refreshing or closing it.

Priorities
Hold low C with the sustainer on. Does a wrong note appear above it?
Add a soft G3 or C3. Does it start, survive three seconds and stop
independently? Compare a ringing chord into a run and short repeats.
Keep a note of the sample rate and buffer. A short synth release
helps distinguish note ends from overlapping tails.

Rollback
Use Clarity inside v0.6 or reopen your earlier Set with its matching
plugin. To remove v0.6 later, close Live and move only its bundle out
of the VST3 folder. Keep it if you need projects saved with that device.

Keep this private test kit on your own systems. File checksums are
in SHA256SUMS.txt. There is no automatic installer or network step.
"""


def files():
    installed=player.plan()
    player.check(installed,True)
    evidence=json.loads(player.RECEIPT.read_bytes())
    sheet=SHEET.read_bytes()
    need(sha(sheet)==evidence[SHEET.as_posix()],'Home worksheet changed')
    body={'READ ME FIRST.txt':NOTES.replace('\n','\r\n').encode('utf8'),'Home test.html':sheet}
    for path,data in installed.items():
        if path.is_relative_to(player.VST):
            name='Plugin/'+path.relative_to(player.VST).as_posix()
        else:
            need(path.parent==player.PROJECT and sha(data)==STATES[path.name],'Different Live Set')
            root=ET.fromstring(gzip.decompress(data))
            names=[t.attrib['Value'] for t in root.findall('.//Vst3PluginInfo/Name')]
            need(names==['PitchtoMidiEngine v0.6','Surge XT'] and
                 not root.findall('.//AudioClip') and not root.findall('.//MidiClip'),
                 'Unexpected devices or clips')
            for entry in root.findall('.//FileRef'):
                f=entry.find('Path').attrib['Value']
                need(f.endswith(('/Reverb Default.adv','/Dotted Eighth Note.adv')) and
                     entry.find('OriginalFileSize').attrib['Value']=='0','External content')
            name=player.PROJECT.name+'/'+path.name
        need(name not in body and path.read_bytes()==data,'Different installed file')
        body[name]=data
    need(len(body)==9 and sum(k.endswith('.als') for k in body)==2,'Wrong payload')
    body['SHA256SUMS.txt']=''.join(f'{sha(v)}  {k}\r\n' for k,v in sorted(body.items())).encode('utf8')
    body[player.PROJECT.name+'/Ableton Project Info/']=b''
    return {TOP+k:v for k,v in body.items()}


def archive(body):
    dest=io.BytesIO()
    with zipfile.ZipFile(dest,'w') as z:
        for k,v in sorted(body.items()):
            entry=zipfile.ZipInfo(k,(2026,12,25,0,0,0))
            entry.create_system=0
            entry.external_attr=0x10 if k.endswith('/') else 0x20
            z.writestr(entry,v,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return dest.getvalue()


def check(body,raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(z.namelist()==sorted(body) and z.testzip() is None,'Incomplete archive')
        for name,data in body.items():
            p=PurePosixPath(name)
            need(not p.is_absolute() and '..' not in p.parts and ':' not in name and '\\' not in name
                 and z.read(name)==data and z.getinfo(name).is_dir()==name.endswith('/'),
                 'Unexpected member '+name)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=('build','verify'))
    args=ap.parse_args()
    body=files()
    raw=archive(body)
    check(body,raw)
    if args.action=='build':
        TARGET.parent.mkdir()
        with TARGET.open('xb') as file:
            file.write(raw)
    actual=TARGET.read_bytes()
    check(body,actual)
    need(actual==raw,'Archive changed')
    print('Private comparison kit',TARGET,len(raw),sha(actual))
