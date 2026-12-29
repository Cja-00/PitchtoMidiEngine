#pragma once
#include "attribution.hpp"

namespace pitch::clarity {
// A two-voice fit is allowed to change its interpretation without
// replacing the public ID of a continuously ringing bass. Require
// comparable levels and consistent phase speeds in three trailing
// observations. A fresh attack or moving fundamental invalidates this
// check. The oldest input is under 139 ms at either supported rate.
template <class Tracker, class Held>
double steadyBass(const Tracker& s, const Held& h, const Spectrum& sp, const double* x, double floor) {
    if((h.key >= 43 && !h.independent) || abs(h.pitch - h.key) > 1.25 || s.now - h.born < s.samples(300))
        return 0;
    int n = sp.samples(42) / 3, delay = sp.samples(48);
    double w = tau * hz(h.key) / sp.r;
    auto a = bassComponent(sp, x, n, w);
    double level = .707 * a.amp();
    if(level < max(1.25 * floor, .30 * h.level) || level < .10 * s.energy) return 0;
    auto b = bassComponent(sp, x - delay, n, w);
    if(a.amp() < .75 * b.amp() || a.amp() > 1.23 * b.amp()) return 0;
    double phase = wrap((a * b.conj()).phase() - w * delay);
    if(abs(phase) >= .024 * w * delay) return 0;
    auto c = bassComponent(sp, x - 2 * delay, n, w);
    if(c.amp() < .74 * b.amp() || c.amp() > 1.36 * b.amp()) return 0;
    double acceleration = (a * b.conj() * b.conj() * c).phase();
    if(abs(acceleration) > .009 * w * delay) return 0;
    return h.key + 12 * std::log2(1 + phase / (w * delay));
}

// A near-fifth can repeat at half the lower voice's frequency.
// Look for evidence outside the two upper series before allowing
// a downward jump to this common period. Only short, single-voice
// changes reach this check. The regular pair and chord fits stay live.
inline bool sharedPeriod(const Spectrum& sp, const double* x, const Pitch& p, double old) {
    if(p.p <= 0 || p.key() < 40 || abs(old - p.note - 12) > 1.55) return false;
    auto wave = cycle(x, p.p);
    double power = sq(rms(wave.data(), 128)), independent = 0;
    for(int h : {1, 5, 7, 11, 13}) independent += sp.bin(wave, h).power();
    return independent < .035 * power && sp.bin(wave, 2).power() > .06 * power &&
           sp.bin(wave, 3).power() > .035 * power;
}

// A loud note ending during a rapid change can hide the new root
// in the difference of the two magnitudes. Its phase still changes.
// Require agreement with the period and the growing upper series.
template <class State, class Fit>
bool afterStop(const State& s, const Fit& fit, double margin, const Fit& phase) {
    auto& g = fit.g;
    return s.now - s.stopped < s.samples(36) && s.pick.depth >= 3.5 && s.lag.err < .22 &&
           abs(s.lag.note - g.pitch) < .32 && g.novelty > .24 * s.energy && fit.accuracy < .085 &&
           fit.purity > .82 && margin > 2 && g.hits >= 4 && g.attacks >= 3 && phase.g.key == g.key &&
           phase.g.hits >= 6 && phase.g.root > .09 * s.energy && phase.purity > .78 &&
           phase.accuracy < .19 && abs(phase.g.pitch - g.pitch) < .25;
}

// The short-spectrum fit can arrive well after a descending fret
// contact. Leave fresh attacks, established polyphony, pairs and
// renewed energy to the original decision.
template <class Tracker>
bool fadingContact(const Tracker& s, const Spectrum& sp, const double* x, const Harmonics::Group& g) {
    if(s.now - s.lastPick <= s.samples(90) || s.now - s.pick.crest < s.samples(14) ||
       s.pick.change >= .35 * s.pick.depth)
        return false;
    int active = 0;
    for(auto& v : s.held)
        if(v.id) {
            if(v.link || v.ensemble || v.handoff != never || ++active > 1) return false;
        }
    double before = rms(x - sp.samples(58), sp.samples(20));
    if(s.energy >= .84 * before && (s.pick.change >= 1.5 || g.novelty >= .44 * s.energy)) return false;
    double last = before;
    for(int k = 28; k >= 0; k -= 4) {
        double recent = rms(x - sp.samples(8 + k), sp.samples(8));
        if(recent > 1.24 * last && recent > .53 * before) return false;
        last = min(last, recent);
    }
    return true;
}

// Use the quieter sustain floor only for an already stable member of
// a ringing group. Leave the onset threshold and the loss-of-energy
// test intact. A single pitched residue gets no extra grace.
template <class Tracker, class Held> double chordFloor(const Tracker& s, const Held& h, const Options& o) {
    if(!(o.rapid & decay) || s.now - h.born < s.samples(320) || abs(h.pitch - h.key) >= .55 ||
       s.energy <= o.threshold)
        return o.threshold;
    int partners = 0;
    for(auto& v : s.held)
        if(v.id && v.id != h.id && s.now - v.born >= s.samples(300)) ++partners;
    return partners >= 2 ? .4 * o.threshold : o.threshold;
}

// Only the auxiliary high-pass observation over an established bass
// uses this correction. A strong treble attack keeps the original four
// poles. When the root dominates, suppress more bass and lower the
// observation's energy floor in the same proportion on entry and exit.
struct UpperFilter {
    double pole = .123, scale = 1.;
    UpperFilter(const Spectrum& sp, const double* x, double pitch, bool independent, const Options& o) {
        if(!(o.rapid & filter)) return;
        // The higher root and its second partial need more attenuation
        // than an open C2. Use this only after establishing a sole root.
        if(independent) {
            pole = .262;
            scale = .30;
            return;
        }
        double w = tau * hz(pitch) / sp.r;
        double root = .707 * bassComponent(sp, x, sp.samples(74) / 3, w).amp();
        int n = sp.samples(12);
        double slopes = 0;
        for(int j = 1; j <= n; ++j) slopes += sq(x[-j] - x[-j - 1]);
        double balance = std::sqrt(slopes / n) / max(o.threshold, root);
        double strength = clip((.54 - balance) / .26, 0., 1.);
        pole += strength * .11;
        scale -= strength * .65;
    }
};

// Compare the most recent period with the strongest six milliseconds
// of the pick transient. The pick history is fixed at 32 frames and
// the scan is limited to the first 49 ms after an attack.
template <class Tracker>
bool shortContact(const Tracker& s, const Spectrum& sp, const double* x, double pitch) {
    Tick age = s.now - s.lastPick;
    if(age < s.samples(10) || age > s.samples(49) || s.now - s.pick.crest < s.samples(7)) return false;
    for(auto& h : s.held)
        if(h.id || s.now - h.last < s.samples(50)) return false;
    double depth = s.pick.depth;
    if(depth < 10) {
        for(int i = 16; i < s.pick.valid; i++) {
            auto& frame = s.pick.history[(s.pick.pos - i) & 31];
            if(s.now - frame.at <= age + s.samples(6)) depth = max(depth, frame.flux);
        }
        if(depth < 10) return false;
    }
    int len = sp.samples(6), hop = sp.samples(2);
    double strong = 0;
    for(int j = hop; j <= age / 4; j += hop) strong = max(strong, rms(x - j - len, len));
    double tail = rms(x - len, len);
    int full = max(len, rnd(sp.r / hz(pitch)));
    return tail < .47 * strong && rms(x - full, full) < .65 * strong;
}

// Isolated decaying clicks and scraps of the previous sustained
// partial series sometimes pass the ordinary harmonic-entry test.
template <class Tracker>
bool isolatedContact(const Tracker& s, const Spectrum& sp, const double* x, const Harmonics::Group& g) {
    for(auto& h : s.held)
        if(h.id) return false;
    if((g.hits < 6 || g.attacks < 3) && shortContact(s, sp, x, g.pitch)) return true;
    if(s.lag.err > .42 && g.hits <= 4 && g.attacks < 2 && abs(g.pitch - g.key) > .31) return true;
    if(s.now - s.lastPick > s.samples(92) && s.now - s.sounding > s.samples(172) &&
       s.pick.change < .36 * s.pick.depth && s.pick.depth < 6) {
        double w = tau * hz(g.pitch) / sp.r;
        int n = sp.samples(29);
        auto a = sp.project(x, n, w), b = sp.project(x - sp.samples(30), n, w);
        if(a.amp() < 1.85 * b.amp() && abs(s.lag.note - g.pitch) < .4 && s.agrees > 7) return true;
    }
    if(s.now - s.pick.crest < s.samples(18) || s.pick.change > .14 * s.pick.depth ||
       abs(s.lag.note - g.pitch) < .65)
        return false;
    int n = sp.samples(8);
    double a = rms(x - n, n), b = rms(x - 2 * n, n), c = rms(x - 3 * n, n);
    return s.energy < .29 * c && a < .85 * b && b < .85 * c;
}
} // namespace pitch::clarity
