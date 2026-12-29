"""Run verified development protocols with the v0.6 and Clarity defaults.

Each adapter only changes the release paths and selectors. The offline
reference generation, actual blends, matching, thresholds and failure
rules are in the previously measured, pinned v0.5 scripts.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import v05_suite as before
from v06_eval import OUT, PREVIOUS, CLARITY, digest, read, sha
from v06_compare import PIN, need

HERE=Path(__file__).resolve().parent
MORE=("balance","held","motion","intervals","returns","texture","layers","chord_motion",
      "handoff","fronts","pairs","stops","frets","damping","swaps")
OLD=before.SUITES
NAMES=OLD+MORE
DEST=OUT / "runners"


def adapt(name):
    need(name in NAMES, "Unknown suite")
    receipt=PREVIOUS/"candidate.json"
    need(sha(receipt)==PIN, "Different starting point")
    key="v05_"+(name if name in MORE else "suite")+".py"
    need(sha(HERE/key)==read(receipt)["bench/"+key],key)
    src=(HERE/key).read_text(encoding="utf8") if name in MORE else before.adapt(name).decode("utf8")
    need("from v05_eval import" in src, "Missing evaluation import")
    src=src.replace("from v05_eval import","from v06_eval import")
    src=src.replace("ARTICULATE","CLARITY").replace("16777215",str(CLARITY))
    src=src.replace("v05-candidate","v06-focus").replace("v05-","v06-")
    src=src.replace("v04-articulate","v05-candidate").replace("v04-evidence","v05-candidate-evidence")
    src=src.replace("0x7fffffff","0xffffffff")
    src=src.replace("from v05_texture import","from v06_texture import")
    src=src.replace("from v05_clock import","from v06_clock import")
    src=src.replace("from native.v05.stage import","from native.v06.stage import")
    if name in ("sound","alignment"):
        src=src.replace("Clarity","Focus").replace("Articulate","Clarity")
    if name=="dynamics":
        original="NO_DYNAMICS = ((1 << 31) - 1) ^ (1 << 12)"
        need(original in src,"Unknown velocity switch")
        src=src.replace(original,"NO_DYNAMICS = 0xbfffffff")
    if name=="clock":
        src=src.replace("'v05'","'v06'").replace("v05=","v06=")
    # The imported helpers (cards, conversions, blends) are unchanged. Record
    # their original checksums, independent of the staged runner's directory.
    src=src.replace("Path(__file__).with_name(", "Path('bench/v06_suite.py').with_name(")
    src=src.replace("Path(__file__).resolve().parents[1]", "Path('bench/v06_suite.py').resolve().parents[1]")
    return src.encode("utf8")


def stage(name):
    content=adapt(name)
    path=DEST/digest(content)[:16]/("v06_"+name+".py")
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(content)
    need(path.read_bytes()==content,"Changed local runner")
    return path


def run(name,options):
    paths=[HERE,HERE.parent]
    if name in ("alignment","wire"):
        paths.insert(0,stage("clock").parent)
    if name in ("chord_motion","layers","handoff"):
        paths.insert(0,stage("texture").parent)
    file=stage(name)
    env=dict(os.environ,PYTHONPATH=os.pathsep.join(map(str,paths)),OMP_NUM_THREADS="1",
             OPENBLAS_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1")
    print("Using",file,options,flush=True)
    subprocess.run([sys.executable,"-B","-u",file,*options],env=env,check=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("suite",choices=(*NAMES,"verify"))
    ap.add_argument("options",nargs=argparse.REMAINDER)
    args=ap.parse_args()
    if args.suite=="verify":
        for name in NAMES:
            content=adapt(name)
            compile(content,name,"exec")
            print(name,digest(content)[:16])
    else:
        run(args.suite,args.options)
