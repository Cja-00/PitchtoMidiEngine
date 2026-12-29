"""Record-layout and per-function stack usage for the pinned Windows P6 build.

Compile the exact sources into a separate analysis folder. Compare each COFF
object to the Release build, discounting the four-byte COFF timestamp only.
These are static sizes, not a dynamic call-chain high-water measurement.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"bench-out/p6-native"
TOOLS=Path(os.environ.get("USERPROFILE",""))/"AppData/Local/PitchtoMidiEngine/tools"
COMPILER=TOOLS/"compiler/bin/clang++.exe"
SIZES={"pitch::Engine::Core","pitch::Batch","pitch::Poly","pitch::Duet","pitch::PartialFrame",
       "pitch::Stack","pitch::Harmonics","pme::Plugin","pme::Automation","pme::Capture","pme::Capture::Log"}


def normalized(data):
    if data[:2]!=b"\x64\x86" or len(data)<20:
        raise ValueError("Expected x64 COFF")
    return hashlib.sha256(data[:4]+bytes(4)+data[8:]).hexdigest()


def sizes(text):
    rows={}
    for record in text.split("*** Dumping AST Record Layout"):
        title=re.match(r"\s*0 \| (?:struct|class) ([^\r\n]+)",record)
        if title and title[1].strip() in SIZES:
            name=title[1].strip()
            size=int(re.search(r"\[sizeof=(\d+),",record)[1])
            if rows.setdefault(name,size)!=size:
                raise ValueError("Conflicting size "+name)
    return rows


def audit(folder,name,target):
    source=ROOT/"native"/(name+".cpp")
    obj=folder/(name+".cpp.obj")
    baseline=BUILD/"CMakeFiles"/(target+".dir")/obj.name
    defines=["-DNOMINMAX","-DPME_PHASE6=1"]
    if name=="plugin":
        defines.append("-DPitchtoMidiEngine_EXPORTS")
    flags=defines+["-DUNICODE","-DWIN32_LEAN_AND_MEAN","-D_UNICODE","-I"+BUILD.as_posix(),
                   "-isystem",(TOOLS/"interfaces").as_posix(),"-O3","-DNDEBUG","-std=gnu++20",
                   "-Wall","-Wextra","-ffp-contract=off","-Xclang","-fdump-record-layouts",
                   "-fstack-usage","-o",str(obj),"-c",str(source)]
    result=subprocess.run([str(COMPILER),*flags],cwd=folder,capture_output=True,timeout=120)
    (folder/(name+".txt")).write_bytes(result.stdout)
    (folder/(name+".log")).write_bytes(result.stderr)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-1000:])
    measured,original=normalized(obj.read_bytes()),normalized(baseline.read_bytes())
    frames=[]
    su,=folder.glob(name+"*.su")
    for line in su.read_text(encoding="utf8").splitlines():
        fn,size,kind=line.split("\t")
        frames.append(dict(symbol=fn.rsplit(":",1)[-1],bytes=int(size),type=kind))
    if not frames:
        raise ValueError("Missing static stack sizes")
    frames.sort(key=lambda row:-row["bytes"])
    return dict(reference=original,observed=measured,same=measured==original,
                sizes=sizes(result.stdout.decode(errors="replace")),frames=frames)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    args=ap.parse_args()
    if not re.fullmatch("[a-zA-Z0-9]+",args.name):
        ap.error("Use a fresh alphanumeric name")
    dest=ROOT/"bench-out/p6"/args.name
    dest.mkdir()
    results={}
    for part,target in (("plugin","PitchtoMidiEngine"),("engine","analysis")):
        report=results[part]=audit(dest,part,target)
        print(part,"matched",report["same"],report["sizes"],
              len(report["frames"]),"routines. Largest",report["frames"][0])
    (dest/"report.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
    missing=SIZES-set().union(*(r["sizes"] for r in results.values()))
    if missing or not all(z["same"] for z in results.values()):
        raise ValueError(f"Check object equivalence and missing layouts {sorted(missing)}")


if __name__=="__main__":
    main()
