"""Replay untrimmed development takes at the existing control settings."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from session_b import RATE, ROOT, load_card, sha


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--exe",type=Path,default=Path("bench-out/native/replay-native.exe"))
    parser.add_argument("--name",default="gate")
    args=parser.parse_args()
    if not args.name.isalnum():
        parser.error("Use a new alphanumeric run name")
    folder=ROOT/args.name
    folder.mkdir()
    binary=sha(args.exe)
    for card in ["P05","Z01","N01","N02","N06","P02","P01","P03","P04"]:
        x=load_card(card)
        runs=[(0,0),(5,0)]
        if card in ["P05","Z01","N01","N02","N06","P02"]:
            runs += [(0,6),(0,12)]
        for mode,gain in runs:
            if binary!=sha(args.exe):
                raise RuntimeError("Build changed")
            header=struct.pack("<4i",RATE,len(x),mode,64)
            result=subprocess.run([str(args.exe),"--sensitivity",str(gain)],
                                  input=header+x.astype("<f8").tobytes(),capture_output=True,check=True)
            data=json.loads(result.stdout)
            data.update(card=card,mode=mode,sensitivity=gain,rate=RATE,width=64,frames=len(x),
                        binary=binary,source=sha(ROOT/"mono"/(card+".wav")))
            (folder/f"{card}-{mode}-{gain}.json").write_text(json.dumps(data))
            print(card,mode,gain,sum(e[1]==0 for e in data["events"]),"starts",flush=True)


if __name__=="__main__":
    main()
