#pragma once
#include "strike.hpp"
#include "bass-period.hpp"

namespace pitch::clarity {
// A quiet pluck can repeat at the correct period without much of a
// reduction in RMS error. Four nearby estimates are a useful test if
// the previous note independently fails its own continuation check.
template <class Tracker> bool lockedChange(const Tracker& s, double distance) {
    const auto& q = s.lag;
    return q.key() >= 44 && q.key() <= 58 && distance >= 2.5 && q.err < .285 && s.pick.depth > 3.45 &&
           s.votes(q.note, .38, .16) >= 4 && abs(q.note - q.key()) < .31;
}

// A much louder attack can mask the old note in both the raw spectrum
// and a period estimate. Cancel that new pitch at both ends, then count
// coherent energy on separate harmonics of the old note. Only shorten
// a recent two-note switch. Established strings have their own release.
template <class Tracker, class Held>
bool maskedStop(const Tracker& s,
                const Held& prior,
                const Held& cur,
                const Spectrum& sp,
                const double* x,
                int gap,
                double floor) {
    if(prior.independent || prior.fromChord || cur.fromChord || s.now - prior.born >= s.samples(128) ||
       s.now - cur.born < s.samples(12) || s.lag.err >= .12 || abs(s.lag.note - cur.pitch) >= .36 ||
       abs(prior.pitch - prior.key) >= .56 || abs(prior.pitch - cur.pitch) <= 2.5 ||
       s.energy <= 2.2 * prior.peak || s.mismatch(x, sp.samples(9), sp.r / hz(prior.pitch)) <= .59)
        return false;
    double f = hz(s.lag.note), root = hz(prior.centre), delay = sp.r / f;
    int n = sp.samples(20);
    double before[256], after[256];
    if(n > 256) return false;
    for(int j = -n; j < 0; ++j) {
        before[n + j] = x[j - gap] - linear(x, j - gap - delay);
        after[n + j] = x[j] - linear(x, j - delay);
    }
    double kept = 0, power = 0, recentPower = 0;
    int count = 0;
    for(int h = 1; h <= 7; h++) {
        double freq = h * root;
        if(abs(freq - rnd(freq / f) * f) < .14 * f) continue;
        double w = tau * freq / sp.r;
        auto a = sp.project(before + n, n, w) * unit(w * gap);
        if(a.amp() < max(1.5 * floor, .085 * prior.peak) * (n - 1)) continue;
        auto b = sp.project(after + n, n, w);
        power += a.power();
        recentPower += b.power();
        kept += min(a.power(), max(0., a.dot(b)));
        ++count;
    }
    return count >= 3 && recentPower < .80 * power && kept < .33 * power;
}

// Near an integer number of periods, a new pick can be aligned almost
// exactly with the ongoing wave. Require a real earlier disturbance,
// subsequent recovery in the same register and a changed harmonic series.
template <class Tracker>
void alignedPick(Tracker& s, const Spectrum& sp, const double* x, double floor, Batch& out, int& serial) {
    const auto& q = s.lag;
    if(s.pick.depth < 3.6 || s.pick.change <= 2.35 || s.now - s.pick.crest < s.samples(4) ||
       s.now - s.lastPick < s.samples(8) || s.now - s.lastPick > s.samples(20) || q.err >= .18 ||
       s.pick.valid < 25 || q.key() < 44 || q.key() > 65 || abs(q.note - q.key()) >= .35 ||
       s.votes(q.note, .32, .25) < 3)
        return;
    int i = s.one();
    if(i < 0) return;
    auto& v = s.held[i];
    if(v.link || v.ensemble || v.fromChord || v.handoff != never || v.independent || v.key != q.key() ||
       abs(v.pitch - q.note) >= .32 || s.now - v.born < s.samples(48) || s.now - v.born > s.samples(128) ||
       s.energy <= max(.6 * v.peak, 5 * floor) ||
       s.mismatch(x - sp.samples(8), sp.samples(7), sp.r / hz(q.note)) <= .20)
        return;
    Strike change;
    change.change(s, floor);
    double margin = 0;
    auto f = change.best(s, margin);
    auto& g = f.g;
    if(g.key != v.key || g.hits < 6 || g.attacks < 4 || g.low < 2 || g.novelty <= .40 * s.energy ||
       f.purity <= .7 || f.accuracy >= .25 || margin <= 1.1 || abs(g.pitch - q.note) >= .32)
        return;
    g.level = s.energy;
    g.pitch = .5 * (v.pitch + q.note);
    s.open(g, i, serial, out, Decisions::Pluck);
}

// Distinguish a strong downward move from a soft bend on the old note.
// For a new lower octave, do not take over the existing upper ID. A
// neighbouring fret needs a clean replacement period and a larger attack.
template <class Tracker>
void descendingAttack(
    Tracker& s, const Spectrum& sp, const double* x, double floor, Batch& out, int& serial) {
    const auto& q = s.lag;
    if(q.key() < 43 || q.key() > 56 || q.err >= .27 || abs(q.note - q.key()) >= .35 ||
       s.pick.depth <= 6.5 || s.now - s.pick.crest < s.samples(4) ||
       s.now - s.pick.crest >= s.samples(22) || s.now - s.lastPick >= s.samples(24) ||
       s.energy < 6. * floor || s.now - s.verified <= s.samples(130) || s.votes(q.note, .30, .28) < 2)
        return;
    int i = s.one();
    if(i < 0) return;
    auto& v = s.held[i];
    int span = v.key - q.key();
    if(v.ensemble || v.fromChord || v.link || v.handoff != never || s.now - v.born < s.samples(130) ||
       (span != 1 && span != 12) || s.now - s.retired[q.key()] <= s.samples(64) ||
       abs(v.pitch - v.key) >= .85)
        return;
    auto wave = cycle(x, q.p);
    auto [level, base, odd, other, n] = low_string::Orders(sp, wave, .07);
    if(base <= .19 * level || n < 7 || min(odd, other) <= sq(.72 * level) ||
       sp.bin(wave, 3).amp() <= .50 * level || s.mismatch(x, sp.samples(10), q.p) >= .26 ||
       s.mismatch(x, sp.samples(10), .5 * q.p) <= .83)
        return;
    bool octave = span == 12 && abs(v.pitch - q.note) > 10.5 &&
                  s.mismatch(x, sp.samples(10), sp.r / hz(v.pitch)) > .72;
    bool step = span == 1 && v.key - v.pitch < .43 && v.pitch - q.note > .42 && q.err < .13 &&
                level > 1.42 * v.level && s.pick.depth > 8 &&
                s.mismatch(x - sp.samples(29), sp.samples(10), q.p) > .28;
    if(!octave && !step) return;
    Harmonics::Group g;
    g.pitch = q.note;
    g.key = q.key();
    g.level = level;
    g.hits = n;
    s.open(g, step ? i : -1, serial, out, Decisions::Resolution);
}
} // namespace pitch::clarity
