"""Isolated Windows VST3 capture. Unmodified native-rate whole takes only."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import numpy as np

from session_b import RATE, ROOT, load_card, sha
from session_b_run import PLUGINS

WORK = Path("bench-out/p6")
DEV = ("P05", "P02", "P01", "P03", "P04", "N01", "N02", "N06", "Z01")
HOST = WORK / "clock-host.exe"
MODULE = Path("bench-out/p6-native/PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3")
ENGINES = {"v01": PLUGINS["installed"], "mg3": PLUGINS["mg3"], "p6": MODULE}
STATE = ROOT/"mg3.bin"
PINNED = {"v01": "088934658475dc3d71db580f6d269e1d64a53933f90f615de1b7379b18caff5d",
          "mg3": "678425f268d0ccbd56e373aca78fc8d02e4e1e336cc6d4fb3ba4d6693e1fa2d5",
          "state": "b5039b5f5e907c154afd47dd92f4852b0e870474d00f6b257d42334595e65768"}


def stamp():
    return datetime.datetime.now(datetime.UTC).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, item):
    path.write_text(json.dumps(item, indent=2, allow_nan=False)+"\n", encoding="utf8")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def artifacts(name, host=HOST):
    d = dict(plugin=name, binary=sha(ENGINES[name]), host=sha(host),
             preset=sha(STATE) if name == "mg3" else None)
    if name in PINNED and d["binary"] != PINNED[name]:
        raise ValueError("Changed comparison binary")
    if name == "mg3" and d["preset"] != PINNED["state"]:
        raise ValueError("Changed MIDI Guitar state")
    return d


def clock(path, frames, width=64):
    t = np.fromfile(path, "<i8").reshape(-1, 3)
    expected = np.minimum(np.arange(1, (frames+width-1)//width+1)*width, frames)
    if not np.array_equal(t[:, 0], expected) or np.any(t[:, 1:] < 0):
        raise ValueError("Invalid clock stream")
    return t


def measure(t):
    dur = np.diff(np.r_[0, t[:, 0]]) * (1e9/RATE)
    work, late = t[:, 2], t[:, 1]
    def stats(x):
        return [round(float(v)*.001, 3) for v in np.percentile(x, [50, 95, 99, 100], method="higher")]
    return dict(blocks=len(t), processUs=stats(work), lateUs=stats(late),
                load=float(work.sum()/dur.sum()), over=int((work > dur).sum()),
                slip=int((work+late > dur).sum()))


def capture(folder, name, cards, source, frozen, host=HOST):
    folder.mkdir()
    manifest = dict(**frozen, rate=RATE, width=64, pace=True, start=stamp(), cards={})
    write(folder/"run.json", manifest)
    for card in cards:
        audio = source(card)
        buf = audio.astype("<f4", copy=False).tobytes()
        if artifacts(name, host) != frozen:
            raise RuntimeError("Changed host, plugin or settings")
        timer = folder/(card+".clock")
        cmd = [str(host), str(ENGINES[name].resolve()), str(RATE), "64"]
        if name == "mg3":
            cmd += ["--load", str(STATE)]
        print(stamp(), folder.name, name, card, len(audio), flush=True)
        result = subprocess.run(cmd, input=buf, capture_output=True,
            env=dict(os.environ, PME_PACED="1", PME_TIMING=str(timer)),
            timeout=len(audio)/RATE*2+40)
        log = result.stderr.decode(errors="replace")
        (folder/(card+".txt")).write_bytes(result.stderr)
        if result.returncode or f"processed={len(audio)}" not in log.splitlines() or "paced=1" not in log:
            raise RuntimeError(log[-500:])
        events = result.stdout
        (folder/(card+".csv")).write_bytes(events)
        starts = sum(e.split(b",")[3] == b"0" for e in events.splitlines())
        times = measure(clock(timer, len(audio)))
        manifest["cards"][card] = dict(frames=len(audio), input=digest(buf), events=digest(events),
            timing=sha(timer), log=digest(result.stderr), starts=starts, costs=times, end=stamp())
        write(folder/"run.json", manifest)
        print(stamp(), card, starts, "starts", times, flush=True)
        if name == "mg3" and not starts:
            # A completed but empty event stream is evidence. Keep the
            # misses in the denominator and audit its routing separately.
            print(stamp(),card,"no MIDI Guitar starts, check setup and trial status",flush=True)
    manifest["end"] = stamp()
    write(folder/"run.json", manifest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("engines", nargs="+", choices=ENGINES)
    parser.add_argument("--cards", nargs="+", choices=DEV, default=DEV)
    args = parser.parse_args()
    if not args.run.isalnum() or len(set(args.cards)) != len(args.cards):
        parser.error("Use fresh alphanumeric run names and distinct development cards")
    root = WORK/args.run
    root.mkdir()
    versions = {k: artifacts(k) for k in args.engines}
    write(root/"schedule.json", dict(engines=args.engines, versions=versions, cards=args.cards))
    for ix, engine in enumerate(args.engines):
        capture(root/(str(ix+1)+engine), engine, args.cards, load_card, versions[engine])


if __name__ == "__main__":
    main()
