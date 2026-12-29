"""Build v0.5 candidates against the unchanged v0.4 source tree.

All generated files stay under bench-out. Keep exact substitution counts
and a digest for every translation unit used by each trial.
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
PRODUCT = "PitchtoMidiEngine v0.5"
VERSION = "0.5.0"
IDENTITY = (0xAF52058C, 0xF4D54026, 0x8F90F093, 0x69DBCB74)
STATE = 0x504D4505
BUNDLE = PRODUCT+".vst3"
MODULE = Path(BUNDLE)/"Contents/x86_64-win"/BUNDLE

spec = importlib.util.spec_from_file_location("stage_prior", BASE/"v04/stage.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
replace = prior.replace


def uid(words):
    return ",".join(f"0x{v:08X}" for v in words)


def prepare(name, src):
    src = prior.prepare(name, src)
    if name == "dsp.hpp":
        src = replace(src, '#include <bit>', '#include <bit>\n#include "lag-grid.hpp"')
        src = replace(src, """        for(int k=lo-1;k<=hi+1;k++){
            double dot=0,e=ref;
            for(int i=0;i<w;i++){double v=y[i+k];dot+=y[i]*v;e+=v*v;}
            d[k]=1-2*dot/e;
            if(k>=lo&&k<=hi)best=min(best,d[k]);
        }""",
                      """        lagGrid(y,w,lo-1,hi+1,ref,d);
        for(int k=lo;k<=hi;k++)best=min(best,d[k]);""")
    if name == "engine.hpp":
        src = replace(src, '#include "articulate-config.hpp"', '#include "clarity-config.hpp"')
        src = replace(src, "unsigned rapid=articulateDefault;", "unsigned rapid=clarityDefault;")
        src = replace(src, "Landing, GroupMute };",
                      "Landing, GroupMute, Pluck, Decay, LowAttack, SoftGroup, Resolution };")
    if name == "attribution.hpp":
        src = replace(src, "if(v.key > 42 || s.now - v.born",
                      "if((v.key > 42 && !v.independent) || s.now - v.born")
    if name == "poly.hpp":
        src = replace(src, "            adjust(v,v.pitch+step,batch);",
                      """            if(o.rapid & clarity::resolution)step=clarity::lowerStep(*this,v,sp,x,o,step);
            adjust(v,v.pitch+step,batch);""")
        line = "        if(slots[0]<0&&now-voices[0].onset()>samples(32))return;"
        src = replace(src, line, line + """
        // Removing other chord members can reveal a periodic pair.
        // Keep the two current IDs until an actual attack is supported.
        if(!linked&&slots[0]>=0&&slots[1]>=0&&
           (held[slots[0]].foundation||held[slots[1]].foundation)&&
           now-lastPick>samples(90)&&pick.depth<2.4)return;
        if(!linked&&(flags&clarity::contact)&&clarity::stalePair(*this,voices,slots))return;
        if(!linked&&(flags&clarity::contact)&&clarity::unreliablePair(*this,sp,x,voices,slots))return;""")
        src = replace(src, '#include "attribution.hpp"', '#include "chord-strings.hpp"')
        src = replace(src, "        int link=0;", "        int link=0,unclaimed=0;")
        src = replace(src, "bool ensemble=false,fromChord=false;",
                      """bool ensemble=false,fromChord=false,independent=false,combined=false;
        Tick higher=never,dipStart=never,glideAt=never;
        int partner=0;
        double centre=0;""")
        src = replace(src, "    Tick turn=0;", """    Tick turn=0,lastBase=never,hintAt=never;
    int baseKey=0,lowHint=0;""")
        src = replace(src, "turn=0;now=0;lastPick=never;",
                      "turn=0;now=0;lastPick=never;lastBase=hintAt=never;baseKey=lowHint=0;")
        # A nearby change of quantised key on a continuing bend does not
        # by itself establish a new pluck. Keep the existing note and channel.
        src = replace(src, "        }else close(slot,out,Decisions::Replaced);",
                      """        }else{
            auto& h=held[slot];
            if((reason==Decisions::Overlap||reason==Decisions::Upper||reason==Decisions::Renew)&&
               now-h.glideAt<samples(34)&&now-lastPick>samples(78)&&
               abs(g.pitch-h.pitch)<.74&&g.level<1.5*h.level)return slot;
            if(reason==Decisions::Renew&&h.independent&&g.key!=h.key&&now-h.higher<samples(240)&&
               h.loss==never&&abs(g.pitch-h.pitch)<.32&&g.level<1.25*h.level)return slot;
            close(slot,out,Decisions::Replaced);
        }""")
        line = "        v.fromChord=reason==Decisions::Chord;"
        src = replace(src, line, line+"\n        v.centre=v.pitch;")
        line = "        periodic(sp,x,o,out,serial);"
        src = replace(src, line, """        if(o.rapid&clarity::lift)
            for(auto& h:held)if(h.id)h.centre+=.022*(h.pitch-h.centre);
""" + line)
        # Independent loss of the high or low member can predate the end
        # of a private pair. Use the long frame as usual for ensemble voices.
        line = """        if(v.link)return;
        if(v.handoff!=never){"""
        src = replace(src, line, """        if(v.foundation){
            clarity::followFoundation(*this,i,sp,x,o,batch);
            return;
        }
        if(v.underlaid&&clarity::followMember(*this,i,sp,x,o,batch))return;
        if((o.rapid&clarity::lift)&&clarity::missingBass(*this,i,sp,x,o,batch))return;
        if(!v.link&&(o.rapid&clarity::lift)&&clarity::steadyUpper(*this,v,sp,x,o.threshold))v.loss=never;
        if(!v.link&&v.combined&&(o.rapid&clarity::lift)&&clarity::silenceTop(*this,i,sp,x,o,batch))return;
        if(v.link){
            if(o.rapid&clarity::lift)clarity::silenceTop(*this,i,sp,x,o,batch);
            return;
        }
        if(v.handoff!=never){""")
        line = "        if(v.ensemble){projected(i,o,batch);return;}"
        src = replace(src, line, line+"""
        if(o.rapid&clarity::lift){
            if(clarity::pairedGlide(*this,i,sp,x,o,batch))return;
            if(clarity::glide(*this,i,sp,x,o,batch))return;
            if(clarity::ringingUpper(*this,i,sp,x,o,batch))return;
        }
        if(clarity::traceLower(*this,i,sp,x,o,batch))return;""")
        # The recent, established pitch supplies one vote only. It still
        # needs a strong joint fit, an independent period and rising partials.
        line = "            if(clearStrike||p.hits>=(g.key<47||(g.key>=68&&own<0)?3:2)){"
        src = replace(src, line, """            if((o.rapid&clarity::resolution)&&own<0&&g.key==baseKey&&
               now-lastBase<samples(66)&&abs(lag.note-g.pitch)<.45&&lag.err<.24&&
               g.attacks>=5&&g.hits>=6&&g.change>.60&&g.index[0]>=0&&g.growth>.5&&
               sq(g.level)>.25*spec.total)clearStrike=true;
""" + line)
        src = replace(src, "}else if(live&&!remains&&!restruck)close(i,out,Decisions::PairEnd);",
                      """}else if(live&&!remains&&!restruck){
                    if(((flags&clarity::lift)&&clarity::steadyUpper(*this,h,sp,x,floor))||
                       ((flags&clarity::lift)&&clarity::pairMotion(*this,h,sp,x,floor))||
                       ((flags&clarity::resolution)&&clarity::steadyBass(*this,h,sp,x,floor))||
                       ((flags&clarity::lift)&&clarity::retainLower(*this,h,sp,x,floor))){
                        h.link=0;h.loss=never;
                    }else close(i,out,Decisions::PairEnd);
                }""")
        line = "        if(min(voices[0].pitch,b.pitch)<34.75){"
        src = replace(src, line, line+"""
            if(linked&&(flags&clarity::lift))for(auto& h:held)if(h.link&&h.key<=42)
                clarity::pairMotion(*this,h,sp,x,floor);""")
        # Save the decision before either public voice can be replaced.
        line = """        for(int j=0;j<2;j++){
            const auto& v=voices[j];
            int i=slots[j];"""
        src = replace(src, line, """        if((flags&clarity::contact)&&
           clarity::upperOnly(*this,sp,x,voices,slots,linked,floor,out))return;
        bool adopting=clarity::adoptingPair(*this,slots);
""" + line)
        # The joint estimator has already resolved this pair. It is
        # not a vote for a third root in the simultaneous chord fit.
        src = replace(src, "if(h.id&&!h.link&&now-h.born<=samples(44)",
                      "if(h.id&&!h.combined&&!h.link&&now-h.born<=samples(44)")
        line = "            if(i>=0&&v.onset()==now&&(flags&attack::pair)&&"
        src = replace(src, line, """            if(i>=0&&(flags&clarity::resolution)&&
               clarity::latePair(*this,held[i],v,voices[1-j]))falling=true;
""" + line)
        handoff = "            if(i<0||(v.onset()==now&&now-held[i].born>samples(40)&&!falling)){"
        src = replace(src, handoff, """            // A genuine bass re-pick below an older upper member stays eligible.
            if(i>=0&&(flags&clarity::resolution)&&v.onset()==now&&v.pitch+7<voices[1-j].pitch&&
               now-voices[1-j].onset()<samples(26)&&
               clarity::steadyBass(*this,held[i],sp,x,floor))falling=true;
            if(adopting&&v.born==now)falling=true;
            if(linked&&i>=0&&(flags&clarity::lift)&&v.onset()==now&&
               (abs(v.pitch-held[i].pitch)<.52||(held[i].pitch+9<voices[1-j].pitch&&
                v.attackLevel<.66*held[i].level&&abs(v.pitch-held[i].pitch)<2.65))&&
               clarity::pairMotion(*this,held[i],sp,x,floor)){
                if(abs(v.pitch-held[i].pitch)>.48){
                    for(auto& item:held)item.link=0;
                    return;
                }
                falling=true;
            }
""" + handoff)
        src = replace(src, "            adjust(held[i],v.pitch,out);",
                      """            double goal=v.pitch;
            if((flags&clarity::resolution)&&v.pitch+7<voices[1-j].pitch&&abs(v.pitch-held[i].key)>.24){
                double guide=clarity::steadyBass(*this,held[i],sp,x,floor);
                if(guide>0&&abs(v.pitch-guide)>.31)goal=guide+.25*(v.pitch-guide);
            }
            if(flags&clarity::lift)goal=clarity::upperCentre(*this,held[i],sp,x,floor,goal);
            adjust(held[i],goal,out);""")
        line = "        double f=hz(v.pitch),mass=0,moment=0,independent=0,common=0;"
        src = replace(src, line, "        double floor=clarity::chordFloor(*this,v,o);\n"+line)
        src = replace(src, "if(p.amp<o.threshold*.12)continue;", "if(p.amp<floor*.12)continue;")
        src = replace(src, "bool gone=mag<max(o.threshold*.20,.11*v.level)",
                      "bool gone=mag<max(floor*.20,.11*v.level)")
        line = "        if(own>=0&&held[own].link)return 16;"
        src = replace(src, line, line+"""
        if(own<0&&(o.rapid&clarity::pluck)&&now-hintAt<=samples(6)&&g.key==lowHint+12)return 30;
        if(own>=0&&now-held[own].glideAt<samples(34)&&now-lastPick>samples(72)&&
           abs(g.pitch-held[own].pitch)<.85&&g.novelty<1.16*held[own].level)return 28;""")
        gate = "            int reason=gate(g,own,o);"
        src = replace(src, gate, gate+"""
            if(!reason&&own>=0&&(o.rapid&clarity::pluck)&&clarity::unbroken(*this,own,sp,x,o,g))reason=29;
            if(!reason&&own<0&&(o.rapid&clarity::resolution)&&
               clarity::fallingTwelfth(*this,sp,x,o,g.pitch))reason=26;
            if(!reason&&own>=0&&clarity::continuing(*this,held[own],sp,x,o))reason=25;
            if(!reason&&own<0&&(o.rapid&clarity::contact)&&clarity::fadingContact(*this,sp,x,g))reason=24;
            if(!reason&&own<0&&(o.rapid&clarity::contact)&&clarity::isolatedContact(*this,sp,x,g))reason=27;""")
        line = "        if(!linked&&now-lastPick>samples(72)&&pick.depth<.75)return;"
        src = replace(src, line, line+"""
        if(!linked&&(flags&clarity::contact)&&clarity::unpickedPair(*this,sp,x,voices[0],b,floor))return;""")
        line = "        open(g,-1,serial,out,Decisions::Period);"
        src = replace(src, line, "        if((o.rapid&clarity::contact)&&!active&&clarity::shortContact(*this,sp,x,g.pitch))return;\n"+line)
        # A late chord addition needs evidence that its own root rose.
        src = replace(src, "            if(explained)continue;", """            if(explained)continue;
            if(g.hits<4||g.attacks<3){
                bool established=false;
                for(auto& v:held)if(v.id&&v.independent&&now-v.higher<samples(200))established=true;
                if(established)continue;
            }
            if((o.rapid&clarity::contact)&&now-sounding>samples(140)&&
               root.old>.78*root.amp&&g.root<.38*tail.top)continue;""")
    if name == "rapid.hpp":
        src = replace(src, "        if(after<before*.55)",
                      """        if(after<before*.55&&
           !((o.rapid&clarity::lift)&&clarity::recentRing(*this,held[old],held[recent],sp,x,o.threshold)))""")
        src = replace(src, '#include "strike.hpp"', '#include "lower-attack.hpp"')
        line = "        if(p.hits<votes)return;\n        if(!active&&fading(x,spec.rate/hz(g.pitch)))return;"
        src = replace(src, line, """        if((o.rapid&clarity::pluck)&&slot<0&&active>=2&&clarity::risingOctave(*this,g))return;
""" + line)
        line = "        auto& p=hidden;"
        src = replace(src, line, """        if((o.rapid&clarity::pluck)&&slot<0&&clarity::risingOctave(*this,g))return;
""" + line)
        src = replace(src, "fit.accuracy>.34||ratio<1.02)return;",
                      """fit.accuracy>.34||
           (ratio<1.02&&(!(o.rapid&clarity::pluck)||g.hits<7||fit.accuracy>=.115||owner(g)<0)))return;""")
        src = replace(src, "        if(p.hits<3)return;\n        if(p.hits<4){",
                      """        bool confirmed=(o.rapid&clarity::pluck)&&p.hits==2&&
            clarity::unsharedAttack(*this,slot,rise,fit,o.threshold);
        if(p.hits<3&&!confirmed)return;
        if(p.hits<4&&!confirmed){""")
        quick = "        open(g,-1,serial,out,Decisions::QuickPeriod);"
        for check, active, pitch in [
                ("        if(fading(x,lag.p))return;", "others", "lag"),
                ("            for(auto& v:held)if(v.id&&abs(v.pitch-lag.note)<.6)return;", "active", "q")]:
            test = f"        if({active}&&(o.rapid&clarity::lift)&&clarity::residualOctave(*this,x,o,{pitch}))return;"
            src = replace(src, check+"\n"+quick, check+"\n"+test+"\n"+quick)
        line = "        bool soft=active&&precise&&now-soloAt>samples(6)&&pick.depth>=3.5&&g.growth>.18&&g.novelty>.065*energy;"
        src = replace(src, line, """        bool after=!active&&(o.rapid&clarity::pluck)&&clarity::afterStop(*this,fit,margin,prediction);
        bool soft=after||(active&&precise&&now-soloAt>samples(6)&&pick.depth>=3.5&&g.growth>.18&&g.novelty>.065*energy);""")
        src = replace(src, "||(!g.root&&g.hits<5))return;", "||(!g.root&&g.hits<5&&!after))return;")
        src = replace(src, "int votes=(secure||concentrated||", "int votes=(after||secure||concentrated||")
    if name == "articulate.hpp":
        line = "        bool shortNote = now - v.born < samples(106);"
        src = replace(src, line, """        // A rising, still-ambiguous period can be the next string
        // over this one. Reconsider on the next independent observation.
        if((o.rapid & clarity::pluck) && now == pick.crest && now - lastPick > samples(40) &&
           lag.err > .14 && abs(lag.note - v.pitch) < .45 && energy > 1.14 * v.level) return;
""" + line)
        src = replace(src, '#include "bass-period.hpp"', '#include "picking.hpp"')
        src = replace(src, "            if(!(o.rapid & attack::change) || !shortNote || votes(lag.note, .34, .36) < 3) return;",
                      """            if(!(o.rapid & attack::change) || !shortNote ||
               (votes(lag.note, .34, .36) < 3 &&
                (!(o.rapid & clarity::resolution) || votes(lag.note, .38, .16) < 4))) return;""")
        src = replace(src, "            if(lag.err > .14 && (lag.key() >= 60 || votes(lag.note, .31, .33) < 3)) return;",
                      """            bool locked = (o.rapid & clarity::resolution) && clarity::lockedChange(*this, diff);
            if(lag.err > .14 && (lag.key() >= 60 || (!locked && votes(lag.note, .31, .33) < 3))) return;""")
        src = replace(src, "        if(gone(sp, x, prior, cur.pitch, gap, o.threshold)) close(old, out, Decisions::ClearTail);",
                      """        if(((o.rapid & clarity::resolution) &&
            clarity::maskedStop(*this, prior, cur, sp, x, gap, o.threshold)) ||
           gone(sp, x, prior, cur.pitch, gap, o.threshold)) {
            if((o.rapid & clarity::lift) && clarity::recentRing(*this, prior, cur, sp, x, o.threshold)) return;
            close(old, out, Decisions::ClearTail);
        }""")
        # Do not count the fading crest of one filtered upper attack
        # as a second onset just after the initial retrigger interval.
        src = replace(src, "            if(age > samples(118) && pick.depth < 5) return;",
                      """            if((o.rapid & clarity::pluck) && held[low].independent && q.key() == v.key &&
               age < samples(56) && now - pick.crest > samples(15) && pick.depth < 3.5 &&
               3 * recent < v.peak) return;
            if(age > samples(118) && pick.depth < 5) return;""")
        # At most two winners, six live keys, one prior, and two octaves.
        src = replace(src, "int keys[8] = {a.g.key, b.g.key};", "int keys[11] = {a.g.key, b.g.key};")
        line = """        for(int k = 0; k < count; k++) {
            if(k == 1 && a.g.key == b.g.key) continue;"""
        src = replace(src, line, """        int standard = count;
        int priorLow = (o.rapid & clarity::pluck) ? clarity::alternatives(*this, a, keys, count) : 0;
""" + line)
        line = "            bool precise = growing && q.accuracy"
        src = replace(src, line, """            bool below = (o.rapid & clarity::pluck) && clarity::belowRinging(*this, key, g);
            if(below && clarity::confirmedRoot(*this, key, a, b, f, q)) {
                growing = changed = true;
            } else if(k >= standard) continue;
""" + line)
        src = replace(src, "            if(p.hits < 2) continue;\n            if(own >= 0) {",
                      """            bool repeatedPhase = own < 0 && below && key == priorLow && masked && g.root &&
                                 g.low >= 3 && g.attacks >= 5 && f.purity > .78 && g.novelty > .65 * energy;
            if(p.hits < 2 && !repeatedPhase) continue;
            if(own >= 0) {""")
        src = replace(src, "if(h.key < 43 && u - h.born > samples(300))",
                      "if((h.key < 43 || h.independent) && u - h.born > samples(300))")
        src = replace(src, "if(v.key < 43 && now - v.born >= samples(240))",
                      """if((v.key < 43 || ((o.rapid & clarity::filter) && v.independent)) &&
                   now - v.born >= samples(v.independent ? 36 : 240))""")
        line = "        if(cur.key < 40 || prior.key < 40) return;"
        src = replace(src, line, line+"""
        if(prior.independent && cur.pitch > prior.pitch + 3.5 && now - prior.born < samples(190) &&
           clarity::freshRoot(prior, sp, x, o.threshold)) return;""")
        line = "        // Eighty ms at the maximum internal rate, enough for the"
        src = replace(src, line, """        if(held[low].independent && count >= 2 && clarity::ringingChord(*this, low)) return;
""" + line)
        src = replace(src, "if(q.key() <= held[low].key + 5 || q.key() > 90",
                      "if(q.key() <= held[low].key + (held[low].independent ? 3 : 5) || q.key() > 90")
        src = replace(src, "if(ratio < 3.4 || pick.depth < 3 || q.err > .115 || p.hits < 3) return;",
                      """if(held[low].independent && ratio < 3.4) {
                    if(q.err > .14 || pick.depth < 3 || now - held[low].higher > samples(210) ||
                       !clarity::newHarmonics(sp, y, q, recent, filter.scale * o.threshold)) return;
                } else if(ratio < 3.4 || pick.depth < 3 || q.err > .115 || p.hits < 3) return;""")
        line = "            if(shock < .38 || mismatch(y - gap, sp.samples(9), old) > .42) return;"
        src = replace(src, line, line+"""
            if(held[low].independent && q.note < v.pitch - .17 &&
               recent < .92 * rms(y - sp.samples(26), sp.samples(10))) return;""")
        normal = "            if(!gone(sp, x, v, lag.note, sp.samples(25), o.threshold)) return;"
        src = replace(src, normal, """            if((o.rapid & clarity::resolution) && clarity::sharedPeriod(sp, x, lag, v.pitch)) {
                double higher = lag.note + 12 * std::log2(3.);
                if(lag.err > .13 || higher > 90) return;
                Strike growth;
                growth.measure(*this, o.threshold);
                auto upper = growth.evaluate(*this, rnd(higher));
                auto& s = upper.g;
                if(s.hits >= 3 && s.low >= 2 && s.attacks >= 2 && upper.purity > .49 &&
                   upper.accuracy < .09 && abs(s.pitch - higher) < .28 &&
                   s.novelty > max(.09 * energy, 2 * o.threshold) &&
                   gone(sp, x, v, s.pitch, sp.samples(25), o.threshold)) {
                    s.level = s.novelty;
                    open(s, i, serial, out, Decisions::Resolution);
                }
                return;
            }
""" + normal)
        src = replace(src, "        double data[960];",
                      """        clarity::UpperFilter filter(sp, x, held[low].pitch, held[low].independent, o);
        double data[960];""")
        src = replace(src, "l += .123 * (v - l);", "l += filter.pole * (v - l);")
        src = replace(src, "recent < max(1.4 * o.threshold, .045 * energy)",
                      "recent < filter.scale * max(1.4 * o.threshold, .045 * energy)")
        recent = "        if(recent < filter.scale * max(1.4 * o.threshold, .045 * energy)) return;"
        src = replace(src, recent, recent+"""
        // A weak observation that repeats with the bass adds no new string.
        if(filter.scale < 1. && recent < max(1.4 * o.threshold, .045 * energy) &&
           mismatch(y, sp.samples(10), sp.r / hz(held[low].pitch)) < .10) return;""")
        for voice, scale in (("v", ".4"), ("h", ".45")):
            before = f"gone(sp, y, {voice}, q.note, gap, o.threshold * {scale})"
            src = replace(src, before, before[:-1]+" * filter.scale)")
    if name == "poly.hpp":
        src = replace(src, "        if(v.ensemble){projected(i,o,batch);return;}",
                      """        // The new upper can arrive in a brief bass mute. Give the
        // long window time to fill with both pitches before handing
        // the upper to the sustained projection.
        if(v.combined&&!v.ensemble&&now-v.born>=samples(52)){
            v.ensemble=true;
            v.level=v.peak=max(o.threshold,.707*stack.line(tail,hz(v.pitch)).amp());
        }
        if(v.ensemble){projected(i,o,batch);return;}""")
        src = replace(src, "            held[i].link=v.id;held[i].loss=held[i].handoff=never;",
                      """            // A new bass re-pick may already have replaced the old
            // note. The stale member of a live pair must not end or
            // adjust it on the next hop.
            if((flags&clarity::resolution)&&held[i].key==36&&
               held[i].born-v.onset()>samples(110)&&now-held[i].born<samples(88)&&
               now-retired[36]<samples(124)){
                held[i].link=0;
                continue;
            }
            held[i].link=v.id;held[i].loss=held[i].handoff=never;""")
        src = replace(src, "    void projected(int i,const Options& o,Batch& batch){",
                      """    void projected(int i,const Options& o,const Spectrum& sp,const double* x,Batch& batch){""")
        src = replace(src, "projected(i,o,batch);",
                      """projected(i,o,sp,x,batch);""")
        src = replace(src, "            adjust(v,v.pitch+clip(.24*motion,-.085,.085),batch);",
                      """            double goal=v.pitch+clip(.24*motion,-.085,.085);
            if(v.combined&&(o.rapid&clarity::lift))goal=clarity::upperCentre(*this,v,sp,x,o.threshold,goal);
            adjust(v,goal,batch);""")
        # At an ambiguous onset, prefer a second estimate to a wrong
        # pitch. A new neighbour that is still growing can also look like
        # a re-pick on the previous string.
        src = replace(src, "            bool clearStrike=own>=0&&g.attacks>=5&&g.change>.75&&g.index[0]>=0&&g.growth>.5;",
                      """            bool uncertain=false;
            if((o.rapid&clarity::quiet)&&own<0&&g.hits<=3&&g.attacks<=2&&now-lastPick>samples(100)&&
               (lag.err>.25||abs(lag.note-g.pitch)>.65))
                for(auto& h:held)if(h.id&&now-h.born>=samples(92)&&!h.ensemble&&!h.fromChord)uncertain=true;
            if(uncertain&&p.hits<3)continue;
            if((o.rapid&clarity::pluck)&&own>=0&&g.growth<.47&&g.attacks<=3&&
                g.novelty<.25*energy&&abs(g.pitch-held[own].pitch)<.56&&
                (g.attacks<3||now-pick.crest>=samples(18))){
                bool other=false;
                for(auto& h:held)if(h.id&&h.id!=held[own].id&&h.born>=pick.crest-samples(7)&&
                   now-h.born<samples(38)&&!h.ensemble)other=true;
                if(other)continue;
            }
            bool clearStrike=own>=0&&g.attacks>=5&&g.change>.75&&g.index[0]>=0&&g.growth>.5;""")
        src = replace(src, "                if(now-retired[v.key]<samples(52)||now-lastPick>samples(40)||",
                      """                if((flags&clarity::resolution)&&lag.err<.19&&lag.key()!=v.key&&
                   abs(lag.note-v.pitch)>.30&&abs(lag.note-v.pitch)<1.18&&agrees<3)return;
                if(now-retired[v.key]<samples(52)||now-lastPick>samples(40)||""")
    if name == "articulate.hpp":
        # Wait out a disruptive edge with no period at the new attack.
        src = replace(src, """        bool alone = true;
        for(auto& v : held) {""",
                      """        if((o.rapid&clarity::resolution)&&!lag.p&&now==lastPick&&now-pick.crest>samples(6))return;
        bool alone = true;
        for(auto& v : held) {""")
    if name == "engine.cpp":
        src = replace(src, '#include "articulate.hpp"', '#include "clarity.hpp"')
        src = replace(src, '    Articulate poly;', '    Clarity poly;')
    if name == "api.hpp":
        src = replace(src, uid(prior.IDENTITY), uid(IDENTITY))
        src = replace(src, f"0x{prior.STATE:08x}", f"0x{STATE:08x}")
        src = replace(src, '"Articulate","Rapid (v0.3)"', '"Clarity","Articulate (v0.4)"')
    if name == "plugin.cpp":
        src = replace(src, "options.rapid=last[Algorithm]?rapidDefault:articulateDefault;",
                      "options.rapid=last[Algorithm]?articulateDefault:clarityDefault;")
    if name == "host-test.cpp":
        src = replace(src, "opts.rapid=selective?articulateDefault:rapidDefault;",
                      "opts.rapid=selective?clarityDefault:articulateDefault;")
    if name == "phase6-test.cpp":
        src = replace(src, "v0.4 identity,", "v0.5 identity,")
        src = replace(src, f"0x{prior.rapid.STATE:08x}", f"0x{prior.STATE:08x}")
        src = replace(src, uid(prior.rapid.IDENTITY), uid(prior.IDENTITY))
    if name == "CMakeLists.txt":
        src = replace(src, "PitchtoMidiEngine04 VERSION", "PitchtoMidiEngine05 VERSION")
    if name in ("api.hpp", "phase6-test.cpp", "CMakeLists.txt"):
        src = replace(src, prior.PRODUCT, PRODUCT)
        src = replace(src, prior.VERSION, VERSION)
    # Phase agreement and early chord attacks belong to Clarity.
    # The alternate tracker retains its original subtraction and scoring.
    if name == "stack.hpp":
        src = replace(src, "#include \"harmonics.hpp\"",
                      "#include \"voicing.hpp\"")
        src = replace(src, "    int fit(const PartialFrame& frame,Harmonics::Group* result){",
                      """    clarity::Rotation<keys,orders> rotation;
    int fit(const PartialFrame& frame,Harmonics::Group* result,bool guided){""")
        src = replace(src, "        bool occupied[keys]{};",
                      """        auto* past=frame.ago(2);
        guided=guided&&past&&data->end>past->end;
        if(guided)rotation.measure(*this,frame,*data,*past);
        bool occupied[keys]{};""")
        src = replace(src, """                for(int j=1;j<count[k];j++)
                    score+=std::log(1+5*(j+1)*atoms[k][j].read(rest).amp());""",
                      """                if(guided)score*=rotation.weights[k][0];
                for(int j=1;j<count[k];j++){
                    double gain=std::log(1+5*(j+1)*atoms[k][j].read(rest).amp());
                    score+=guided?gain*rotation.weights[k][j]:gain;
                }""")
        src = replace(src, "part.remove(rest,z*min(1.,level/max(1.e-12,a*(j+1))));",
                      "part.remove(rest,z*min(1.,(guided?0.92:1.)*level/max(1.e-12,a*(j+1))));")
        src = replace(src, "                score*=std::sqrt(std::sqrt(root))/count[k];",
                      """                double factor=std::sqrt(std::sqrt(root));
                score*=guided?factor*std::sqrt(factor)/count[k]:factor/count[k];""")
    if name == "poly.hpp":
        src = replace(src, "        bool ensemble=false,fromChord=false,independent=false,combined=false;",
                      "        bool ensemble=false,fromChord=false,independent=false,combined=false,preliminary=false;")
        src = replace(src, "if(h.id&&!h.combined&&!h.link&&now-h.born<=samples(44)",
                      "if(h.id&&!h.combined&&!h.preliminary&&!h.link&&now-h.born<=samples(44)")
        src = replace(src, "            auto& root=tail.lines[g.index[0]];",
                      """            if((o.rapid&clarity::quiet)&&now-sounding<=samples(112)&&now-cluster<samples(86)&&
               lag.err>.16&&g.hits<7)continue;
            auto& root=tail.lines[g.index[0]];""")
        src = replace(src, "            int reason=gate(g,own,o);",
                      """            int reason=gate(g,own,o);
            if(!reason&&own<0&&(o.rapid&clarity::quiet)&&now-sounding<samples(60)&&
               now-cluster<samples(84)&&lag.err>.28&&g.hits<min(8,int(4200./hz(g.key))))
                for(auto& v:held)if(v.id&&v.preliminary)reason=31;""")
        src = replace(src, "int number=stack.fit(tail,roots);",
                      "int number=stack.fit(tail,roots,o.rapid&clarity::quiet);")
        src = replace(src, "            if(owner(g)>=0||g.level<2*o.threshold||now-retired[g.key]<samples(56))continue;",
                      """            int active=owner(g);
            if(active>=0&&(o.rapid&clarity::quiet)){
                auto& v=held[active];
                if(!v.ensemble&&!v.link&&v.born>=sounding&&v.key==g.key&&g.hits>=5&&
                   g.level>=2*o.threshold&&abs(v.pitch-g.key)<.48){
                    v.ensemble=v.fromChord=true;
                    v.peak=v.level=g.level;
                    v.loss=v.at=never;
                }
            }
            if(active>=0||g.level<2*o.threshold||now-retired[g.key]<samples(56))continue;""")
        src = replace(src, "            if(!reason&&own>=0&&(o.rapid&clarity::pluck)&&clarity::unbroken",
                      """            if(!reason&&own>=0&&(o.rapid&clarity::quiet)&&clarity::beating(*this,own,g,sp,x,o.threshold))reason=32;
            if(!reason&&own>=0&&(o.rapid&clarity::pluck)&&clarity::unbroken""")
    # Attach extra history to a slot so a replacement or reset clears it.
    if name == "poly.hpp":
        src = replace(src, "    struct Held {",
                      "    struct Held : clarity::ChordMember {")
        src = replace(src, "            int reason=gate(g,own,o);",
                      """            int reason=gate(g,own,o);
            if(!reason&&own>=0&&held[own].underlaid)reason=clarity::sharedAttack(*this,own,g);""")
        src = replace(src, "            if(clearStrike||p.hits>=(g.key<47||(g.key>=68&&own<0)?3:2)){",
                      """            if((o.rapid&clarity::quiet)&&own<0&&clarity::simultaneousRoots(*this,g))clearStrike=true;
            if(clearStrike||p.hits>=(g.key<47||(g.key>=68&&own<0)?3:2)){""")
        src = replace(src, "    int samples(int ms)const{return rnd(ms*.001*rate);}",
                      """    int samples(int ms)const{return rnd(ms*.001*rate);}
    bool crowdedBass() const {
        // The special path is for a simultaneous ambiguity at both
        // of the first two overtones of C2. Elsewhere retain the
        // ordinary transient and multi-pitch decisions.
        bool second=false,third=false;
        for(auto& h:held)if(h.id&&!h.link&&now-h.born>=samples(148)){
            double k=hz(h.centre)/hz(36);
            second|=abs(k-2)<.06;
            third|=abs(k-3)<.09;
        }
        return second&&third;
    }
""")
    if name == "articulate.hpp":
        src = replace(src, "            if(!changed && p.hits < 3) continue;",
                      """            if(!changed && p.hits < 3) continue;
            if((o.rapid & clarity::resolution) && active>=3 && own<0 && p.hits<4 &&
               lag.err<.24 && abs(lag.note-36)<.5 && g.key>=46 && g.key<=57 && crowdedBass()) continue;""")
    return src


def stage(build):
    if not re.fullmatch(r"v05-[A-Za-z0-9-]+", build):
        raise ValueError("Use a private v05- build name")
    dest = OUT/build/"src"
    if not dest.resolve().is_relative_to(OUT.resolve()):
        raise ValueError("Unexpected build directory")
    dest.mkdir(parents=True, exist_ok=True)
    files = [*sorted(BASE.glob("*.hpp")), BASE/"CMakeLists.txt",
             *(BASE/(f+".cpp") for f in ("engine","replay","hold-test","context-test","plugin",
                 "host-test","receiver","event-test","phase6-test","callback-test")),
             *sorted((BASE/"v03").glob("*.hpp")),
             *sorted((BASE/"v04").glob("*.hpp")), *sorted(HERE.glob("*.hpp"))]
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
    ap.add_argument("build",nargs="?",default="v05-native")
    stage(ap.parse_args().build)
