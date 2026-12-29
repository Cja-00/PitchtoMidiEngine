"""Pinned large-buffer parity and 480-frame clocks, using the two private packages."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from v06_awake import timed
from v06_compare import BINARY, PIN, need
from v06_eval import digest, OUT, PREVIOUS, read, sha

HERE=Path(__file__).resolve().parent


def adapt(name):
    receipt=PREVIOUS/"candidate.json"
    need(sha(receipt)==PIN and name in ("buffers","paced","last"),"Earlier receipt")
    source=HERE/("v05_"+name+".py")
    need(read(receipt)["bench/"+source.name]==sha(source),"Different protocol")
    s=source.read_text(encoding="utf8")
    for part,replacement in (
        ("from v05_eval import","from v06_eval import"),
        ("from native.v05.stage import","from native.v06.stage import"),
        ("from v05_buffers import","from v06_buffers import"),
        ("v05-candidate-package","v06-focus-package"),
        ("v04-package","v05-candidate-package"),
        ("v04-articulate","v05-candidate"),
        ("v04-evidence/ShippingWire/run.json","bench-out/v05-candidate-evidence/ShippingWire/run.json"),
        ("Clarity","Focus"),("Articulate","Clarity"),("release.json","candidate.json"),
        ("from v05_freeze import MODULE_HASH, PRIOR, require",
         "from v06_freeze import MODULE_HASH\nfrom v06_compare import PIN as PRIOR, need as require"),
        ("previous['installed']",repr(BINARY)),
    ):
        s=s.replace(part,replacement)
    return s.encode("utf8")


def stage():
    sources={key:adapt(key) for key in ("buffers","paced","last")}
    path=OUT/"runners"/digest(b"".join(sources.values()))[:16]
    path.mkdir(parents=True,exist_ok=True)
    for k,data in sources.items():
        compile(data,k,"exec")
        dest=path/("v06_"+k+".py")
        if not dest.exists():
            with dest.open("xb") as f:
                f.write(data)
        need(dest.read_bytes()==data,"Host changed")
    return path


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("action",choices=("stage","buffers","paced","last"))
    ap.add_argument("options",nargs=argparse.REMAINDER)
    args=ap.parse_args()
    location=stage()
    print(location,flush=True)
    if args.action!="stage":
        paths=[HERE,HERE.parent]
        env=dict(os.environ,PYTHONPATH=os.pathsep.join(map(str,paths)),OMP_NUM_THREADS="1",
                 OPENBLAS_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1")
        with timed():
            subprocess.run([sys.executable,"-B","-u",location/("v06_"+args.action+".py"),
                            *args.options],env=env,check=True)
