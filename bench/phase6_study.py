"""Private unpaced development pass. No reserve route. Preserve the complete source trace."""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess
import time
from phase6_capture import WORK, DEV, read, sha, write, digest
from phase6_score import decode, replayed, score, show
from session_b import ROOT, RATE, load_card

EXE = WORK/"study.exe"


def run(exe, audio, mode, sensitivity=0, width=64, rate=RATE):
    header = struct.pack("<4i", rate, len(audio), mode, width)
    result = subprocess.run([str(exe), "--sensitivity", str(sensitivity)],
                            input=header+audio.astype("<f8").tobytes(),
                            capture_output=True, check=True)
    return json.loads(result.stdout)


def evaluate(folder, exe, checksum, card, mode, sensitivity, audio):
    if sha(exe) != checksum:
        raise ValueError("Changed executable")
    labels = WORK/"ref/development"/(card+".json")
    ref = read(labels)
    if ref["source"] != sha(ROOT/"mono"/(card+".wav")) or len(audio) != ref["frames"]:
        raise ValueError("Wrong input")
    data = run(exe, audio, mode, sensitivity)
    events = data.pop("events")
    trace = json.dumps(events, separators=(",", ":")).encode()
    report = score(ref, decode(replayed(events, len(audio))))
    report.update(binary=checksum, source=ref["source"], reference=sha(labels),
                  sensitivity=sensitivity, mode=mode, eventHash=digest(trace), cost=data)
    with gzip.open(folder/(card+".json.gz"), "xb", compresslevel=2) as f:
        f.write(trace)
    write(folder/(card+".json"), report)
    show(str(mode)+"/"+str(sensitivity), report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("modes", nargs="+", type=int)
    parser.add_argument("--cards", nargs="+", choices=DEV, default=DEV)
    parser.add_argument("--sensitivity", nargs="+", type=int, default=[0])
    parser.add_argument("--exe", type=Path, default=EXE)
    args = parser.parse_args()
    if not args.name.isalnum():
        parser.error("Use fresh alphanumeric run names")
    dest = WORK/args.name
    dest.mkdir()
    checksum = sha(args.exe)
    start = time.monotonic()
    write(dest/"config.json", dict(binary=checksum, cards=args.cards, modes=args.modes, offsets=args.sensitivity,
                                   width=64, rate=RATE, boundary="wrapper block end, no work charge"))
    for mode in args.modes:
        for s in args.sensitivity:
            (dest/f"{mode}_{s}").mkdir()
    for card in args.cards:
        audio = load_card(card)
        for mode in args.modes:
            for s in args.sensitivity:
                evaluate(dest/f"{mode}_{s}", args.exe, checksum, card, mode, s, audio)
    print("Wall seconds", round(time.monotonic()-start, 2))


if __name__ == "__main__":
    main()
