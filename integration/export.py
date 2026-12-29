"""Rebuild the two player source trees without private recordings or lab receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from native.v06c import stage as fix

focus = fix.experiment
clarity = focus.prior


def materialize(version, manifest):
    native = ROOT / "native"
    layers = [native, native / "v03", native / "v04", native / "v05"]
    if version == focus.VERSION:
        layers.append(native / "v06")
    result = {}
    for name, expected in manifest["generated"].items():
        if Path(name).name != name or not (name.endswith((".cpp", ".hpp")) or name == "CMakeLists.txt"):
            raise ValueError(f"Invalid source name: {name}")
        sources = [folder / name for folder in layers if (folder / name).is_file()]
        if len(sources) != 1:
            raise ValueError(f"Missing or ambiguous source: {name}")
        path = sources[0]
        text = path.read_text(encoding="utf8")
        if path.parent != focus.HERE:
            text = clarity.prepare(name, text)
            if version == focus.VERSION:
                text = focus.prepare(name, text)
        elif name == fix.NAME:
            text = fix.replace(text, fix.OLD, fix.NEW)

        # v03 emits absolute paths for the probe and fixture generators. Only
        # the checkout prefix varies. Keep all other build inputs pinned.
        normalized = text
        if name == "CMakeLists.txt":
            normalized = text.replace(ROOT.as_posix() + "/", "@REPO@/")
        if hashlib.sha256(normalized.encode()).hexdigest() != expected:
            raise ValueError(f"{version}: source differs from the player build: {name}")
        result[name] = text.encode()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=(clarity.VERSION, focus.VERSION))
    parser.add_argument("--out", type=Path, help="empty or identical source directory")
    parser.add_argument("--check", action="store_true", help="verify generation in memory only")
    args = parser.parse_args()
    version = args.version
    manifest = json.loads((HERE / f"{version}.json").read_bytes())
    if manifest["version"] != version:
        raise ValueError("Version mismatch")
    files = materialize(version, manifest)
    if args.check:
        print(f"{version}: verified {len(files)} generated files")
        return
    dest = args.out or ROOT / "bench-out" / "integration" / version / "src"
    dest.mkdir(parents=True, exist_ok=True)
    for path in dest.iterdir():
        if (path.is_symlink() or path.name not in files or not path.is_file()
                or path.read_bytes() != files[path.name]):
            raise ValueError(f"Use a fresh destination. Refusing to replace {path}")
    for name, data in files.items():
        path = dest / name
        if not path.exists():
            with path.open("xb") as output:
                output.write(data)
    print(f"{version}: verified {len(files)} files in {dest}")


if __name__ == "__main__":
    main()
