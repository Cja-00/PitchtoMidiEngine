"""Control cost comparison using the same isolated clock host as the real DI.

No recordings and no accuracy scoring here. Repeat the existing deterministic
30 s maintenance fixture. Use the identical capture path and saved MG3 state
for each arm. Observe only this child host. Its buffers are included in the
process footprint. The separate incremental plugin test is P6-only.
"""
import argparse
import csv
import ctypes
import gzip
import os
from pathlib import Path
import platform
import re
import subprocess
import threading
import time

import numpy as np

from phase6_capture import HOST, ENGINES, STATE, artifacts, clock, read, sha, stamp, write
from phase6_cost import dist
from phase6_score import decode, until

OUT = Path("bench-out")
LOADS = OUT/"p6-loads"
ARMS = ("v01", "mg3", "p6")


def child_time(child):
    """Lifetime of this child, including load, waits, GUI message pump and logging."""
    if os.name != "nt":
        return None
    from ctypes import wintypes as wt
    clock_fn = ctypes.WinDLL("kernel32", use_last_error=True).GetProcessTimes
    clock_fn.argtypes = (wt.HANDLE,) + (ctypes.POINTER(wt.FILETIME),)*4
    clock_fn.restype = wt.BOOL
    times = [wt.FILETIME() for _ in range(4)]
    if not clock_fn(int(child._handle), *[ctypes.byref(f) for f in times]):
        return None
    return sum((int(f.dwHighDateTime)<<32)+int(f.dwLowDateTime) for f in times[2:])*1.e-7


def memory_reader(child):
    """Return a reader for the controlled process, without opening other PIDs."""
    if os.name != "nt":
        return None
    from ctypes import wintypes as wt

    class Counters(ctypes.Structure):
        _fields_ = [("cb",wt.DWORD),("faults",wt.DWORD)] + [
            (name,ctypes.c_size_t) for name in
            ("peak","resident","peakPaged","paged","peakNonPaged","nonPaged",
             "committed","peakCommitted","private")]

    info = ctypes.WinDLL("kernel32",use_last_error=True).K32GetProcessMemoryInfo
    info.argtypes = (wt.HANDLE,ctypes.POINTER(Counters),wt.DWORD)
    info.restype = wt.BOOL
    handle = int(child._handle)

    def sample():
        result = Counters(cb=ctypes.sizeof(Counters))
        if info(handle,ctypes.byref(result),result.cb):
            return dict(resident=result.resident, peak=result.peak, private=result.private,
                        peakCommit=result.peakCommitted, faults=result.faults)
        return None
    return sample


def watch_memory(stop,reader,observations,origin):
    # Independent client thread at low cadence, never on the process() thread.
    # Time is from host launch, independent of the input and callback clocks.
    if reader is None:
        return
    while not stop.wait(15):
        row=reader()
        if row is None:
            break
        observations.append(dict(seconds=time.perf_counter()-origin,**row))


def stats(timing, rate, span):
    """Charge a block to the period containing its final input sample."""
    frames = rate*(30+3*span)
    if not len(timing) or timing[-1,0] != frames or (timing < 0).any():
        raise ValueError("Incomplete common clock")
    width = np.diff(np.r_[0,timing[:,0]])
    if min(width) < 1 or max(width)>256:
        raise ValueError("Bad widths")
    budget = width * (1.e9/rate)
    period = np.maximum(0, 1+(timing[:,0]-1-30*rate)//(rate*span))
    result = {}
    for j, stage in enumerate(("warm","1","2","3","steady")):
        i = period == j if j<4 else period > 0
        work, wait, dt = timing[i,2], timing[i,1], budget[i]
        if not len(dt):
            raise ValueError("Missing period")
        k = int(np.argmax(work/dt))
        result[stage] = dict(blocks=len(work), wallUs=dist(work*.001), waitUs=dist(wait*.001),
            ratio=dist(work/dt), load=float(work.sum()/dt.sum()), over=int((work > dt).sum()),
            slips=int((work+wait > dt).sum()), worstEnd=int(timing[i,0][k]),
            worstWidth=int(width[i][k]), maxSlipUs=float((work+wait-dt).max()*.001))
    return result


def observe(events, width, rate, span):
    """Count starts on each copy, RPN setup, opens and controller resets."""
    frames = (30+3*span)*rate
    copies = [0]*(1+3*span//30)
    resets = []
    recorded = 0

    def stream():
        nonlocal recorded
        for row in csv.reader(events.decode("ascii").splitlines()):
            if len(row) != 9:
                raise ValueError("Wrong event column count")
            sample, block, bus, kind, ch, value, arg, ident = map(int, row[:8])
            extra = float(row[8])
            if (bus or not 0<=sample<frames or block != min(frames, width*(1+sample//width))):
                raise ValueError("Wrong offset or bus")
            if kind == 0:
                copies[sample//(30*rate)] += 1
            elif kind == 65535 and value == 129:
                if not extra.is_integer() or not (0<=arg<=127 and 0<=extra<=127):
                    raise ValueError("Invalid bend")
                kind, value, arg = 2, arg+128*int(extra), 0
            elif kind == 65535:
                if value in (120,121,123) and sample>256:
                    resets.append((sample, ch, value))
                kind = 3
            recorded += 1
            yield sample, block, kind, ch, value, arg, ident, extra if kind==0 else 0.

    voices, issues, rpn = decode(stream())
    return dict(copies=copies, starts=len(voices), open=sum(until(v)>=1<<60 for v in voices),
                issues=issues, setup=rpn, resets=resets, rows=recorded)


def trial(dest, rate, width, span, arm, fixture, frozen):
    key = f"{rate}-{width}-{arm}"
    cmd = [str(HOST), str(ENGINES[arm].resolve()), str(rate), str(width)]
    if arm=="mg3":
        cmd.extend(["--load",str(STATE)])
    if artifacts(arm) != frozen or sha(LOADS/f"{rate}.f32") != fixture:
        raise ValueError("Changed fixture or plugin")
    log = dest/(key+".txt")
    timing = dest/(key+".clock")
    output = dest/(key+".csv.gz")
    data = (LOADS/f"{rate}.f32").read_bytes()
    if len(data)!=rate*30*4:
        raise ValueError("Expected 30 s mono maintenance load")
    cycles = 1+3*span//30
    frames = rate*30*cycles
    audio = data*cycles
    start = stamp()
    print(start, key, "begin", flush=True)
    t0 = time.perf_counter()
    memory = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=dict(os.environ,PME_PACED="1",PME_TIMING=str(timing))) as child:
        stop=threading.Event()
        observer=threading.Thread(target=watch_memory,args=(stop,memory_reader(child),memory,t0))
        observer.start()
        try:
            events, err = child.communicate(input=audio,timeout=45*cycles+60)
        except subprocess.TimeoutExpired:
            child.kill()
            _, err = child.communicate()
            log.write_bytes(err)
            raise
        finally:
            stop.set()
            observer.join()
        cpu = child_time(child)
    elapsed = time.perf_counter()-t0
    del audio
    log.write_bytes(err)
    with output.open("xb") as f:
        f.write(gzip.compress(events, compresslevel=3, mtime=0))
    fields = dict(line.split("=",1) for line in err.decode(errors="replace").splitlines() if "=" in line)
    if child.returncode or int(fields["processed"])!=frames or not fields["paced"].startswith("1 "):
        raise ValueError(f"Incomplete {key}, see its error log")
    timing_stats = stats(clock(timing,frames,width),rate,span)
    wire = observe(events,width,rate,span)
    rpn = wire["setup"]
    setup = (rpn.get("(1, 0, 6)")==8 and rpn.get("(2, 0, 0)")==48 and
             rpn.get("(1, 0, 0)")==2 and float(fields["power"])==0) if arm=="mg3" else not rpn
    if artifacts(arm) != frozen:
        raise ValueError("Capture version changed")
    result = dict(key=key,start=start,end=stamp(),arm=arm,fixture=fixture,width=width,span=span,rate=rate,
                  files={p.name:sha(p) for p in (log,timing,output)},seconds=elapsed,processSeconds=cpu,
                  declaredLatency=int(fields["declaredLatency"]),setupChecked=setup,wire=wire,summary=timing_stats,
                  processMemory=memory)
    write(dest/(key+".json"),result)
    s = timing_stats["steady"]
    print(stamp(),key,"p99, peak",s["wallUs"][-2:],"over",s["over"],"slips",s["slips"],
          "setup", setup, "On range", min(wire["copies"]),max(wire["copies"]), flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--seconds", type=int, choices=range(30,301,30), default=300)
    ap.add_argument("--rates",type=int,choices=(48000,44100),nargs="+",default=[48000,44100])
    ap.add_argument("--widths",type=int,choices=(32,64,128,256),nargs="+",default=[64])
    args=ap.parse_args()
    if (not re.fullmatch(r"p6-[a-zA-Z0-9-]+",args.name) or len(set(args.rates))!=len(args.rates)
            or len(set(args.widths))!=len(args.widths)):
        ap.error("Expected a fresh p6- folder and distinct rates and widths")
    dest=OUT/args.name
    limits={r:read(LOADS/f"{r}.json")["sha"] for r in args.rates}
    plugins={a:artifacts(a) for a in ARMS}
    validated=(OUT/"p6-package"/"validated-module.sha256").read_text().strip().lower()
    if plugins["p6"]["binary"] != validated:
        raise ValueError("Expected validated P6")
    schedule=[]
    for j,width in enumerate(args.widths):
        order=ARMS[j%3:]+ARMS[:j%3]
        for k,rate in enumerate(args.rates):
            schedule.extend((rate,width,arm) for arm in (order if not k else order[::-1]))
    info=dict(begin=stamp(),settings=vars(args),schedule=schedule,fixtures=limits,versions=plugins,
              source=sha(Path(__file__)),python=platform.python_version(),numpy=np.__version__,
              platform=platform.platform(),processor=platform.processor(),records={})
    dest.mkdir()
    write(dest/"run.json",info)
    for rate,width,arm in schedule:
        row=trial(dest,rate,width,args.seconds,arm,limits[rate],plugins[arm])
        info["records"][row["key"]]=sha(dest/(row["key"]+".json"))
        write(dest/"run.json",info)
    info["end"]=stamp()
    write(dest/"run.json",info)


if __name__=="__main__":
    main()
