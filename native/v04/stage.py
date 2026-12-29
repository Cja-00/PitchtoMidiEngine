"""Build a separate v0.4 source tree. Reuse the frozen wrapper and Rapid.

The substitutions below change the product identity, the engine type and
the two tracker choices. No edits to the prior builds or reference trees.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OUT = BASE.parent/"bench-out"
PRODUCT = "PitchtoMidiEngine v0.4"
VERSION = "0.4.0"
IDENTITY = (0x1A9800AF, 0xC8D04F8F, 0x986DCE4F, 0x6BDCF209)
STATE = 0x504D4504
BUNDLE = PRODUCT+".vst3"
MODULE = Path(BUNDLE)/"Contents/x86_64-win"/BUNDLE

spec = importlib.util.spec_from_file_location("stage_rapid", BASE/"v03/stage.py")
rapid = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rapid)
replace = rapid.replace


def uid(words):
    return ",".join(f"0x{v:08X}" for v in words)


def prepare(name, src):
    src = rapid.prepare(name, src)
    if name == "engine.hpp":
        src = replace(src, '#include "rapid-config.hpp"', '#include "articulate-config.hpp"')
        src = replace(src, "unsigned rapid=rapidDefault;", "unsigned rapid=articulateDefault;")
        src = replace(src, "ShortGroup, Renew };", "ShortGroup, Renew, Reattack, Change, ClearTail, Overlap, LowPeriod, Upper, Landing, GroupMute };")
    if name == "engine.cpp":
        src = replace(src, '#include "rapid.hpp"', '#include "articulate.hpp"')
        src = replace(src, '    Rapid poly;', '    Articulate poly;')
    if name == "poly.hpp":
        src = replace(src, '#include "guards.hpp"', '#include "guards.hpp"\n#include "attribution.hpp"')
        src = replace(src, 'const Voice* voices,int count,Tick u,double floor,Batch& out,int& serial){',
                      'const Voice* voices,int count,Tick u,double floor,Batch& out,int& serial,unsigned flags){')
        src = replace(src, '            if(i<0||(v.onset()==now&&now-held[i].born>samples(40)&&!falling)){',
                      '''            if(i>=0&&v.onset()==now&&(flags&attack::pair)&&
               pairReset(*this,held[i],v,voices[1-j]))falling=true;
            if(i<0||(v.onset()==now&&now-held[i].born>samples(40)&&!falling)){''')
        src = replace(src, "        bool ensemble=false;", "        bool ensemble=false,fromChord=false;")
        src = replace(src, "        v.id=serial;v.key=g.key;v.born=now;v.pitch=g.pitch;",
                      """        v.id=serial;v.key=g.key;v.born=now;v.pitch=g.pitch;
        v.fromChord=reason==Decisions::Chord;""")
        src = replace(src, "        const auto& frame=now-v.born>=samples(56)?tail:spec;",
                      """        if((o.rapid&attack::anchor)&&followRoot(*this,v,sp,x,o,batch))return;
        // A chord root found in the long spectrum can disappear in
        // the shorter view. Keep the observation that admitted it.
        const auto& frame=now-v.born>=samples(56)||((o.rapid&attack::chord)&&v.fromChord)?tail:spec;""")
        src = replace(src, "        if(active>=2&&lag.err>.035)return;",
                      """        if((o.rapid&attack::bass)&&active==0&&lag.key()<40&&lag.err>.065){
            // An incomplete attack at the octave can line up first
            // at twice the period. Require enough odd-order energy
            // to rule out that common ambiguity in a noisy estimate.
            double odd=0;
            for(int j=0;j<limit;j+=2)odd+=sq(peaks[j]);
            if(odd<sq((lag.err>.18 ? .855 : .79)*g.level))return;
        }
        if((o.rapid&attack::fret)&&active==1&&lag.err>.025)
            for(auto& v:held)if(v.id&&abs(lag.note-v.pitch)<2.45&&abs(lag.note-lag.key())>.24)return;
        if(active>=2&&lag.err>.035)return;""")
        src = replace(src, "            int reason=gate(g,own,o);", """            int reason=gate(g,own,o);
            if(!reason&&(o.rapid&attack::fret)&&trailingContact(*this,g))reason=23;
            if(!reason&&own<0&&(o.rapid&attack::ownership)&&claimed(*this,g))reason=22;""")
    if name == "rapid.hpp":
        src = replace(src, 'Poly::couple(sp,x,v,count,u,floor,out,serial);',
                      'Poly::couple(sp,x,v,count,u,floor,out,serial,flags);')
        src = replace(src, "        int slot=owner(g);", """        int slot=owner(g);
        if(slot<0&&(o.rapid&attack::ownership)&&sharedAttack(*this,g))return;""", 2)
    if name == "api.hpp":
        src = replace(src, uid(rapid.IDENTITY), uid(IDENTITY))
        src = replace(src, f"0x{rapid.STATE:08x}", f"0x{STATE:08x}")
        src = replace(src, '"Rapid","Ensemble (v0.2)"', '"Articulate","Rapid (v0.3)"')
    if name == "plugin.cpp":
        src = replace(src, "options.rapid=last[Algorithm]?0:rapidDefault;",
                      "options.rapid=last[Algorithm]?rapidDefault:articulateDefault;")
    if name == "host-test.cpp":
        src = replace(src, "opts.rapid=selective?rapidDefault:0;",
                      "opts.rapid=selective?articulateDefault:rapidDefault;")
    if name == "phase6-test.cpp":
        src = replace(src, "v0.3 identity,", "v0.4 identity,")
        src = replace(src, "0x504d4502", f"0x{rapid.STATE:08x}")
        src = replace(src, "0x1376AAEB,0x26DE4979,0x9BE45240,0xE4D9572E", uid(rapid.IDENTITY))
    if name == "CMakeLists.txt":
        src = replace(src, "PitchtoMidiEngine03 VERSION", "PitchtoMidiEngine04 VERSION")
    if name in ("api.hpp", "phase6-test.cpp", "CMakeLists.txt"):
        src = replace(src, rapid.PRODUCT, PRODUCT)
        src = replace(src, rapid.VERSION, VERSION)
    return src


def stage(build):
    if not re.fullmatch(r"v04-[A-Za-z0-9-]+", build):
        raise ValueError("Use a private v04- build name")
    dest = OUT/build/"src"
    if not dest.resolve().is_relative_to(OUT.resolve()):
        raise ValueError("Unexpected build directory")
    dest.mkdir(parents=True, exist_ok=True)
    files = [*sorted(BASE.glob("*.hpp")), BASE/"CMakeLists.txt",
             *(BASE/(f+".cpp") for f in ("engine","replay","hold-test","context-test","plugin",
                 "host-test","receiver","event-test","phase6-test","callback-test")),
             *sorted((BASE/"v03").glob("*.hpp")), *sorted(HERE.glob("*.hpp"))]
    if len({p.name for p in files}) != len(files):
        raise ValueError("Refusing to hide original header")
    hashes = {}
    for p in files:
        content = prepare(p.name,p.read_text(encoding="utf8")).encode()
        target = dest/p.name
        if not target.exists() or target.read_bytes()!=content:
            target.write_bytes(content)
        hashes[p.name] = hashlib.sha256(content).hexdigest()
    manifest = dict(product=PRODUCT,version=VERSION,uid=IDENTITY,generated=hashes)
    (dest.parent/"sources.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8")
    print("Prepared",len(hashes),"sources in",dest)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("build",nargs="?",default="v04-native")
    stage(ap.parse_args().build)
