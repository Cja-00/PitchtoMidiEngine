"""Local, matched VST3 event capture. No synth, MIDI device or DAW required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import numpy as np
from session_b import ROOT, RATE, load_card, sha

PLUGINS = {"joint": Path("bench-out/native/PitchtoMidiEngine.vst3/Contents/x86_64-win/PitchtoMidiEngine.vst3"),
           "installed": Path.home()/"AppData/Local/Programs/Common/VST3/PitchtoMidiEngine.vst3/Contents/x86_64-win/PitchtoMidiEngine.vst3",
           "mg3": Path(os.getenv("ProgramFiles", "C:/Program Files"))/"Common Files/VST3/MIDI Guitar 3.vst3"}
# Approximate acoustic entries from the DI only. No data from a tracker.
# Used solely to select identical excerpts before either VST3 sees audio.
SOLOS = {
    "N01": ([4.39,19.17,33.26,46.25,63.64,78.70,93.10,105.85,119.35,134.23,149.76,162.38,177.6,191.01,207.19],[36]*15),
    "N02": ([3.17,16.32,28.08,38.57,48.75,59.40,73.45,86.65,98.03,110.89,120.94,133.19],[48,55]*6),
    "N06": ([5.58,20.65,36.98,51.21,65.61,79.97],[48,36]*3),
    "P05": ([4.25,23.34,45.10],[48,55,64]),
}


def solos():
    # A paired attack screen only. Never score natural releases on this montage.
    parts, marks = [], []
    for card in ["N01","N02","N06"]:
        x = load_card(card)
        times, keys = SOLOS[card]
        for t,k in zip(times,keys):
            start = round((t-.35)*RATE)
            clip = x[start:start+2*RATE].copy()
            assert len(clip)==2*RATE
            # Suppress splice transients well clear of each attack.
            fade = np.linspace(0,1,480)
            clip[:480] *= fade
            clip[-480:] *= fade[::-1]
            marks.append(dict(card=card,key=k,originalStart=start,start=len(parts)*len(clip)))
            parts.append(clip)
    return np.concatenate(parts),marks


def render(host,plugin,source,state,width,pace):
    command=[str(host),str(plugin.resolve()),str(RATE),str(width)]
    if state:
        command += ["--load",str(state)]
    env = dict(os.environ)
    env.pop("PME_PACED",None)
    if pace:
        env["PME_PACED"]="1"
    result=subprocess.run(command,input=source,capture_output=True,env=env,timeout=len(source)/4/RATE*2+40)
    log=result.stderr.decode(errors="replace")
    if result.returncode or f"processed={len(source)//4}" not in log.splitlines():
        raise RuntimeError(log[-500:])
    return result.stdout,log


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("plugin",choices=PLUGINS)
    parser.add_argument("cards",nargs="+",choices=["solos","P01","P02","P03","P04","P05","N01","N02","N06","Z01"])
    parser.add_argument("--width",type=int,default=64,choices=[32,64,128,256])
    parser.add_argument("--host",type=Path,default=Path("bench-out/native/event-test.exe"))
    parser.add_argument("--fast",action="store_true",help="Allow unpaced local engine smoke runs only")
    args=parser.parse_args()
    if not args.name.isalnum() or (args.fast and args.plugin=="mg3"):
        parser.error("Use alphanumeric run names. MG3 requires paced replay.")
    state=ROOT/"mg3.bin" if args.plugin=="mg3" else None
    plugin=PLUGINS[args.plugin]
    folder=ROOT/args.name
    folder.mkdir()
    manifest=dict(rate=RATE,width=args.width,plugin=args.plugin,binary=sha(plugin),host=sha(args.host),
                  preset=sha(state) if state else None,pace=not args.fast,cards={})
    for card in args.cards:
        x,marks=solos() if card=="solos" else (load_card(card),[])
        buf=x.astype("<f4",copy=False).tobytes()
        if sha(plugin)!=manifest["binary"] or sha(args.host)!=manifest["host"] or (state and sha(state)!=manifest["preset"]):
            raise RuntimeError("Build or patch changed")
        result,log=render(args.host,plugin,buf,state,args.width,not args.fast)
        (folder/(card+".csv")).write_bytes(result)
        (folder/(card+".txt")).write_bytes(log.encode())
        events=[l.split(b",") for l in result.splitlines()]
        ons=sum(e[3]==b"0" for e in events)
        manifest["cards"][card]=dict(frames=len(x),input=hashlib.sha256(buf).hexdigest(),
            events=hashlib.sha256(result).hexdigest(),starts=ons,marks=marks)
        (folder/"run.json").write_text(json.dumps(manifest,indent=2))
        print(card,len(x),"samples",ons,"starts",log.splitlines()[-2],flush=True)
        if args.plugin=="mg3" and not ons:
            raise RuntimeError("No reference events, investigate the routing or trial state")


if __name__=="__main__":
    main()
