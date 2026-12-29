"""Run the existing deterministic host and receiver suites with the new identity."""
import argparse
import os
from pathlib import Path
import re
import subprocess

from stage import BASE, BUNDLE, OUT, replace


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("suite",choices=("grid","receiver"))
    ap.add_argument("name")
    ap.add_argument("--build",default="v04-articulate")
    args=ap.parse_args()
    if not all(re.fullmatch("v04-[A-Za-z0-9-]+",s) for s in (args.name,args.build)):
        ap.error("Use private v04- directories")
    js="phase6-grid.mjs" if args.suite=="grid" else "receiver.mjs"
    text=(BASE/js).read_text(encoding="utf8")
    text=text.replace("'../bench/","'../../bench/").replace("'./screen.mjs'","'../../native/screen.mjs'")
    text=text.replace("PitchtoMidiEngine P6.vst3",BUNDLE)
    if args.suite=="grid":
        text=replace(text,"/^p6-","/^v04-")
        text=replace(text,"build='p6-native'","build='v04-articulate'")
        tail=args.build
    else:
        text=replace(text,"'bench-out/p6-native'",f"'bench-out/{args.build}'")
        tail="--p6"
    scripts=OUT/"v04-integration"
    scripts.mkdir(exist_ok=True)
    path=scripts/(args.name+"-"+js)
    with path.open("x",encoding="utf8") as f:
        f.write(text)
    env={k:v for k,v in os.environ.items() if not k.startswith(("PITCH_","RAPID_"))}
    subprocess.run(["node",str(path),args.name,tail],check=True,env=env)


if __name__=="__main__":
    main()
