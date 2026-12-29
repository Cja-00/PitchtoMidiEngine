"""Stage Focus in its own location. Reconstruct the original Clarity sources
from the unchanged versioned layers and verify them before making changes.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OUT = BASE.parent / "bench-out"
PRODUCT = "PitchtoMidiEngine v0.6"
VERSION = "0.6.0"
IDENTITY = (0x8677FAC3, 0xF5594CAD, 0xA6ABAD48, 0xFA631B98)
STATE = 0x504D4506
BUNDLE = PRODUCT + ".vst3"
MODULE = Path(BUNDLE) / "Contents/x86_64-win" / BUNDLE

spec = importlib.util.spec_from_file_location("clarity_prior", BASE/"v05/stage.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
replace = prior.replace
uid = prior.uid


def prepare(name, src):
    if name == "engine.hpp":
        src = replace(src, "unsigned rapid=clarityDefault;",
                      "unsigned rapid=focusDefault;\n    unsigned experiments=~0u;\n    bool explain=false;")
        src = replace(src, '#include "clarity-config.hpp"',
                      '#include "clarity-config.hpp"\n#include "focus-config.hpp"')
        src = replace(src, "LowAttack, SoftGroup, Resolution };", "LowAttack, SoftGroup, Resolution, Emergence, Superposed, Prediction, SettledEnd, IsolatedEnd, PostContact, ContactCheck, UpperProbe, Unmasked };")
    if name == "engine.cpp":
        src = replace(src, '#include "clarity.hpp"', '#include "clarity.hpp"\n#include "residual.hpp"')
        point = "                poly.step(sp,history.data()+2048+cursor,time,o,out,serial);"
        src = replace(src, point, point + "\n                focus::incoming(poly,o,out,serial);\n                poly.afterContact.inspect(poly,sp,history.data()+2048+cursor,o,out,serial);\n                poly.upperCycle.step(poly,sp,history.data()+2048+cursor,o,out,serial);")
        anchor = "                poly.log=o.decisions;"
        src = replace(src,anchor,anchor+"""
                poly.listen(sp,history.data()+2048+cursor,time-1,o);""")
    if name == "replay.cpp":
        anchor='        if(const char* p=std::getenv("RAPID_FLAGS")) opt.rapid=unsigned(std::strtoul(p,nullptr,0));'
        src=replace(src,anchor,anchor+"""
        opt.explain=std::getenv("PITCH_INNOVATION")!=nullptr;
        if(opt.rapid & focus::active){
            opt.experiments=opt.rapid & ~focus::active;
            // Replay-only comparison with the original velocity scale.
            bool originalVelocity=opt.rapid==0xbfffffffu;
            opt.rapid=focusDefault;
            if(originalVelocity)opt.rapid&=~(1u<<12);
        }""")
    if name == "poly.hpp":
        src = replace(src, '#include "chord-strings.hpp"', '#include "chord-strings.hpp"\n#include "ownership.hpp"\n#include "innovation.hpp"\n#include "dyad.hpp"\n#include "restrike.hpp"\n#include "upper-cycle.hpp"')
        src = replace(src, '    Held held[6]{};', '''    Held held[6]{};
    focus::Ownership history;
    focus::Innovation fresh;
    focus::Dyad dyad;
    focus::Restrike afterContact;
    focus::UpperCycle upperCycle;
    void listen(const Spectrum& sp,const double* x,Tick u,const Options& o){
        history.observe(*this,sp,x,u,o);
        dyad.observe(*this,u,o);
        afterContact.observe(*this,sp,x,u,o);
    }''')
        src = replace(src, '        std::fill_n(held,6,Held{});',
                      '        history.reset();fresh.reset();dyad.reset();afterContact.reset();upperCycle.reset();\n        std::fill_n(held,6,Held{});')
        src = replace(src, 'bool ensemble=false,fromChord=false,independent=false,combined=false,preliminary=false;',
                      'bool ensemble=false,fromChord=false,independent=false,combined=false,preliminary=false,predictedSeries=false,fromResidual=false; Tick octaveAt=never;')
        anchor = "            held[i].link=v.id;held[i].loss=held[i].handoff=never;"
        src = replace(src, anchor, anchor + """
            if(held[i].predictedSeries){
                // Adopt the independently fitted pair without disturbing
                // either public identity, attack velocity or bend channel.
                auto& h=held[i];
                h.predictedSeries=h.combined=h.ensemble=false;
                h.level=h.peak=v.attackLevel;
                h.at=never;
            }""")
        anchor = '    int open(const Group& g,int slot,int& serial,Batch& out,Decisions::Action reason){'
        src = replace(src,anchor,anchor+'''
        if(fresh.repeated(*this,g,slot,reason) || history.explains(*this,g,slot,reason))return -1;''')
        anchor = '    void follow(int i,const Options& o,const Spectrum& sp,const double* x,Batch& batch){'
        src = replace(src,anchor,anchor+'''
        if(dyad.follow(*this,i,o,batch) || history.continues(*this,i,sp,x,o,batch))return;''')
        # Preserve side effects of the bend handoff before rescuing a loss.
        anchor='((flags&clarity::lift)&&clarity::retainLower(*this,h,sp,x,floor)))'
        src=replace(src,anchor,anchor[:-1]+'||dyad.supports(*this,h.id))')
        anchor='        if(!lines&&common>0&&now-v.born>samples(80))gone=true;'
        src=replace(src,anchor,anchor+"""
        // A shorter view can see a mute before the pitch tracker lets
        // go. It may start the usual loss clock, but never time a bend.
        if(!gone && (o.rapid&focus::active) && (o.experiments&focus::nearerEnd) &&
           v.key>45 && now-v.born>samples(90) && now-v.born<samples(250) &&
           !v.fromChord && !v.combined && v.peak>3*floor && energy<.52*v.peak){
            bool alone=true;
            for(auto& other:held)if(other.id && other.id!=v.id)alone=false;
            // A new quiet string one octave below can already be present
            // while its strongest harmonic belongs to the first note.
            // Preserve the longer observation for this transition.
            if(lag.err<.27 && abs(v.pitch-lag.note-12)<.94)v.octaveAt=now;
            if(alone && now-v.octaveAt>samples(48)){
                double shortPower=0.;
                for(int h=1;h<=6 && h*f<4200;h++)
                    shortPower+=.5*sq(spec.at(h*f));
                if(shortPower<sq(.29*v.peak))gone=true;
            }
        }""")
        anchor="        tail.analyze(x,end/4);"
        src = replace(src,anchor,anchor+"\n        fresh.step(*this,o,out,serial);")
    if name == "articulate.hpp":
        anchor="        open(g, own, serial, out, Decisions::Upper);"
        # Two views of the same pick can confirm an octave at different
        # times. A subsequent independent crest must still be playable.
        src=replace(src,anchor,"""        if(own>=0 && held[own].fromResidual && held[own].key==g.key &&
           now-held[own].born<samples(52) && lastPick<=held[own].born &&
           pick.crest-held[own].born<samples(16))return;
""" + anchor)
    if name == "api.hpp":
        src = replace(src,uid(prior.IDENTITY),uid(IDENTITY))
        src = replace(src,f"0x{prior.STATE:08x}",f"0x{STATE:08x}")
        src = replace(src,'"Clarity","Articulate (v0.4)"','"Focus","Clarity (v0.5)"')
    if name == "plugin.cpp":
        src = replace(src,"options.rapid=last[Algorithm]?articulateDefault:clarityDefault;",
                      "options.rapid=last[Algorithm]?clarityDefault:focusDefault;")
    if name == "host-test.cpp":
        src = replace(src,"opts.rapid=selective?clarityDefault:articulateDefault;",
                      "opts.rapid=selective?focusDefault:clarityDefault;")
    if name == "phase6-test.cpp":
        src = replace(src, "v0.5 identity,", "v0.6 identity,")
        src = replace(src, f"0x{prior.prior.STATE:08x}", f"0x{prior.STATE:08x}")
        src = replace(src, uid(prior.prior.IDENTITY), uid(prior.IDENTITY))
    if name == "CMakeLists.txt":
        src = replace(src,"PitchtoMidiEngine05 VERSION","PitchtoMidiEngine06 VERSION")
    if name in ("api.hpp","phase6-test.cpp","CMakeLists.txt"):
        src = replace(src, prior.PRODUCT, PRODUCT)
        src = replace(src, prior.VERSION, VERSION)
    return src


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stage(build,check=False):
    if not re.fullmatch(r"v06-[A-Za-z0-9-]+",build):
        raise ValueError("Use a v06- build name")
    dest=OUT/build/"src"
    if not dest.resolve().is_relative_to(OUT.resolve()):
        raise ValueError("Unexpected build directory")
    if not check:
        dest.mkdir(parents=True, exist_ok=True)
    files=[*sorted(BASE.glob("*.hpp")), BASE/"CMakeLists.txt",
           *(BASE/(f+".cpp") for f in ("engine","replay","hold-test","context-test","plugin",
                    "host-test","receiver","event-test","phase6-test","callback-test")),
           *(p for layer in ("v03","v04","v05","v06") for p in sorted((BASE/layer).glob("*.hpp")))]
    if len({p.name for p in files})!=len(files):
        raise ValueError("Conflicting sources")
    original=(OUT/"v05-candidate/sources.json").read_bytes()
    if sha(original)!="b401a324a8c5a1242322dd4b8b0911ae80ba3c0c0d76e1d55c0428616116fc8f":
        raise ValueError("Original manifest changed")
    expected=json.loads(original)["generated"]
    hashes={}
    for path in files:
        text=path.read_text(encoding="utf8")
        if path.parent!=HERE:
            text=prior.prepare(path.name,text)
            if sha(text.encode())!=expected.pop(path.name):
                raise ValueError("Different Clarity source "+path.name)
            text=prepare(path.name,text)
        content=text.encode()
        target=dest/path.name
        if not target.exists() or target.read_bytes()!=content:
            if check:
                raise ValueError("Staged source mismatch "+path.name)
            target.write_bytes(content)
        hashes[path.name]=sha(content)
    if expected:
        raise ValueError("Missing sources")
    manifest=dict(product=PRODUCT,version=VERSION,uid=IDENTITY,generated=hashes)
    if check:
        data=json.loads((dest.parent/"sources.json").read_bytes())
        if data != json.loads(json.dumps(manifest)):
            raise ValueError("Staging receipt mismatch")
        return data
    (dest.parent/"sources.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8")
    print("Prepared",len(hashes),"sources in",dest)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("build",nargs="?",default="v06-lab")
    stage(parser.parse_args().build)
