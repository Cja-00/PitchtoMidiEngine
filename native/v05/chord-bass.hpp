#pragma once
#include "transitions.hpp"

namespace pitch {
// Extra mixed-DI checks for the lowest open string under an established
// chord. Pitch, onset and damping tests operate on already available
// samples from the one mixed input.
struct ChordBass : Transitions {
    Confirmation below{};
    void reset() {
        Transitions::reset();
        below = {};
    }

    // The next phrase can begin while every previous voice is active.
    // Confirm an independent period with a growing harmonic group.
    void arriving(const Options& o, Batch& out, int& serial) {
        if(turn % 2 || lag.err > .42 || lag.note < 39 || lag.note > 73 || energy < 4 * o.threshold ||
           spec.flux < .068)
            return;
        int count = 0;
        for(auto& v : held)
            if(v.id) {
                if(now - v.born < samples(74) || abs(lag.note - v.pitch) < 1.22 || v.link) return;
                if(v.foundation || v.underlaid) count++;
            }
        if(count < 3) return;
        int hits = 0;
        for(auto& p : recent)
            if(abs(p.note - lag.note) < .54 && p.err < .46) hits++;
        if(hits < (lag.note < 43.5 ? 4 : 2)) return;
        Group best;
        for(int key = lag.key() - 1; key <= lag.key() + 1; ++key) {
            auto g = model.propose(spec, key, max(.18 * o.threshold, .022 * spec.top));
            if(!g.valid || g.hits < 3 || g.index[0] < 0 || g.low < 2 || g.change < .72 || g.growth < .44 ||
               g.fresh < 1 || abs(g.pitch - lag.note) > .69 || g.novelty < 3.7 * o.threshold ||
               sq(g.level) < .145 * spec.total || owner(g) >= 0 || now - retired[key] < samples(55))
                continue;
            if(g.score > best.score) best = g;
        }
        if(!best.valid) return;
        best.level = best.novelty;
        open(best, -1, serial, out, Decisions::Resolution);
    }

    // One very clear period, or a common period with two new voices,
    // can explain the remaining energy after a whole chord ends.
    void yielding(const Options& o, Batch& out) {
        if(lag.err > .085 || lag.note < 39 || energy < o.threshold) return;
        int count = 0;
        for(auto& v : held)
            if(v.id && (v.underlaid || v.foundation)) count++;
        if(!count) return;
        int hits = 0;
        double best = 1;
        for(auto& p : recent)
            if(p.err < .12 && abs(p.note - lag.note) < .62) {
                hits++;
                best = min(best, p.err);
            }
        if(hits < 4 || best > .038) {
            int others = 0;
            for(auto& v : held)
                if(v.id && !v.underlaid && !v.foundation && now - v.born < samples(260)) others++;
            if(others < 2 || hits < 4 || best > .068) return;
        }
        // If only the bass ended, the remaining chord itself may now
        // have an excellent common period. Keep its existing voices.
        bool fresh = now - lastPick < samples(126) || pick.depth > 3.4;
        for(auto& u : held)
            if(u.id && !u.underlaid && !u.foundation && now - u.born < samples(238)) fresh = true;
        for(int i = 0; i < 6; i++) {
            auto& v = held[i];
            if(v.id && ((fresh && v.underlaid) || v.foundation) && abs(v.pitch - lag.note) > 1.4)
                close(i, out, Decisions::Decay);
        }
    }

    // C2 (36, 65.41 Hz) under C3 (48) and G3 (55) shares its second
    // and third partials with the chord. Check the eleventh separately,
    // compare the root against the next string and keep a two-hop vote.
    void belowChord(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        arriving(o, out, serial);
        yielding(o, out);
        int count = 0, lo = -1;
        for(int i = 0; i < 6; ++i)
            if(held[i].id) {
                auto& v = held[i];
                if(v.key == 36)
                    lo = i;
                else if(v.key < 46 || now - v.born < samples(116))
                    return;
                else
                    count++;
            }
        bool repeat = lo >= 0 || now - retired[36] < samples(46);
        if((lo < 0 || !held[lo].foundation) && !crowdedBass()) return;
        if(count < 3 || energy < 2 * o.threshold || (lo >= 0 && now - held[lo].born < samples(37))) return;
        int n = sp.samples(36) / 3, d = sp.samples(8), prior = sp.samples(40);
        double w = tau * hz(36) / sp.r;
        auto line = [&](int k, int gap) { return bassComponent(sp, x - gap, n, w * k); };
        auto z = line(11, 0);
        if(z.amp() < max(.68 * o.threshold, .011 * energy)) return;
        auto p = line(11, d);
        if(p.amp() < .21 * z.amp()) return;
        double offset = wrap((z * p.conj()).phase() - 11 * w * d) / (11 * w * d);
        if(abs(offset) > .038) return;
        double old = line(11, prior).amp();
        if(!repeat && old > .58 * z.amp()) return;
        double level = line(1, 0).amp();
        if(level < max(.65 * o.threshold, .017 * energy)) return;
        if(!repeat && line(1, prior).amp() > .72 * level) return;
        // A fresh thirteenth partial can distinguish another pluck
        // during the release dip from the start of a different string.
        bool overtone =
            repeat && line(13, 0).amp() > .80 * z.amp() && line(13, 0).amp() > 1.8 * line(13, prior).amp();
        if(!repeat || (lo < 0 && !overtone)) {
            auto a = line(1, 0), b = line(1, d);
            double phase = wrap((a * b.conj()).phase() - w * d) / (w * d);
            if(((phase > .125 || phase < -.23) && z.amp() < .31 * level) || b.amp() < .13 * level ||
               abs(offset) > .026)
                return;
            double third = line(3, 0).amp() - line(3, prior).amp();
            if(third > 3.65 * level) return;
            bool agrees = lag.err < .43 && abs(lag.note - 36) < .39;
            int size2 = sp.samples(52) / 3;
            double u = bassComponent(sp, x, size2, w).amp();
            double rival = bassComponent(sp, x, size2, 1.36 * w).amp();
            if(u < .30 * o.threshold || u > 1.65 * level || rival > 2.2 * u) return;
            bool other = lag.err < .44 && lag.note >= 38 && lag.note < 49;
            if(other && (rival > 1.16 * u || (abs(lag.note - 43) < .82 && third > 1.85 * level))) return;
            if(!agrees) {
                if(rival > 1.09 * u) {
                    auto a = x - sp.samples(18);
                    double earlier = bassComponent(sp, a, size2, w).amp();
                    if(earlier < .62 * o.threshold ||
                       bassComponent(sp, a, size2, 1.36 * w).amp() > .9 * earlier)
                        return;
                }
                if(lag.err > .39 && line(13, 0).amp() > .60 * z.amp()) return;
            }
            int size = sp.samples(16);
            double prev = rms(x - sp.samples(42), size), value = rms(x - size, size);
            if(level < .13 * prev && (value < .76 * prev || (phase > .18 && offset < -.009))) return;
        }
        if(repeat) {
            if(lag.err < .12 && lag.note >= 39 && lag.note < 49) return;
            if((lo >= 0 || !overtone) && lag.err < .40 && lag.note > 41 && now - lastPick < samples(54))
                return;
            int before = sp.samples(22), full = sp.samples(52);
            double middle = line(11, before).amp();
            double base = line(11, full).amp();
            double amp = line(1, before).amp(), prev = line(1, full).amp();
            if(middle > .73 * z.amp() || amp > .68 * prev) return;
            if(middle > .83 * base || (amp > .8 * level && z.amp() < 2. * middle)) {
                double pulse = line(13, before).amp();
                if(middle > 1.03 * base || pulse < max(1.15 * o.threshold, 2.5 * line(13, full).amp()))
                    return;
            }
        }
        below.hits = now - below.at <= samples(4) ? min(below.hits + 1, 8) : 1;
        below.at = now;
        if(below.hits < 2) return;
        Group g;
        g.key = 36;
        g.pitch = 36 + clip(6 * offset, -.14, .24);
        g.level = std::sqrt(.5 * (sq(level) + 6 * z.power()));
        g.hits = 2;
        g.change = offset;
        int voice = open(g, lo, serial, out, Decisions::LowAttack);
        if(voice < 0) return;
        held[voice].foundation = true;
        held[voice].lowPeak = level;
        held[voice].linePeak = z.amp();
        rememberChord(sp, x, o, out);
    }

    // Find a reference outside the new harmonic series. Preserve the
    // pre-attack contribution of each older string for its own release.
    void rememberChord(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        double anchor = 0, ref = 0;
        for(auto& v : held)
            if(v.id && v.key >= 46 && !v.link && !v.underlaid) {
                if(abs(v.pitch - v.centre) > .20 && abs(v.centre - v.key) < .30) {
                    int age = sp.samples(68), gap = sp.samples(14), length = sp.samples(56) / 3;
                    double w = tau * hz(v.centre) / sp.r;
                    auto a = bassComponent(sp, x - age, length, w);
                    auto b = bassComponent(sp, x - age - gap, length, w);
                    double change = wrap((a * b.conj()).phase() - gap * w) / (gap * w);
                    if(min(a.amp(), b.amp()) > o.threshold && abs(change) < .014) adjust(v, v.centre, out);
                }
                double f = hz(v.pitch);
                for(int h = 1; h <= 3 && h * f < 1490; ++h) {
                    double a = h * f;
                    if(abs(a - hz(36) * rnd(a / hz(36))) < 23.) continue;
                    auto old = bassComponent(sp, x - sp.samples(69), sp.samples(64) / 3, tau * a / sp.r);
                    if(old.amp() > ref) {
                        ref = old.amp();
                        anchor = a;
                    }
                }
            }
        for(auto& v : held)
            if(v.id && v.key >= 46 && !v.link && !v.underlaid) {
                double a = .707 * stack.line(tail, hz(v.pitch)).amp();
                v.ensemble = true;
                v.peak = v.level = a;
                v.loss = v.at = never;
                if(ref < 1.7 * o.threshold) continue;
                v.underlaid = true;
                v.home = v.pitch;
                v.anchor = anchor;
                v.ref = ref;
                v.original =
                    bassComponent(sp, x - sp.samples(69), sp.samples(48) / 3, tau * hz(v.pitch) / sp.r)
                        .amp();
            }
    }
};
} // namespace pitch
