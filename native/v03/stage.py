"""Staging only. Keep v0.2 sources and the paired evaluation seal intact.

The audio implementation lives in rapid.hpp. These checked substitutions
wire it into a private copy of the tested wrapper and its boundary tests.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OUT = BASE.parent/"bench-out"
PRODUCT = "PitchtoMidiEngine v0.3"
VERSION = "0.3.0"
IDENTITY = (0x1726C6BB, 0x77D74C87, 0x9CF8CFCE, 0xFA8A98B9)
STATE = 0x504D4503
BUNDLE = PRODUCT+".vst3"
MODULE = Path(BUNDLE)/"Contents/x86_64-win"/BUNDLE


def replace(src, old, new, count=1):
    if src.count(old) != count:
        raise ValueError(f"Expected {count} occurrences of {old!r}")
    return src.replace(old, new)


def prepare(name, src):
    if name == "engine.hpp":
        src = replace(src, "struct Options {", '#include "rapid-config.hpp"\nstruct Options {\n    unsigned rapid=rapidDefault;')
        src = replace(src, "Replaced, Chord };", "Replaced, Chord, QuickPeriod, FastDamp, ShortGroup, Renew };")
    if name == "engine.cpp":
        src = replace(src, '#include "poly.hpp"', '#include "rapid.hpp"')
        src = replace(src, '    Poly poly;', '    Rapid poly;')
        src = replace(src, 'voices,size,time-1,o.threshold,out,serial);',
                      'voices,size,time-1,o.threshold,out,serial,o.rapid);')
    if name == "poly.hpp":
        src = replace(src, '#include "stack.hpp"', '#include "stack.hpp"\n#include "guards.hpp"')
        src = replace(src, "            int reason=gate(g,own,o);", """            int reason=gate(g,own,o);
            if(!reason&&own<0&&(o.rapid&fast::harmonic)&&underlying(*this,g))reason=21;""")
    if name == "pick.hpp":
        src = replace(src, 'struct Frame { double amp[lines]{};', 'struct Frame { Z z[lines]{}; double amp[lines]{};')
        src = replace(src, 'frame.amp[k]=s;', 'frame.amp[k]=s; frame.z[k]=scratch[k]*(2./(n-1));')
    if name == "api.hpp":
        src = replace(src, "0x1376AAEB,0x26DE4979,0x9BE45240,0xE4D9572E",
                      ",".join(f"0x{v:08X}" for v in IDENTITY))
        src = replace(src, "0x504d4502", f"0x{STATE:08x}")
        src = replace(src, '"Ensemble","Joint (v0.1)"', '"Rapid","Ensemble (v0.2)"')
    if name == "plugin.cpp":
        src = replace(src, "options.model=last[Algorithm]?Model::Legacy:Model::Coupled;",
                      "options.model=Model::Coupled;\n        options.rapid=last[Algorithm]?0:rapidDefault;")
    if name == "replay.cpp":
        # Only offline replay accepts switches. No environment reads in the plugin.
        src = replace(src, "        Inspection probe;", '''        if(const char* p=std::getenv("RAPID_FLAGS")) opt.rapid=unsigned(std::strtoul(p,nullptr,0));
        Inspection probe;''')
    if name == "receiver.cpp":
        # This component test can optionally consume a local Surge processor
        # state via stdin. It never writes the state, patch or user defaults.
        state = (BASE/"event-test.cpp").read_text(encoding="utf8")
        block = state[state.index("struct Snapshot final"):state.index("static bool finished")]
        src = replace(src,"int main(int argc",block+"int main(int argc")
        src = replace(src,"CHECK(argc==7||argc==8);", "CHECK(argc>=7&&argc<=9);")
        src = replace(src,"CHECK(recorded==(argc==8));",'''CHECK(recorded==(argc>=8));
    Snapshot patch;
    if(argc==9){
        CHECK(!std::strcmp(argv[8],"A")||!std::strcmp(argv[8],"B"));
        _setmode(_fileno(stdin),_O_BINARY);
        int n=0;
        CHECK(std::fread(&n,4,1,stdin)==1&&n>32&&n<1024*1024);
        patch.bytes.resize(n);
        CHECK(std::fread(patch.bytes.data(),1,n,stdin)==patch.bytes.size());
    }''')
        src = replace(src,"    PClassInfo info{};",'''    if(argc==9&&argv[8][0]=='B')
        CHECK(sender.ctl->setParamNormalized(Algorithm,1.)==kResultOk);
    PClassInfo info{};''')
        src = replace(src,"    auto* mapping=",'''    if(argc==9){
        CHECK(c->setState(&patch)==kResultOk&&patch.at>0);
        if(separate){
            patch.at=0;
            auto result=ctl->setComponentState(&patch);
            CHECK(result==kResultOk||result==kNotImplemented);
            std::printf("Separate controller state result %d\\n",int(result));
        }
    }
    auto* mapping=''')
    if name == "host-test.cpp":
        src = replace(src, '''        // Reuse the old Joint goldens for the fallback. For Ensemble,
        // compare the entire wire stream to direct causal analysis.
        if(selective){''','''        // Both modes have independent, direct causal references.
        {''')
        src = replace(src, "Options opts;opts.model=Model::Coupled;",
                      "Options opts;opts.model=Model::Coupled;opts.rapid=selective?rapidDefault:0;")
    if name == "phase6-test.cpp":
        src = replace(src, "P6 identity,", "v0.3 identity,")
        src = replace(src, "0x504d4501", "0x504d4502")
        src = replace(src, "0x533F163D,0xDEEA4F17,0xA23FC378,0xEC2DF28F",
                      "0x1376AAEB,0x26DE4979,0x9BE45240,0xE4D9572E")
    if name == "CMakeLists.txt":
        src = replace(src, "PitchtoMidiEngineP6 VERSION", "PitchtoMidiEngine03 VERSION")
        for js in ("probe.mjs", "host-fixtures.mjs"):
            src = replace(src, '$'+'{CMAKE_CURRENT_SOURCE_DIR}/'+js, (BASE/js).as_posix())
            src = replace(src, "DEPENDS "+js, 'DEPENDS "'+(BASE/js).as_posix()+'"')
        src = re.sub(r"\.\./bench/([\w.-]+\.mjs)",
                     lambda m: '"'+(BASE.parent/"bench"/m[1]).as_posix()+'"', src)
    if name in ("api.hpp", "phase6-test.cpp", "CMakeLists.txt"):
        src = replace(src, "PitchtoMidiEngine P6", PRODUCT)
        src = replace(src, "0.2.0", VERSION)
    return src


def stage(build):
    if not re.fullmatch(r"v03-[A-Za-z0-9-]+", build):
        raise ValueError("Use a private v03- build name")
    dest = OUT/build/"src"
    if not dest.resolve().is_relative_to(OUT.resolve()):
        raise ValueError("Unexpected build directory")
    dest.mkdir(parents=True, exist_ok=True)
    files = [*sorted(BASE.glob("*.hpp")), BASE/"CMakeLists.txt",
             *(BASE/(f+".cpp") for f in ("engine","replay","hold-test","context-test","plugin",
                 "host-test","receiver","event-test","phase6-test","callback-test"))]
    overlay = sorted(HERE.glob("*.hpp"))
    if len({p.name for p in files+overlay}) != len(files+overlay):
        raise ValueError("Refusing to hide original header")
    hashes = {}
    for p in files+overlay:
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
    ap.add_argument("build",nargs="?",default="v03-native")
    stage(ap.parse_args().build)
