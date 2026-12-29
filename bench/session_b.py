"""Local Session B intake. Run at repo root. No detector or playback."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import wave
import numpy as np

EXPORT = Path("recordings/dev/SessionB")
RAW = Path.home() / "Music/UR22mkII Guitar Project/Recordings Project/Samples/Recorded"
ROOT = Path("bench-out/session-b")
SEALED = {"N03", "N04", "N05", "N07", "B01", "R01"}
TUNING = {"TuningCheck", "TuningCheckFinal"}
CARDS = TUNING | SEALED | {"N01", "N02", "N06", "Z01", "P01", "P02", "P03", "P04", "P05"}
RATE = 48000


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def wav(path, master=True):
    with wave.open(str(path), "rb") as f:
        expected = (1, 3, RATE) if master else (2, 2, 44100)
        if f.getparams()[:3] != expected:
            raise ValueError(f"Unexpected WAV layout: {path.name}")
        raw = f.readframes(f.getnframes())
        if len(raw) != f.getnframes() * f.getnchannels() * f.getsampwidth():
            raise ValueError("Truncated WAV")
    if not master:
        return np.frombuffer(raw, "<i2").reshape(-1, 2)
    a = np.frombuffer(raw, "u1").reshape(-1, 3)
    # Extend the sign bit of the high byte before shifting.
    return ((a[:, 2].view("i1").astype("i4") << 16) |
            (a[:, 1].astype("i4") << 8) | a[:, 0]).astype("f4") / np.float32(8388608)


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def load_card(card, root=ROOT):
    if card not in CARDS or card in SEALED | TUNING:
        raise ValueError("Reserved, tuning or unknown card excluded from detector replay")
    entry = next(v for v in json.loads((root/"audit.json").read_text())["files"] if v["card"] == card)
    if entry["role"] != "development":
        raise ValueError("Reserved or tuning card excluded from detector replay")
    source = root/"mono"/(card+".wav")
    if sha(source) != entry["sha256"]:
        raise ValueError("Source changed")
    return wav(source)


def audit(export, raw, root):
    masters = {}
    for p in raw.glob("*2026-12-24*.wav"):
        with wave.open(str(p), "rb") as f:
            masters[p] = f.getnframes()/f.getframerate()
    results = []
    for p in sorted(export.glob("*.wav")):
        card = p.stem.split(" - ")[0]
        if card not in CARDS:
            raise ValueError("Unexpected card "+card)
        y = wav(p, False)
        candidates = [m for m, s in masters.items() if abs(s-len(y)/44100) < .0001]
        if len(candidates) != 1:
            raise ValueError(f"Ambiguous original for {card}")
        m = candidates[0]
        x = wav(m)
        # Compare at shared time points throughout each recording, without
        # resampling either primary or creating a downmixed test signal.
        n = min(len(x[::160]), len(y[::147]))
        corr = float(np.corrcoef(x[::160][:n], y[::147, 0][:n])[0, 1])
        delta = int(np.abs(y[:, 0].astype("i4")-y[:, 1]).max())
        if not corr >= .99 or delta > 3:
            raise ValueError("Unverified counterpart for "+card)
        role = "reserve" if card in SEALED else "tuning" if card in TUNING else "development"
        windows = x[:len(x)//480*480].reshape(-1, 480)
        levels = db(np.sqrt((windows**2).mean(axis=1)))
        rails = np.flatnonzero((x <= -1) | (x >= 8388607/8388608))
        row = dict(card=card, role=role, original=m.name, export=p.name, exportHash=sha(p),
                   exportFrames=len(y), channelDelta=delta, correlation=corr, sha256=sha(m),
                   frames=len(x), rate=RATE, seconds=len(x)/RATE, peakDb=float(db(np.max(abs(x)))),
                   rmsDb=float(db(np.sqrt(np.mean(x*x)))), rails=int(rails.size),
                   railSamples=rails.tolist(), p05MedianP95Db=np.percentile(levels, [5, 50, 95]).tolist(),
                   silent10ms=int(np.sum(levels <= -179)))
        results.append(row)
        print(f"{card:17} {role:11} {len(x)/RATE:8.3f}s {row['peakDb']:6.2f} dBFS "
              f"rails {len(rails)}  10ms dB {np.round(row['p05MedianP95Db'],1)}")
    if len(results) != len(CARDS) or {r["card"] for r in results} != CARDS or \
            len({r["sha256"] for r in results}) != len(CARDS):
        raise ValueError("Missing or duplicated card")
    root.mkdir(parents=True, exist_ok=False)
    (root/"mono").mkdir()
    packet = []
    for i, row in enumerate(results, 1):
        card = row["card"]
        dst = root/"mono"/(card+".wav")
        shutil.copyfile(raw/row["original"], dst)
        if sha(dst) != row["sha256"]:
            raise ValueError("Copy integrity failure")
        row["id"] = f"b-{i:02d}"
        packet.append({k:row[k] for k in ("id","sha256","rate","frames")} | {"checked":False,"events":[]})
    (root/"audit.json").write_text(json.dumps(dict(session="date-B", date="2026-12-24",
        layout="mono 24-bit PCM", files=results), indent=2))
    (root/"blind.json").write_text(json.dumps(dict(reviewer="", clips=packet), indent=2))
    with (root/"inventory.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    print("Verified",len(results),"original files,",round(sum(r["seconds"] for r in results),3),"seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw",type=Path,default=RAW)
    parser.add_argument("--export",type=Path,default=EXPORT)
    parser.add_argument("--out",type=Path,default=ROOT)
    args=parser.parse_args()
    audit(args.export,args.raw,args.out)
