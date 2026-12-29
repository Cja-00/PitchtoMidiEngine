"""Run the existing synthetic hold test. Its process exit code alone omits musical failures."""
import argparse
import csv
import itertools
import json
from pathlib import Path
import subprocess


def check(exe, seconds, version):
    baseline = json.loads(Path(__file__).with_name("pairs.json").read_bytes()) if version else None
    expected = set(itertools.product(("constant", "drift", "colour", "dispersive"),
                                     ("48", "55"), ("upper", "bass")))
    failed = []
    for rate in (44100, 48000):
        result = subprocess.run([str(exe.resolve()), "13", str(seconds), str(rate), "--pairs"],
                                check=True, capture_output=True, text=True)
        rows = list(csv.DictReader(result.stdout.splitlines()))
        if len(rows) != len(expected) or {(r["case"], r["upper"], r["firstOff"]) for r in rows} != expected:
            raise RuntimeError(f"{rate}: invalid or incomplete pair test output")
        failures = [r for r in rows if r["failed"] != "0" or r["open"] != "0"
                    or r["starts"] != "2" or r["rate"] != str(rate)
                    or r["seconds"] != str(seconds) or r["mode"] != "13"]
        print(f"{rate} Hz, {seconds} s: {len(rows) - len(failures)}/{len(rows)} musical checks passed")
        for row in failures:
            print("Musical failure:", row)
        if baseline:
            # Compare all outputs including the recorded late release. An improvement
            # should trigger review just as a regression would.
            recorded = [r for r in baseline[version] if r[0] == rate]
            observed = [[v if k in ("case", "firstOff") else float(v)
                         for k, v in row.items()] for row in rows]
            if list(rows[0]) != baseline["columns"] or observed != recorded:
                raise RuntimeError(f"{version} at {rate} Hz differs from the Windows test record")
            print(f"Matched the {version} Windows record including {len(failures)} known failure(s)")
        failed.extend(failures)
    if failed and not baseline:
        raise SystemExit(f"{len(failed)} musical failures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--seconds", type=int, default=8)
    parser.add_argument("--reference", choices=("0.5.0", "0.6.0"),
                        help="test reproduction of the recorded eight-second cases")
    args = parser.parse_args()
    if args.reference and args.seconds != 8:
        parser.error("The reference covers only --seconds 8")
    check(args.executable, args.seconds, args.reference)
