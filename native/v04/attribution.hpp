#pragma once
#include "harmonics.hpp"

namespace pitch {
// A new low series can be a common divisor of two sounding strings.
// Check for independent growth away from their shared spectral lines.
template <class Tracker> bool claimed(const Tracker& s, const Harmonics::Group& g) {
    // Two nearby roots may claim the same unresolved bass peak. In
    // a fresh chord defer the weaker one when the common period and
    // a larger number of partials both support its neighbour.
    if(g.key <= 54 && g.hits <= 4 && g.index[0] >= 0 && s.lag.err < .24 &&
       s.now - s.cluster < s.samples(50)) {
        for(int k = 0; k < s.model.count; k++) {
            auto& h = s.model.groups[k];
            if(abs(h.key - g.key) == 1 && h.index[0] == g.index[0] && h.hits >= g.hits + 2 &&
               h.score > 1.16 * g.score && abs(h.pitch - s.lag.note - 12) < .45)
                return true;
        }
    }
    double root = hz(g.pitch);
    int recent = 0, related = 0, count = 0;
    bool retriggered = false, established = false;
    for(auto& v : s.held)
        if(v.id) {
            // A stiff bass can smear the fourth or fifth harmonic just
            // outside the matching band. Defer a weak high series for the
            // first few cycles if the whole waveform still repeats below it.
            if(v.key < 43 && s.now - v.born < s.samples(48) && s.lag.err < .16 &&
               abs(s.lag.note - v.pitch) < .36 && 2 * sq(g.level) < .14 * s.spec.total) {
                double ratio = root / hz(v.pitch);
                if(ratio > 3.6 && abs(ratio - rnd(ratio)) < .055 * ratio) return true;
            }
            count++;
            established |= s.now - v.born >= s.samples(100);
            if(s.now - v.born < s.samples(28) && v.born == s.retired[v.key] && s.lastPick <= v.born)
                retriggered = true;
            if(s.now - v.born < s.samples(40)) recent++;
            related += Harmonics::multiple(hz(v.pitch), root);
        }
    // The long window straddles an already recognised single-note
    // restart. Defer a second opening from the same attack.
    if(count == 1 && retriggered) return true;
    if((!established && count >= 3) || !related || (!recent && related < 2)) return false;
    double power = 0;
    int unique = 0;
    for(int j = 0; j < Harmonics::H; j++)
        if(g.index[j] >= 0) {
            auto& line = s.spec.lines[g.index[j]];
            bool used = false;
            for(auto& v : s.held)
                if(v.id) {
                    double f = hz(v.pitch);
                    used |= abs(line.f - rnd(line.f / f) * f) < max(14., .027 * line.f);
                }
            if(used || !line.fresh()) continue;
            double rise = max(0., line.amp - line.old);
            power += sq(rise);
            unique += rise > .15 * g.novelty;
        }
    return related >= 2 ? unique < 2 && power < sq(.55 * g.novelty) : power < sq(.24 * g.novelty);
}
template <class Tracker> bool sharedAttack(const Tracker& s, const Harmonics::Group& g) {
    double root = hz(g.pitch);
    int related = 0;
    for(auto& v : s.held)
        if(v.id) related += Harmonics::multiple(hz(v.pitch), root);
    if(related < 2) return false;
    double independent = 0, total = 0;
    for(int h = 1; h <= 12; h++) {
        double center = h * root;
        double power = sq(g.shape[h - 1]);
        total += power;
        bool conflict = false;
        for(auto& v : s.held)
            if(v.id) {
                double f = hz(v.pitch);
                conflict |= abs(center - rnd(center / f) * f) < max(32., .027 * center);
            }
        if(!conflict) independent += power;
    }
    return independent < .28 * total;
}
// The fundamental of a long bass can remain audible when a much
// louder string captures its upper partials. Measure its own phase
// over overlapping windows, avoiding the shared partials entirely.
inline Z bassComponent(const Spectrum& sp, const double* x, int n, double omega) {
    Z y, d = unit(omega * 3), phase{1, 0};
    for(int j = 0; j < n; j++) {
        const double* here = x - 1 - 3 * j;
        double local = (here[0] + 2 * here[-1] + 3 * here[-2] + 2 * here[-3] + here[-4]) / 9;
        y = y + phase * (sp.windows[n][j] * local);
        phase = phase * d;
    }
    return y * (2. / (n - 1));
}
template <class Tracker, class Held>
bool followRoot(Tracker& s, Held& v, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    if(v.key > 42 || s.now - v.born < s.samples(240) || s.energy < o.threshold) return false;
    bool other = false;
    for(auto& h : s.held)
        if(h.id && h.id != v.id) {
            if(h.pitch < v.pitch + 5) return false;
            other = true;
        }
    bool recent = false;
    for(auto& h : s.held)
        if(h.id != v.id) recent |= s.now - (h.id ? h.born : h.last) < s.samples(160);
    if(!recent || (!other && s.energy < 1.4 * v.level && (s.lag.err > .32 || s.lag.note < v.pitch + 5)))
        return false;
    int n = sp.samples(80) / 3, delay = sp.samples(22);
    double w = tau * hz(v.pitch) / sp.r;
    auto a = bassComponent(sp, x, n, w);
    auto b = bassComponent(sp, x - delay, n, w);
    double level = .707 * a.amp();
    if(level < max(o.threshold * .7, v.peak * .09) || level < .32 * b.amp()) return false;
    double delta = wrap((a * b.conj()).phase() - w * delay);
    double shift = 12 * std::log2(clip(1 + delta / (delay * w), .88, 1.12));
    // Do not let a brief phase disturbance send a strong neighbouring
    // partial straight into the pitch estimate.
    if(abs(shift) > 1.55) return false;
    v.loss = never;
    v.level += .08 * (level - v.level);
    v.peak = max(v.level, .986 * v.peak);
    s.adjust(v, v.pitch + clip(.08 * shift, -.035, .035), out);
    return true;
}
// A third pitch during a ringing pair can make the waveform path
// restart an existing member even though that string was never picked.
template <class Tracker, class Held>
bool pairReset(const Tracker& s, const Held& h, const Voice& v, const Voice& other) {
    if(h.key >= 43 && s.now - h.born > s.samples(104) && s.now - s.lastPick > s.samples(96) &&
       s.energy < .56 * h.level && s.pick.depth < 5 && abs(v.pitch - h.pitch) < .22 &&
       abs(s.lag.note - h.pitch) < .24 && s.lag.err < .18)
        return true;
    if(v.predicted || h.key < 43 || s.now - h.born < s.samples(110)) return false;
    if(v.pitch - other.pitch < 3 || Harmonics::multiple(hz(v.pitch), hz(other.pitch))) return false;
    // A new residual attack can interrupt a stable pair without a
    // new common period. The lower string is still in its own cycle.
    if(other.pitch < 43 && s.now - other.onset() > s.samples(150) &&
       s.now - s.pick.crest < s.samples(18) && s.pick.depth >= 2.5 && s.lag.err > .9)
        return false;
    if(s.pick.depth < 4 && s.now - s.lastPick > s.samples(50)) return true;
    return abs(s.lag.note - h.pitch) > 2 && s.lag.err < .7 && s.pick.change >= 5;
}
// A falling upper note can touch the next fret before the next
// attack. Compare the weak proposed start to the one sounding voice.
template <class Tracker> bool trailingContact(const Tracker& s, const Harmonics::Group& g) {
    if(s.now - s.lastPick < s.samples(90) || s.now - s.pick.crest < s.samples(13)) return false;
    int live = 0;
    bool near = false;
    for(auto& v : s.held)
        if(v.id) {
            ++live;
            double diff = abs(g.pitch - v.key);
            near = diff > .6 && diff < 3.2 && s.now - v.born >= s.samples(95) && !v.link && !v.ensemble &&
                   v.handoff == never && s.energy < .43 * v.peak && g.novelty < .45 * v.peak;
        }
    return live == 1 && near;
}
} // namespace pitch
