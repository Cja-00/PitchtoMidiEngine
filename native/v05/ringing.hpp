#pragma once
#include "clarity-evidence.hpp"

namespace pitch::clarity {
// A re-pick on an upper string can inject a transient into the lower
// string's spectrum fit. A stable component of the latter, measured on
// both sides of an earlier observation, still belongs to the same ID.
// These three windows are wholly behind the current sample.
template <class Tracker, class Held>
bool continuing(const Tracker& s, const Held& v, const Spectrum& sp, const double* x, const Options& o) {
    if(!v.independent || s.now - v.higher > s.samples(270) || abs(v.pitch - v.key) > 2.4) return false;
    int n = sp.samples(78) / 3, d = sp.samples(36);
    for(int h = 1; h <= 4; h++) {
        double w = tau * hz(v.pitch) * h / sp.r;
        auto a = bassComponent(sp, x, n, w);
        if(a.amp() < max(1.5 * o.threshold, .1 * v.level)) continue;
        auto b = bassComponent(sp, x - d, n, w);
        if(a.amp() < .43 * b.amp() || a.amp() > 1.61 * b.amp()) continue;
        auto c = bassComponent(sp, x - d * 2, n, w);
        if(c.amp() < .43 * b.amp() || c.amp() > 1.9 * b.amp()) continue;
        double u = wrap((a * b.conj()).phase() - w * d) / (w * d);
        double y = wrap((b * c.conj()).phase() - w * d) / (w * d);
        if(abs(u) < .022 && abs(y) < .024 && abs(u - y) < .008) return true;
    }
    return false;
}

// A strong moving neighbour biases a peak centroid. Use angular velocity
// on the existing, independent lower voice instead. A higher partial
// borrowed from another active note gets no vote.
template <class Tracker>
bool traceLower(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    auto& h = s.held[i];
    if(!h.independent || s.now - h.higher > s.samples(270) || s.energy < o.threshold) return false;
    int n = sp.samples(74) / 3, d = sp.samples(20), votes = 0;
    double mass = 0, value = 0, amp = 0, base = hz(h.pitch);
    bool root = false;
    for(int k = 1; k <= 6 && base * k < 1500; k++) {
        double w = tau * k * base / sp.r;
        if(k > 1 && s.shared(i, base * k)) continue;
        auto a = bassComponent(sp, x, n, w);
        if(a.amp() < max(o.threshold * .74, h.level * .045)) continue;
        auto b = bassComponent(sp, x - d, n, w);
        if(a.amp() < .55 * b.amp() || a.amp() > 1.7 * b.amp()) continue;
        auto c = bassComponent(sp, x - 2 * d, n, w);
        if(c.amp() < .52 * b.amp() || c.amp() > 1.84 * b.amp()) continue;
        double u = wrap((a * b.conj()).phase() - w * d) / (w * d);
        double y = wrap((b * c.conj()).phase() - w * d) / (w * d);
        if(abs(u) > .027 || abs(y) > .034 || abs(u - y) > .012) continue;
        double weight =
            (k == 1 ? 1.35 : 1.) * min(a.amp(), max(h.level, 4 * o.threshold)) / (1 + 90 * abs(u - y));
        ++votes;
        root |= k == 1;
        amp += a.power();
        mass += weight;
        value += weight * (u + .3 * (u - y));
    }
    // The fundamental can approach a natural beat null. Test the
    // second partial with two phase-aligned windows only after the
    // normal evidence weakens. Preserve the ID without steering the
    // bend from a single partial. Oldest input <146 ms (2,048 samples
    // available at 11,025 or 12,000 Hz).
    if(!votes || (!root && votes < 2)) {
        if(h.loss == never || abs(h.pitch - h.key) > .60 || s.now - h.born < s.samples(400)) return false;
        int longn = sp.samples(94) / 3, gap = sp.samples(12);
        double w = tau * 2 * base / sp.r;
        int span = sp.samples(27);
        auto join = [&](int at) {
            return (bassComponent(sp, x - at, longn, w) +
                    bassComponent(sp, x - at - span, longn, w) * unit(w * span)) *
                   .5;
        };
        auto a = join(0);
        if(a.amp() < max(o.threshold * 2.5, .31 * h.level)) return false;
        auto b = join(gap);
        if(a.amp() < .6 * b.amp() || a.amp() > 1.68 * b.amp()) return false;
        auto c = join(2 * gap);
        double v = wrap((a * b.conj()).phase() - w * gap) / (w * gap);
        double u = wrap((b * c.conj()).phase() - w * gap) / (w * gap);
        if(abs(v) > .022 || abs(u - v) > .012 || abs(u) > .024) return false;
        if(s.shared(i, base * 2)) return false;
        h.loss = never;
        return true;
    }
    h.loss = never;
    h.level += .07 * (std::sqrt(.5 * amp) - h.level);
    h.peak = max(h.level, h.peak * .985);
    double inc = 12 * std::log2(1 + value / mass);
    s.adjust(h, h.pitch + clip(.20 * inc, -.043, .043), out);
    return true;
}

// On a fresh low pick the third partial can briefly dominate. Defer an
// apparent upper twelfth only when both lower components have collapsed.
// A stationary bass under a real G3 remains eligible.
template <class Tracker>
bool fallingTwelfth(const Tracker& s, const Spectrum& sp, const double* x, const Options& o, double pitch) {
    for(auto& h : s.held) {
        if(!h.id || h.key >= 43 || s.now - h.born <= s.samples(260) || h.ensemble || h.link ||
           abs(pitch - h.pitch - 19.02) >= (s.lag.err > .40 ? 1.25 : .47))
            continue;
        int n = sp.samples(52) / 3, d = sp.samples(54);
        double w = tau * hz(h.pitch) / sp.r;
        double a = bassComponent(sp, x, n, w).amp(), b = bassComponent(sp, x - d, n, w).amp();
        if(a >= .47 * b || b <= 3 * o.threshold) continue;
        double c = bassComponent(sp, x, n, 2 * w).amp(), e = bassComponent(sp, x - d, n, 2 * w).amp();
        if(c < .51 * e && e > 3 * o.threshold) return true;
    }
    return false;
}

// During a ringing chord let the normal joint and waveform fits decide
// on further strings. Two higher tones a fifth apart can otherwise be
// interpreted as harmonics of a new lower pitch.
template <class Tracker> bool ringingChord(const Tracker& s, int low) {
    int other = 0;
    for(auto& h : s.held)
        if(h.id && h.id != s.held[low].id && s.now - h.born >= s.samples(185)) ++other;
    return other >= 2;
}

// Only the additional band-limited observation needs this independent
// growth test at a possible octave or twelfth. The short windows fit
// in the same 960-sample scratch space as the original upper detector.
inline bool newHarmonics(const Spectrum& sp, const double* y, const Pitch& q, double recent, double floor) {
    int n = sp.samples(12), seen = 0;
    double total = 0, rise = 0;
    for(int j = 1; j <= 8 && j * hz(q.note) < 4200; ++j) {
        auto w = tau * j / q.p;
        double a = sp.project(y, n, w).amp();
        double b = sp.project(y - sp.samples(24), n, w).amp();
        total += sq(a);
        rise += sq(max(0., a - b));
        if(a > b * 1.09 && a > max(.045 * recent, .16 * floor) * (n - 1)) ++seen;
    }
    return seen >= 2 && rise >= .035 * total;
}

template <class Held> bool freshRoot(const Held& h, const Spectrum& sp, const double* x, double floor) {
    double w = tau * hz(h.pitch) / sp.r;
    int n = sp.samples(32) / 3, d = sp.samples(9);
    auto a = bassComponent(sp, x, n, w), b = bassComponent(sp, x - d, n, w);
    return a.amp() >= max(.13 * h.level, 2 * floor) && a.amp() > .63 * b.amp() &&
           abs(wrap((a * b.conj()).phase() - w * d)) < .044 * w * d;
}

// A two-voice model can first fit an upper string several updates
// after the joint estimator has already opened it. Keep its channel
// and ID during that handoff. Permit a true new pick and an explicit
// restrike of a still tracked waveform.
template <class Tracker, class Held>
bool latePair(const Tracker& s, const Held& h, const Voice& upper, const Voice& low) {
    if(upper.born == s.now && s.lastPick <= h.born && s.now - h.born <= s.samples(94) &&
       abs(h.pitch - upper.pitch) < .4 && s.pick.depth < 3.2 && s.pick.change < 1.4 &&
       upper.attackLevel < .72 * h.level && abs(upper.pitch - low.pitch) > 3.5 &&
       !Harmonics::multiple(hz(max(upper.pitch, low.pitch)), hz(min(upper.pitch, low.pitch))) &&
       h.born - low.onset() > s.samples(46))
        return true;
    return upper.born == s.now && s.lastPick <= h.born && s.now - h.born <= s.samples(84) &&
           abs(h.pitch - upper.pitch) < .4 && upper.pitch - low.pitch > 10 && low.key < 43 &&
           s.lag.err < .055 && abs(s.lag.note - low.pitch) < .36 && s.spec.flux < .031 &&
           upper.attackLevel <= h.level;
}
template <class Tracker> bool adoptingPair(const Tracker& s, const int* slots) {
    if(slots[0] < 0 || slots[1] < 0) return false;
    auto& a = s.held[slots[0]];
    auto& b = s.held[slots[1]];
    if(!a.combined && !b.combined) return false;
    auto start = max(a.born, b.born);
    if(s.lastPick <= start && s.now - start < s.samples(32) &&
       s.now - min(a.born, b.born) < s.samples(82) && min(a.key, b.key) == 36 && s.lag.err < .26 &&
       abs(s.lag.note - 36) < .45)
        return true;
    return s.lastPick <= start && s.now - start < s.samples(110) && s.lag.err < .11 &&
           abs(s.lag.note - min(a.pitch, b.pitch)) < .40 && s.pick.depth < 3.5;
}

// Do not reintroduce a long retired waveform as a new note on a
// recent solo attack. This only applies during pair adoption, before
// either link is active. A fresh attack on the old pitch stays eligible.
template <class Tracker> bool stalePair(const Tracker& s, const Voice* voices, const int* slots) {
    for(int j = 0; j < 2; j++) {
        if(slots[j] >= 0 || slots[1 - j] < 0) continue;
        const auto& trial = voices[j];
        const auto& known = s.held[slots[1 - j]];
        if(trial.onset() == s.now && known.born - trial.born > s.samples(165) &&
           s.now - known.born < s.samples(215) && trial.attackLevel < .25 * trial.level &&
           abs(trial.pitch - trial.key) > .52)
            return true;
    }
    return false;
}

// Reject a new two-string interpretation of a dying upper note or
// a very quiet click. Never interfere with an already linked pair.
template <class Tracker>
bool unpickedPair(
    const Tracker& s, const Spectrum& sp, const double* x, const Voice& a, const Voice& b, double floor) {
    auto& low = a.pitch < b.pitch ? a : b;
    auto& high = a.pitch < b.pitch ? b : a;
    if(high.pitch - low.pitch <= 7) return false;
    bool upperAlone = false, anyLow = false, any = false;
    for(auto& h : s.held)
        if(h.id) {
            upperAlone |= abs(h.pitch - high.pitch) < .5 && s.now - h.born > s.samples(200);
            anyLow |= h.pitch < high.pitch - 3.;
            any = true;
        }
    if(upperAlone && !anyLow && s.now - s.lastPick > s.samples(112) && s.pick.depth < 2.5) {
        int n = sp.samples(18);
        double previous = rms(x - sp.samples(26) - n, n);
        if(s.energy < .85 * previous) return true;
    }
    return low.onset() == s.now && !any && s.energy < 6 * floor && low.attackLevel < 1.85 * floor &&
           s.strongest < 2.25 * floor && s.now - s.lastPick > s.samples(21);
}
// Subtract the existing low period at two distinct delays. Decline a
// fast lower-octave suggestion only if the residual repeats at half
// its period with substantial level in both comparisons.
template <class Tracker>
bool residualOctave(const Tracker& s, const double* x, const Options& o, const Pitch& guess) {
    if(guess.key() < 44 || guess.key() > 84) return false;
    double low = 0;
    for(auto& h : s.held)
        if(h.id) {
            if(low || s.now - h.born < s.samples(68) || h.key >= 50 || h.ensemble || h.link ||
               h.fromChord || h.pitch + 7 > guess.note)
                return false;
            low = h.pitch;
        }
    if(!low) return false;
    double period = s.spec.rate / hz(low);
    int n = rnd(.006 * s.spec.rate);
    for(int m : {2, 3}) {
        double p = m * period;
        int k = int(p);
        double u = p - k;
        auto y = [&](int j) { return x[-1 - j] - (1 - u) * x[-1 - j - k] - u * x[-2 - j - k]; };
        int half = int(guess.p * .5);
        double alpha = guess.p * .5 - half;
        double v = 0, e = 0, err = 0;
        for(int j = 0; j < n; j++) {
            double a = y(j), b = (1 - alpha) * y(j + half) + alpha * y(j + half + 1);
            v += a * a;
            e += b * b;
            err += sq(a - b);
        }
        double level = std::sqrt(v / n);
        if(level < max(.39 * s.energy, 4 * o.threshold) || err > .055 * (v + e)) return false;
    }
    return true;
}

// A weak lower octave in a private pair needs its own root or odd orders.
template <class Tracker>
bool existingOvertone(
    const Tracker& s, const Spectrum& sp, const double* x, double low, double high, double floor) {
    if(s.lag.err > .092 || abs(s.lag.note - high) > .42 || abs(high - low - 12) > .53) return false;
    int found = 0;
    for(auto& h : s.held)
        if(h.id) {
            if(abs(h.pitch - high) > .45 || s.now - h.born < s.samples(19) || h.ensemble || h.link)
                return false;
            found++;
        }
    if(found != 1) return false;
    int n = sp.samples(26);
    double w = tau * hz(low) / sp.r;
    double current = sp.project(x, n, w).amp() * 2 / (n - 1);
    if(current > max(1.8 * floor, .23 * s.energy)) return false;
    double earlier = sp.project(x - sp.samples(53), n, w).amp() * 2 / (n - 1);
    if(current > 1.48 * earlier || earlier < .57 * floor) return false;
    double odd = 0;
    for(int j : {3, 5, 7}) odd += sp.project(x, n, w * j).power();
    return odd < sq(max(.07 * s.energy, .55 * floor) * (n - 1) * .5);
}

// A private octave pair with no new low-frequency evidence may account
// for a single public voice. Only maintain this fit for the same private
// IDs. A fresh onset must go back through the complete pair test.
template <class Tracker>
bool upperOnly(Tracker& s,
               const Spectrum& sp,
               const double* x,
               const Voice* voices,
               const int* slots,
               bool linked,
               double floor,
               Batch& out) {
    int k = voices[0].pitch < voices[1].pitch ? 0 : 1;
    const auto& lo = voices[k];
    const auto& hi = voices[1 - k];
    if(slots[k] >= 0 || slots[1 - k] < 0) return false;
    auto& h = s.held[slots[1 - k]];
    bool same = h.link == hi.id && h.unclaimed == lo.id && lo.onset() != s.now && hi.onset() != s.now;
    if(!same && (linked || !existingOvertone(s, sp, x, lo.pitch, hi.pitch, floor))) return false;
    h.link = hi.id;
    h.unclaimed = lo.id;
    h.loss = never;
    s.adjust(h, hi.pitch, out);
    return true;
}

// After a lower pick, a continuous high harmonic can identify an older
// ringing string. Check its phase advance in three non-overlapping windows.
template <class Tracker>
bool unbroken(
    Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, const Harmonics::Group& g) {
    auto& h = s.held[i];
    if(h.link || h.ensemble || s.now - h.born < s.samples(148) || s.now - s.pick.crest < s.samples(18) ||
       g.attacks > 3 || abs(g.pitch - h.pitch) > .36 || g.novelty > .245 * s.energy)
        return false;
    bool recent = false;
    for(auto& v : s.held)
        if(v.id && v.id != h.id && abs(v.born - s.pick.crest) < s.samples(13) &&
           s.now - v.born < s.samples(43) && v.pitch < h.pitch - 3.)
            recent = true;
    if(!recent) return false;
    int n = sp.samples(21), d = sp.samples(23);
    double base = hz(h.key);
    for(int k = 3; k <= 12 && base * k < 4100; k++) {
        if(s.shared(i, base * k)) continue;
        double w = tau * base * k / sp.r;
        auto a = sp.project(x, n, w);
        if(a.amp() < max(.92 * o.threshold, .07 * h.level) * (n - 1)) continue;
        auto b = sp.project(x - d, n, w), c = sp.project(x - 2 * d, n, w);
        if(a.amp() < .76 * b.amp() || a.amp() > 1.25 * b.amp() || b.amp() < .76 * c.amp() ||
           b.amp() > 1.25 * c.amp())
            continue;
        double step = wrap((a * b.conj()).phase() - w * d);
        if(abs(step) > .8 || abs(wrap(step - ((b * c.conj()).phase() - w * d))) > .42) continue;
        return true;
    }
    return false;
}

// Only a young two-note change reaches this guard. Check that a
// substantial part of the old series has survived the new attack.
// Observe the same harmonic in three trailing windows after removing
// the arriving period. A two-partial match using only even orders
// needs particularly stable amplitude.
template <class Tracker, class Held>
bool recentRing(const Tracker& s,
                const Held& old,
                const Held& arriving,
                const Spectrum& sp,
                const double* x,
                double floor) {
    if(s.now - arriving.born > s.samples(35) || arriving.pitch < 33 || s.now - old.born > s.samples(270) ||
       abs(old.pitch - old.key) > .78 || old.fromChord || old.ensemble ||
       abs(old.pitch - arriving.pitch) < 2.6 || old.peak < 2.5 * floor)
        return false;
    double base = hz(old.pitch), other = hz(arriving.pitch);
    int n = sp.samples(old.key < 49 ? 26 : 21), d = sp.samples(10),
        gap = int((s.now - arriving.born) / 4) + sp.samples(22);
    if(n > 320) return false;
    double left[320], center[320], right[320];
    double delay = sp.r / other;
    for(int j = -n; j < 0; j++) {
        left[n + j] = x[j] - linear(x, j - delay);
        center[n + j] = x[j - d] - linear(x, j - d - delay);
        right[n + j] = x[j - gap] - linear(x, j - gap - delay);
    }
    int count = 0;
    double power = 0, past = 0;
    bool low = false, odd = false;
    for(int k = 1; k <= 8 && base * k <= 2800; ++k) {
        double hz0 = base * k, w = tau * hz0 / sp.r;
        double gain = 2 * abs(std::sin(.5 * w * delay));
        if(gain < .70) continue;
        auto a = sp.project(left + n, n, w) * (1. / gain);
        if(a.amp() < max(.92 * floor, .055 * old.peak) * (n - 1)) continue;
        auto b = sp.project(center + n, n, w) * (1. / gain), c = sp.project(right + n, n, w) * (1. / gain);
        if(a.amp() < .55 * b.amp() || a.amp() > 1.56 * b.amp() || a.amp() < .46 * c.amp() ||
           a.amp() > 1.86 * c.amp())
            continue;
        double y = wrap((a * b.conj()).phase() - w * d);
        double z = wrap((a * c.conj()).phase() - w * gap);
        if(abs(y) > .58 || abs(z) > 1.12 || abs(wrap(z - y * gap / d)) > 1.26) continue;
        count++;
        power += a.power();
        past += c.power();
        low |= k <= 2;
        odd |= k % 2 == 1;
    }
    if(count == 2 && power < (odd ? .62 : .80) * past) return false;
    return low && count >= 2 && power > sq(.15 * old.peak * (n - 1));
}

// A stale low waveform must not claim a newly detected string.
// When entering a lower pitch under a ringing upper, guard against
// a decaying fit and against a missing common root of two pitches
// a fifth apart. A genuine octave or twelfth with independent
// evidence is still eligible.
template <class Tracker>
bool unreliablePair(
    const Tracker& s, const Spectrum& sp, const double* x, const Voice* voices, const int* slots) {
    int k = voices[0].pitch < voices[1].pitch ? 0 : 1;
    auto& low = voices[k];
    if(slots[k] >= 0 && slots[1 - k] >= 0) {
        auto& active = s.held[slots[k]];
        if(s.now - active.born < s.samples(32) && active.born - low.onset() > s.samples(118) &&
           low.level < .19 * active.level && voices[1 - k].onset() == s.now)
            return true;
    }
    if(slots[k] >= 0 || slots[1 - k] < 0 || low.onset() != s.now || s.held[slots[1 - k]].link ||
       low.key >= 51)
        return false;
    auto& h = s.held[slots[1 - k]];
    double span = h.pitch - low.pitch;
    if(min(abs(span - 12), abs(span - 19.02)) > .60) return false;
    if(s.lag.err > .55 && s.energy < .55 * low.level && s.now - h.born > s.samples(30)) {
        int n = sp.samples(13);
        if(rms(x - n, n) < .59 * low.level) return true;
    }
    double one = sp.bin(low.shape, 1).amp();
    if(one >= .11 * low.level) return false;
    double odd = one * one;
    for(int j : {5, 7, 11, 13}) odd += sp.bin(low.shape, j).power();
    return odd < sq(.115 * low.level) && sp.bin(low.shape, 2).amp() > .11 * low.level &&
           sp.bin(low.shape, 3).amp() > .10 * low.level;
}
// A fresh upper attack can pull a pitch estimate away from an established
// low string. Test its fundamental over a longer interval first.
template <class Tracker, class Held>
double lowerStep(
    const Tracker& s, const Held& v, const Spectrum& sp, const double* x, const Options& o, double step) {
    if(v.key >= 43 || s.now - v.born < s.samples(240) || s.now - s.lastPick > s.samples(42) ||
       abs(v.pitch - v.key) > .72 || s.pick.depth < 2.5 ||
       (s.lag.err < .07 && abs(s.lag.note - v.pitch) < .60))
        return step;
    int n = sp.samples(64) / 3, gap = sp.samples(16);
    double w = tau * hz(v.pitch) / sp.r;
    auto a = bassComponent(sp, x, n, w), b = bassComponent(sp, x - gap, n, w);
    if(min(a.amp(), b.amp()) < max(1.5 * o.threshold, .20 * v.level) || a.amp() < .64 * b.amp() ||
       a.amp() > 1.45 * b.amp())
        return step;
    double inc = wrap((a * b.conj()).phase() - gap * w) / (gap * w);
    if(abs(inc) > .046) return step;
    return clip(2.6 * inc, -.055, .055);
}
} // namespace pitch::clarity
