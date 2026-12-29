"""Scope a Windows system activity request to paced captures on mains power."""
import contextlib
import ctypes
import os
from pathlib import Path
import time


def plugged_in():
    b=(ctypes.c_byte*12)()
    return os.name=="nt" and ctypes.windll.kernel32.GetSystemPowerStatus(b) and b[0]==1


@contextlib.contextmanager
def timed():
    if not plugged_in():
        yield
        return
    request=ctypes.windll.kernel32.SetThreadExecutionState
    request.argtypes=[ctypes.c_uint32]
    request.restype=ctypes.c_uint32
    if not request(0x80000001):
        raise OSError("Could not set temporary system activity")
    try:
        yield
    finally:
        request(0x80000000)


def current():
    # First comparison was already running at the time of the interruption.
    # Bound to its private manifests. Exit on completion, stalled job, timeout
    # or AC disconnect. No display request, no persistent power plan change.
    root=Path("bench-out/v06/comparison")
    expiry=time.monotonic()+65*60
    with timed():
        print("Activity request for timed comparison", plugged_in(),flush=True)
        while plugged_in() and time.monotonic()<expiry:
            logs=list(root.glob("*/run.json"))
            if (not logs or (root/"scores").exists() or
                    max(p.stat().st_mtime for p in logs)<time.time()-320):
                break
            time.sleep(8)


if __name__=="__main__":
    current()
