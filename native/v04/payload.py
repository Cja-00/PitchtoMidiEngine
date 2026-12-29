"""Private Windows payload. Fixed order and DOS times, independent of zip compression versions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

from stage import OUT, BUNDLE, VERSION, PRODUCT
NAME = f"PitchtoMidiEngine-{VERSION}-Windows-x64"
FILES = [f"Contents/Resources/{name}" for name in (
    "Steinberg-LICENSE.txt", "LLVM-LICENSE.txt", "COPYING.MinGW-w64-runtime.txt",
    "COPYING.winpthreads.txt")] + [f"Contents/x86_64-win/{BUNDLE}"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def payload(bundle):
    files = {p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}
    if files != set(FILES) or any((bundle/p).is_symlink() for p in FILES):
        raise ValueError(f"Unexpected bundle layout {files.symmetric_difference(FILES)}")
    content = {BUNDLE+"/"+p:(bundle/p).read_bytes() for p in FILES}
    data = content[BUNDLE+"/"+FILES[-1]]
    offset = int.from_bytes(data[60:64], "little")
    if (data[:2] != b"MZ" or data[offset:offset+6] != b"PE\0\0\x64\x86"
            or data[offset+8:offset+12] != b"\0"*4):
        raise ValueError("Expected reproducible x64 module")
    if not all(content.values()):
        raise ValueError("Empty bundle resource")
    return content


def pack(src, dest):
    if (f'Product[]="{PRODUCT}",Version[]="{VERSION}"' not in (src.parent/"src/api.hpp").read_text()
            or f"project(PitchtoMidiEngine04 VERSION {VERSION} " not in (src.parent/"src/CMakeLists.txt").read_text()):
        raise ValueError("Version mismatch")
    report = json.loads((src.parent/"sources.json").read_bytes())
    for name, digest in report["generated"].items():
        if sha((src.parent/"src"/name).read_bytes()) != digest:
            raise ValueError(f"Staged file changed: {name}")
    items = payload(src)
    dest.mkdir()
    archive = dest/(NAME+".zip")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        for key, data in items.items():
            info = zipfile.ZipInfo(key, (2026,12,24,0,0,0))
            info.create_system = 0
            info.external_attr = 0x20
            z.writestr(info,data)
    with zipfile.ZipFile(archive) as z:
        if z.namelist() != list(items) or z.testzip() is not None:
            raise ValueError("Incorrect archive")
        z.extractall(dest/"unpacked")
    if payload(dest/"unpacked"/BUNDLE) != items:
        raise ValueError("Unpacked files differ")
    digest = sha(archive.read_bytes())
    (dest/(archive.name+".sha256")).write_bytes(f"{digest}  {archive.name}\n".encode("ascii"))
    manifest = dict(product=PRODUCT, version=VERSION, build="Windows x64", archive=digest,
                    files={k:sha(v) for k,v in items.items()})
    (dest/"payload.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8")
    print(archive)
    print(digest)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("build")
    ap.add_argument("tag")
    args = ap.parse_args()
    if not all(re.fullmatch(r"v04-[A-Za-z0-9-]+",v) for v in (args.build,args.tag)):
        ap.error("Expected v04- prefixed local directory names")
    if not all((OUT/p).resolve().is_relative_to(OUT.resolve()) for p in (args.build,args.tag)):
        ap.error("Directory outside bench-out")
    pack(OUT/args.build/BUNDLE,OUT/args.tag)
