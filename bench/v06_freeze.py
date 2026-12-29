"""Seal both identical Focus builds before exposing the separate challenge.

Run from the checkout. Create once, then verify without staging or writing.
The comparison and the challenge do not read the reserved performances.
"""
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from v06_compare import BINARY, PAIR, PIN, REF, c, need
from v06_eval import BUILD, PREVIOUS, OUT, read, sha, stamp, digest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native.v06 import stage

BASE=OUT.parent
RECEIPT=OUT/"selection.json"
MODULE_HASH=read(RECEIPT)["module"] if RECEIPT.exists() else None
LOCKED={
    "bench/v06_challenge.py":"f8c38ee9232f8f6eaa41dc264eff3fef50849d0f42a5b7f4c44c7672fb2d1b39",
    "bench/v06_entries.py":"0c3871e12ab149a22b30e394480eec599f6ec61b1d1e4cf7d25e413e4b972b0d",
    "bench/v06_strings.py":"1049125e0be36c177523199a4687ce9fec79066ef76f461a6ab027895ae25380",
    "bench/v06_sustain.py":"c813d98f1169eef406ab37f85848b919217c54486c34d339b3128ab363752e9f",
    "bench-out/v06/comparison/plan.json":"5c05615a15cdfa23d01555c4128827275c7fe9ec460547f9a6fa2e0703fca9aa"
}


def controls():
    files={}
    def check(path,expected=None):
        path=Path(path)
        actual=sha(path)
        need(expected is None or actual==expected,"Pinned artifact differs "+str(path))
        need(files.setdefault(path.as_posix(),actual)==actual,"Unstable file "+str(path))
        return actual
    for k,p in LOCKED.items():
        check(k,p)
    check(PREVIOUS/"candidate.json",PIN)
    prior=read(PREVIOUS/"candidate.json")
    old=BASE/"v05-candidate"
    control=check(old/"replay-native.exe",prior[(old/"replay-native.exe").as_posix()])
    check(old/stage.prior.MODULE,BINARY)
    plan=read(PAIR/"plan.json")
    need(tuple(plan["references"])==c.DEV,"Development references")
    for card,digest0 in plan["references"].items():
        check(REF/(card+".json"),digest0)
    for name,value in plan["scripts"].items():
        check(Path("bench")/(name+".py"),value)
    for key in ("v04_initial","v05_held","v05_handoff","v05_intervals","v05_eval",
                "v05_texture","v05_suite","phase6_surge","v06_eval","v06_suite",
                "v06_freeze","v06_touch","v06_repick","v06_overtones"):
        path=Path("bench")/(key+".py")
        check(path,prior.get(path.as_posix()))
    for p in sorted(Path("native/v06").glob("*")):
        if p.is_file() and p.suffix in (".py",".ps1",".hpp"):
            check(p)
    for k in ("v03","v04","v05"):
        check(Path("native")/k/"stage.py")
    for k in ("payload","check","cost","storage"):
        check(Path("native/v04")/(k+".py"))
    for k in ("pluginval.exe",):
        check(BASE/"toolchain"/k,"f1ce09d84523ce72c20b03ac28f7f7ea5c316dc3209e501756ba39067fbf6ed6")
    return files,control


def validated():
    files,control=controls()
    def fixed(p):
        value=sha(p)
        files[p.as_posix()]=value
        return value
    repeated={}
    def equal(key,p):
        val=fixed(p)
        need(repeated.setdefault(str(key),val)==val,"Builds differ "+str(p))
        return val
    for build in (BUILD,BASE/"v06-repeat"):
        package=BASE/(build.name+"-package")
        staged=stage.stage(build.name,check=True)
        equal("source",build/"sources.json")
        for k,value in staged["generated"].items():
            need(fixed(build/"src"/k)==value,"Source mismatch "+k)
        for name in ("replay-native","phase6-test","hold-test","receiver-test","host-test"):
            equal(name,build/(name+".exe"))
        module=equal("module",build/stage.MODULE)
        equal("manifest",package/"payload.json")
        manifest=read(package/"payload.json")
        need(manifest["version"]==stage.VERSION and manifest["product"]==stage.PRODUCT,
             "Incorrect product")
        archive=package/f"PitchtoMidiEngine-{stage.VERSION}-Windows-x64.zip"
        need(equal("archive",archive)==manifest["archive"],"Unexpected archive")
        checksum=archive.with_name(archive.name+".sha256")
        fixed(checksum)
        need(checksum.read_text().strip()==manifest["archive"]+"  "+archive.name,"Archive checksum")
        with ZipFile(archive) as z:
            names=manifest["files"]
            need(z.testzip() is None and set(names)==set(z.namelist()) and
                 len(z.namelist())==len(names)==5,"Incomplete package")
            for name,expected in names.items():
                unpacked=package/"unpacked"/name
                need(unpacked.resolve().is_relative_to((package/"unpacked").resolve()) and
                     fixed(unpacked)==digest(z.read(name))==expected,"Invalid unpacking "+name)
        need(fixed(package/"unpacked"/stage.MODULE)==module,"Validation target changed")
        marker=package/"validated-module.sha256"
        result=package/"validation.log"
        tests=build/"Testing/Temporary/LastTest.log"
        for p in (marker,result,tests):
            fixed(p)
        t=result.read_text(encoding="utf8")
        need(marker.read_text().strip().lower()==module and "Strictness level: 10" in t
             and "\nSUCCESS" in t and tests.read_text().count("Test Passed.")==2,"Incomplete validation")
    need(control!=repeated["replay-native"] and BINARY!=module,"Identical to previous control")
    return dict(files=files,module=module,archive=repeated["archive"],control=control,
                replay=repeated["replay-native"],name=stage.PRODUCT,version=stage.VERSION)


def verify():
    need(RECEIPT.is_file(),"Selection has not been sealed")
    rec=read(RECEIPT)
    need(rec.get("time") and rec["artifacts"]==validated() and
         rec["module"]==rec["artifacts"]["module"],"Selection changed")
    return rec["artifacts"]


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("action",choices=("controls","create","verify"))
    action=ap.parse_args().action
    if action=="controls":
        print("Checked controls",len(controls()[0]))
    else:
        if action=="create":
            need(not RECEIPT.exists() and not (OUT/"Challenge").exists(),"Already selected")
            d=validated()
            with RECEIPT.open("x",encoding="utf8") as f:
                json.dump(dict(time=stamp(),module=d["module"],artifacts=d),f,indent=2)
        data=verify()
        print(data["name"],data["module"],data["archive"],len(data["files"]))
