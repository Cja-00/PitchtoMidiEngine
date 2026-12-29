"""Paced x64 VST3 test with one instance. No audio device or other VST3 required."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
import numpy as np
from phase6_capture import read, write, sha, stamp

OUT = Path("bench-out")
COLUMNS = np.dtype([("end","<i8"),("late","<i8"),("wall","<i8"),("cycles","<u8"),
                    ("events","<i4"),("stage","<i4")])


def dist(x):
    """Median, nearest-rank p95/p99, maximum."""
    a = np.sort(x)
    return [float(np.median(a)),float(a[(len(a)*95-1)//100]),float(a[(len(a)*99-1)//100]),float(a[-1])]


def analyze(path, meta):
    rate = meta["rate"]
    t = np.fromfile(path,dtype=COLUMNS)
    if (len(t) != meta["blocks"] or len(t)==0 or t["end"][-1] != rate*(30+3*meta["seconds"])
            or np.any(np.diff(t["end"])<=0) or np.any(t["late"]<0) or np.any(t["wall"]<0)
            or sum(meta["events"])!=t["events"].sum()):
        raise ValueError("Invalid timing or event count")
    width = np.diff(np.r_[0,t["end"]])
    if width.max()>256 or width.min()<1:
        raise ValueError("Unsupported block size")
    dt = width*(1e9/rate)
    wall,lag = t["wall"],t["late"]
    result = {}
    for i,key in enumerate(["warm","1","2","3","steady"]):
        ix = t["stage"]==i if key!="steady" else t["stage"]>0
        if i<4 and (meta["stages"][i]!=[int(ix.sum()),int(wall[ix].sum()),int(t["cycles"][ix].sum())]
                    or width[ix].sum()!=rate*(30 if i==0 else meta["seconds"])):
            raise ValueError("Incomplete stage")
        need = wall[ix]+lag[ix]
        critical = int(np.argmax(need/dt[ix]))
        sample = int(t["end"][ix][critical])
        data = dict(blocks=int(ix.sum()), wallUs=dist(.001*wall[ix]), lateUs=dist(.001*lag[ix]),
                    cycles=dist(t["cycles"][ix]), ratio=dist(wall[ix]/dt[ix]),
                    over=int((wall[ix]>dt[ix]).sum()),slip=int((need>dt[ix]).sum()),
                    nextSlip=int((need>np.roll(dt,-1)[ix]).sum()),events=int(t["events"][ix].sum()),
                    walls=float(wall[ix].sum()/1e9),duty=float(wall[ix].sum()/dt[ix].sum()),
                    peakEvents=int(t["events"][ix].max()),worstSample=sample,
                    nearEnd=sample%(30*rate), worstWidth=int(width[ix][critical]),
                    lateByMs=float((need-dt[ix]).max()/1.e6))
        data["sizes"] = {}
        for w in sorted(set(width[ix].tolist())):
            where = ix & (width==w)
            data["sizes"][str(w)] = dict(blocks=int(where.sum()),us=dist(wall[where]*.001),
                ratio=dist(wall[where]/dt[where]),over=int((wall[where]>dt[where]).sum()),
                slip=int(((wall[where]+lag[where])>dt[where]).sum()))
        result[key]=data
    return result


def run_one(dest, folder, inputs, rate, width, seconds, paced, trace, capture, versions):
    exe, module = folder/"callback-test.exe", folder/"PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3"
    data = inputs/f"{rate}.f32"
    if (sha(data)!=versions[str(rate)] or versions[str(rate)] != read(inputs/f"{rate}.json")["sha"]
            or sha(exe)!=versions["host"] or sha(module)!=versions["plugin"]):
        raise ValueError("Changed build or PCM")
    key = f"{rate}_{width}_{seconds}_{int(paced)}{int(trace)}{int(capture)}"
    path = dest/(key+".bin")
    if path.exists() or (dest/(key+".json")).exists():
        raise ValueError("Use a fresh run directory")
    cmd = [exe,module,data,rate,width,seconds,int(paced),int(trace),int(capture),path]
    print(stamp(),key,"begin",flush=True)
    start = stamp()
    origin = time.perf_counter()
    result = subprocess.run([str(x) for x in cmd],capture_output=True,timeout=(30+3*seconds)*1.5+75)
    host_duration = time.perf_counter()-origin
    (dest/(key+".stderr")).write_bytes(result.stderr)
    if result.returncode:
        raise RuntimeError(str(result.returncode)+" "+result.stderr.decode(errors="replace")[-1000:])
    raw = json.loads(result.stdout)
    snap = np.asarray(raw["memory"],dtype=np.int64)
    steady = snap[snap[:,0]>=30*rate]
    if len(steady)<2 or snap[-1,0]!=(30+3*seconds)*rate:
        raise ValueError("Missing memory information")
    raw.update(start=start, end=stamp(),versions=versions,hostSeconds=host_duration,
               initialWorking=int(snap[0,1]),afterLoadWorking=int(snap[1,1]),
               peakWS=int(snap[:,2].max()),peakOverBase=int(snap[:,2].max()-snap[0,1]),
               privateIncrease=int(snap[1,3]-snap[0,3]),peakPrivate=int(steady[:,3].max()),
               steadyPrivateDelta=int(steady[-1,3]-steady[0,3]),
               steadyPeakPrivateDelta=int(steady[:,3].max()-steady[0,3]),
               threadCPUSeconds=float((steady[-1,4:6]-steady[0,4:6]).sum()*.0000001),
               meanProcessUs=sum(z[1] for z in raw["stages"][1:])/sum(z[0] for z in raw["stages"][1:])*.001)
    if trace:
        raw["summary"]=analyze(path,raw)
        raw["traceHash"]=sha(path)
        s=raw["summary"]["steady"]
        print(stamp(),key,s["blocks"],"p99/peak us",s["wallUs"][-2:],
              "over",s["over"],"slips",s["slip"],"growth",raw["steadyPrivateDelta"],flush=True)
    else:
        print(stamp(),key,"no per-block log, mean us",raw["meanProcessUs"],flush=True)
    if sha(exe)!=versions["host"] or sha(module)!=versions["plugin"]:
        raise ValueError("Changed module")
    write(dest/(key+".json"),raw)
    return key,raw


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--build",default="p6-native")
    ap.add_argument("--inputs",default="p6-loads")
    ap.add_argument("--seconds",type=int,default=300,choices=range(30,301,30))
    ap.add_argument("--offline",action="store_true")
    ap.add_argument("--observer",action="store_true")
    ap.add_argument("--rates",type=int,nargs="+",default=[48000,44100],choices=[48000,44100])
    ap.add_argument("--widths",type=int,nargs="+",default=[64,32,128,256,0,-1],choices=[32,64,128,256,0,-1])
    args=ap.parse_args()
    if not all(re.fullmatch("p6-[A-Za-z0-9-]+",v) for v in (args.build,args.inputs,args.name)):
        ap.error("Use unique p6- names")
    folder = OUT/args.build
    inputs = OUT/args.inputs
    dest = OUT/args.name
    dest.mkdir()
    versions = dict(host=sha(folder/"callback-test.exe"),
                    plugin=sha(folder/"PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3"),
                    **{str(r):sha(inputs/f"{r}.f32") for r in args.rates})
    cpu=platform.processor()
    if sys.platform=="win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu=winreg.QueryValueEx(k,"ProcessorNameString")[0]
    manifest = dict(begin=stamp(),versions=versions, settings=vars(args), cpu=cpu, logical=os.cpu_count(),
                    source=sha(Path(__file__)),nativeSource=sha(Path("native/callback-test.cpp")),
                    os=platform.platform(),python=sys.version, numpy=np.__version__,records={})
    write(dest/"run.json",manifest)
    wire={}
    for width in args.widths:
        for rate in args.rates:
            arms = [(True,False),(False,False),(True,True)] if args.observer else [(True,False)]
            for trace,capture in arms:
                key,v=run_one(dest,folder,inputs,rate,width,args.seconds,not args.offline,trace,capture,versions)
                manifest["records"][key]=sha(dest/(key+".json"))
                write(dest/"run.json",manifest)
                if wire.setdefault(rate,v["wire"])!=v["wire"]:
                    raise ValueError("Different events across schedules or instrumentation")
    manifest["end"]=stamp()
    write(dest/"run.json",manifest)


if __name__=="__main__":
    main()
