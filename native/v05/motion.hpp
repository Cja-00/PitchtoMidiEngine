#pragma once
#include "ringing.hpp"

namespace pitch::clarity {
// Phase advance of the established voice, relative to its previous
// pitch. Compare the upper series with other bass harmonics before
// relying on a pair of shared partials.
struct Direction {
    double step = 0, level = 0;
    int votes = 0;
};
template <class Tracker, class Held>
Direction direction(const Tracker& s, const Held& h, const Spectrum& sp, const double* x, double floor) {
    if(s.now - h.born < s.samples(164) || s.now - s.lastPick < s.samples(82) || h.fromChord || h.ensemble ||
       h.handoff != never || s.energy < 2.1 * floor)
        return {};
    int count = 0;
    double other = 0;
    bool paired = false;
    bool settled = false;
    for(auto& v : s.held)
        if(v.id && v.id != h.id) {
            if(++count > 1 || s.now - v.born < s.samples(120)) return {};
            other = v.pitch;
            paired = (h.partner == v.id);
            settled = s.now - v.born > s.samples(230);
        }
    if(!count || abs(other - h.pitch) < (other >= 42 ? 5 : 8)) return {};
    bool lower = h.pitch < other;
    double base = tau * hz(h.pitch) / sp.r;
    int n = sp.samples(lower ? 32 : (h.pitch > 60 ? 18 : 26)),
        d = sp.samples(lower ? 8 : (h.pitch > 60 ? 4 : 6));
    // In the middle register the next string can fill most of this
    // short window. Remove a copy delayed by its fractional period and
    // ignore the partials that this would also almost cancel.
    bool adjacent =
        (!lower || settled) && min(other, h.pitch) >= 42 && abs(h.pitch - other) < 22 && h.pitch <= 75;
    if(lower && adjacent) {
        n = sp.samples(26);
        d = sp.samples(6);
    }
    constexpr int capacity = 384;
    double residual[capacity];
    double u = 0;
    int lag = 0;
    auto y = x;
    if(adjacent) {
        // At 48 kHz, n+d <= 384 quarter-rate samples. The delay is
        // at most 130 plus interpolation for F#2 (42, 92.50 Hz) or above.
        if(n + d > capacity) return {};
        double period = sp.r / hz(other);
        lag = int(period);
        u = period - lag;
        y = residual + n + d;
        for(int j = 1; j <= n + d; j++) {
            residual[n + d - j] = x[-j] - (1 - u) * x[-j - lag] - u * x[-j - lag - 1];
        }
    }
    int first = (lower || h.pitch > 60 || adjacent) ? 1 : 2;
    int last = adjacent ? 5 : (lower ? 1 : (h.pitch > 60 ? 2 : 4));
    double mass = 0, moment = 0, power = 0;
    int votes = 0;
    for(int j = first; j <= last; j++) {
        double w = j * base;
        if(w >= tau * .49) break;
        double gain = 1;
        if(adjacent) {
            gain = (Z{1, 0} - unit(w * lag) * (1 - u) - unit(w * (lag + 1)) * u).amp();
            if(gain < .72) continue;
        }
        auto a = sp.project(y, n, w), b = sp.project(y - d, n, w);
        double amp = a.amp() * 2. / (n - 1) / gain;
        if(amp < max(1.9 * floor, (j == 1 ? .21 : .08) * h.level) || a.amp() < .56 * b.amp() ||
           a.amp() > 1.68 * b.amp())
            continue;
        double rate = wrap((a * b.conj()).phase() - d * w) / (d * w);
        if(abs(rate) > .115) continue;
        double step = 12 * std::log2(1. + rate);
        if(mass && abs(step - moment / mass) > .55) continue;
        moment += amp * step;
        mass += amp;
        power += amp * amp;
        votes++;
    }
    if(!mass || mass < max(2.5 * floor, h.level * .19) || (!lower && votes < 2 && !paired)) return {};
    if(!lower && h.pitch - other < 26) {
        if(power < .19 * sq(rms(x - n, n))) return {};
        if(!adjacent) {
            double lo = tau * hz(other) / sp.r, ref = 0;
            for(int k : {5, 7, 11}) ref += bassComponent(sp, x, sp.samples(42) / 3, k * lo).power();
            if(power < 3.2 * ref) return {};
        }
    }
    return {moment / mass, mass, votes};
}
// The private two-voice estimate can change identity during a bend.
// Look for gradual movement with no new attack or abrupt loss of upper
// partials. Each member retains its own pitch and public ID.
template <class Tracker, class Held>
bool pairMotion(Tracker& s, Held& h, const Spectrum& sp, const double* x, double floor) {
    if(abs(h.pitch - h.centre) < .08 && abs(h.pitch - h.key) < .61 &&
       !(h.key < 43 && s.pick.depth < 1.25 && s.lag.err < .075 && abs(s.lag.note - h.pitch) < .4))
        return false;
    auto m = direction(s, h, sp, x, floor);
    if(!m.votes || max(abs(h.pitch - h.key), abs(h.pitch + m.step - h.key)) < .16) return false;
    bool lower = false;
    for(auto& v : s.held)
        if(v.id && v.pitch > h.pitch + 5) lower = true;
    if(lower && s.pick.depth > 2.1 && (s.pick.change > 1.1 || s.pick.depth > 3.1)) return false;
    if(!lower && m.votes < 3 && m.level > 1.36 * h.level && s.lag.err < .061 &&
       max(abs(h.pitch - h.key), abs(h.pitch + m.step - h.key)) < .46)
        for(auto& v : s.held)
            if(v.id && v.id != h.id && abs(v.pitch - s.lag.note) < .49) return false;
    {
        auto edge = [&](int k) {
            double e = 0;
            for(int j = 0; j < sp.samples(8); j++)
                e += sq(x[-1 - k - j] - 2 * x[-2 - k - j] + x[-3 - k - j]);
            return e;
        };
        auto now = edge(0), old = edge(sp.samples(21));
        if(!lower && s.pick.change > .8 && now > 1.40 * old && h.pitch + m.step < h.centre + .18)
            return false;
        if(now < (lower ? .48 : .65) * old || now > (lower ? 1.9 : 2.6) * old) return false;
    }
    for(auto& v : s.held)
        if(v.id && v.id != h.id) {
            h.partner = v.id;
            v.partner = h.id;
            v.glideAt = s.now;
        }
    h.glideAt = s.now;
    return true;
}
// Do not reuse the weaker one-partial check across a change of partner.
template <class Tracker>
bool pairedGlide(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    auto& h = s.held[i];
    bool paired = false;
    if(h.partner)
        for(auto& v : s.held)
            if(v.id == h.partner) paired = true;
    bool established = s.now - h.glideAt <= s.samples(48) || paired;
    if(!established && h.key < 60 && (h.key < 46 || abs(h.pitch - h.key) < .36)) {
        bool nearVoice = false;
        for(auto& v : s.held)
            if(v.id && v.id != h.id && min(h.key, v.key) >= 42 && abs(h.pitch - v.pitch) > 5 &&
               abs(h.pitch - v.pitch) < 22)
                nearVoice = true;
        if(!nearVoice) return false;
    }
    auto m = direction(s, h, sp, x, o.threshold);
    if(!m.votes || (!established && (m.votes < 2 || abs(m.step) < .19 || abs(m.step) > .73))) return false;
    if(!paired && h.key < 60 && h.key >= 46) {
        for(auto& v : s.held)
            if(v.id && h.pitch > v.pitch + 8) {
                h.partner = v.id;
                break;
            }
    }
    if((!paired || h.pitch > 47) && (abs(m.step) > .18 || abs(h.pitch - h.key) > .31)) h.glideAt = s.now;
    h.loss = never;
    s.adjust(h, h.pitch + clip(.69 * m.step, -.39, .39), out);
    return true;
}
// On a single sustained voice the recent periods can track a change
// before the long spectrum catches up. Guard both level and period.
template <class Tracker>
bool glide(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    auto& h = s.held[i];
    auto lag = s.lag;
    if(h.fromChord || h.key < 43 || s.now - h.born < s.samples(245) || s.now - s.lastPick < s.samples(80) ||
       lag.err > .048 || abs(lag.note - h.pitch) > .87 || s.energy < max(.18 * h.peak, 2 * o.threshold) ||
       (abs(h.pitch - lag.note) < .21 && abs(h.pitch - h.key) < .39 && s.now - h.glideAt > s.samples(28)))
        return false;
    for(auto& other : s.held)
        if(other.id && other.id != h.id) return false;
    auto& before = s.recent[(s.turn + 4) % 6];
    if(abs(before.note - lag.note) > .33 || before.err > .082) return false;
    int n = sp.samples(18);
    double level = rms(x - n, n), past = rms(x - n * 2, n);
    if(level < .60 * past || level > 1.5 * past || level < .60 * h.peak) return false;
    h.loss = never;
    if(abs(h.pitch - lag.note) > .21 || abs(h.pitch - h.key) > .39) h.glideAt = s.now;
    s.adjust(h, h.pitch + clip(.77 * (lag.note - h.pitch), -.38, .38), out);
    return true;
}
// An octave or twelfth can continue while the lower waveform dominates
// the period. Two stable upper partials must stand above the lower series.
template <class Tracker>
bool ringingUpper(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    auto& h = s.held[i];
    if(h.loss == never || s.now - h.born < s.samples(64) || h.ensemble || h.fromChord || h.key < 45 ||
       h.key > 67 || abs(h.pitch - h.key) > .85 || s.energy < o.threshold * 4)
        return false;
    int other = -1;
    for(int j = 0; j < 6; j++)
        if(s.held[j].id && j != i) {
            if(other >= 0 || s.held[j].pitch > 44) return false;
            other = j;
        }
    if(other < 0) return false;
    auto incoming = s.held[other].born;
    bool upperFirst = incoming - h.born >= s.samples(48);
    if(!upperFirst && s.now - incoming < s.samples(115)) return false;
    double interval = h.pitch - s.held[other].pitch;
    if(min(abs(interval - 12), abs(interval - 19.02)) > .89) return false;
    int n = sp.samples(35) / 3, d = sp.samples(7);
    double low = tau * hz(s.held[other].pitch) / sp.r;
    double high = tau * hz(h.pitch) / sp.r;
    double support = 0, power = 0, moment = 0;
    int votes = 0;
    for(int k : {5, 7, 11}) support += bassComponent(sp, x, n, k * low).power();
    for(int j = 2; j <= 4; j++) {
        auto a = bassComponent(sp, x, n, j * high);
        auto b = bassComponent(sp, x - d, n, j * high);
        if(a.amp() < max(2 * o.threshold, .08 * h.level) || a.amp() < .68 * b.amp() ||
           a.amp() > 1.47 * b.amp())
            continue;
        double step = wrap((a * b.conj()).phase() - j * high * d) / (j * high * d);
        if(abs(step) > .037) continue;
        power += a.power();
        moment += a.power() * step;
        votes++;
    }
    // The earlier high ID provides evidence of a real upper
    // note before the later bass can contribute any harmonics.
    if(upperFirst && votes >= 2 && power > max(1.7 * support, .14 * sq(s.energy)) &&
       power > .26 * sq(h.peak)) {
        h.loss = never;
        s.adjust(h, h.pitch + clip(7. * moment / power, -.09, .09), out);
        return true;
    }
    if(s.now - incoming < s.samples(115) || votes < 2 || power < max(16 * support, .19 * sq(s.energy)))
        return false;
    h.loss = never;
    s.adjust(h, h.pitch + clip(7. * moment / power, -.09, .09), out);
    return true;
}
// When the private pair splits during a quiet re-pick the harmonics
// can still show a real upper. Follow that public ID until the upper
// orders fall away or the independent pitch evidence changes.
template <class Tracker, class Held>
bool steadyUpper(Tracker& s, Held& h, const Spectrum& sp, const double* x, double floor) {
    if(h.born - s.retired[h.key] > s.samples(96)) return false;
    if((!h.link && h.loss == never) || (h.key != 48 && h.key != 55) || h.ensemble || h.fromChord ||
       abs(h.pitch - h.key) > .60 || s.now - h.born < s.samples(24) || s.lag.err > .038 ||
       abs(s.lag.note - 36) > .45)
        return false;
    int low = -1;
    for(int j = 0; j < 6; j++)
        if(s.held[j].id && s.held[j].id != h.id) {
            auto& v = s.held[j];
            if(low >= 0 || v.key != 36 || h.born - v.born < s.samples(215)) return false;
            low = j;
        }
    if(low < 0) return false;
    double w = tau * hz(36) / sp.r;
    int k = h.key == 48 ? 2 : 3;
    int n = sp.samples(36) / 3, d = sp.samples(9);
    double power = 0, unrelated = 0;
    int votes = 0;
    for(int i : {5, 7, 11}) unrelated += bassComponent(sp, x, n, w * i).power();
    for(int j = 2; j <= 4; j++) {
        auto a = bassComponent(sp, x, n, w * k * j);
        if(a.amp() < max(floor * 2.7, .11 * h.level)) continue;
        auto b = bassComponent(sp, x - d, n, w * k * j);
        if(a.amp() < .74 * b.amp() ||
           abs(wrap((a * b.conj()).phase() - w * k * j * d)) > .03 * w * k * j * d)
            continue;
        power += a.power();
        votes++;
    }
    if(votes < 2 || power < max(3.2 * unrelated, sq(.46 * h.level))) return false;
    h.combined = true;
    return true;
}
// A coincident bass harmonic can pull the private pair's estimate
// towards the wrong pitch even though the upper partials stay in tune.
// Two consistent higher orders carry independent angular velocity.
template <class Tracker, class Held>
double upperCentre(
    const Tracker& s, const Held& h, const Spectrum& sp, const double* x, double floor, double goal) {
    if(h.born - s.retired[h.key] > s.samples(85) || (h.key != 48 && h.key != 55) ||
       s.now - h.born < s.samples(85) || s.now - s.lastPick < s.samples(68) || abs(goal - h.key) < .28 ||
       abs(goal - h.key) > .92 || s.lag.err > .066 || abs(s.lag.note - 36) > .45)
        return goal;
    int lo = 0;
    for(auto& v : s.held)
        if(v.id && v.id != h.id) {
            if(v.key != 36 || h.born - v.born < s.samples(190) || abs(v.pitch - v.key) > .5) return goal;
            ++lo;
        }
    if(lo != 1) return goal;
    double w = tau * hz(h.key) / sp.r;
    int n = sp.samples(40) / 3, d = sp.samples(12), votes = 0;
    double sum = 0, power = 0;
    for(int k : {3, 4, 2}) {
        auto a = bassComponent(sp, x, n, k * w);
        if(a.amp() < max(2.5 * floor, .10 * h.level)) continue;
        auto b = bassComponent(sp, x - d, n, k * w);
        if(a.amp() < .66 * b.amp() || a.amp() > 1.5 * b.amp()) continue;
        double err = wrap((a * b.conj()).phase() - w * k * d) / (w * k * d);
        if(abs(err) > .038) continue;
        double pitch = 12 * std::log2(1 + err);
        if(power && abs(pitch - sum / power) > .32) continue;
        sum += pitch * a.power();
        power += a.power();
        votes++;
    }
    if(votes < 2 || power < sq(8 * floor)) return goal;
    double target = h.key + sum / power;
    return goal + clip(.58 * (target - goal), -.23, .23);
}
// A moving low period can keep the private model attached to a muted
// upper string. Look for an independent fall across at least two orders.
template <class Tracker>
bool silenceTop(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    auto& h = s.held[i];
    if((!h.link && !h.combined) || h.key < 45 || h.key > 64 || s.now - h.born < s.samples(61) ||
       (h.ensemble && !h.combined) || h.fromChord || s.now - s.lastPick < s.samples(74) ||
       s.lag.err > .058 || abs(h.pitch - h.key) > 1.05)
        return false;
    int low = -1;
    bool steady = false;
    for(int j = 0; j < 6; j++)
        if(j != i && s.held[j].id) {
            auto& v = s.held[j];
            steady = v.key == 36 && (h.key == 48 || h.key == 55) && s.now - v.born > s.samples(325) &&
                     h.born - v.born > s.samples(190) && s.lag.err < .006 && abs(s.lag.note - v.key) < .42;
            if(low >= 0 || v.key >= 44 ||
               (!steady && (!h.link || !v.link || abs(s.lag.note - v.key) < .62)) ||
               abs(s.lag.note - v.pitch) > 2.15 || s.now - v.born < s.samples(170))
                return false;
            low = j;
        }
    if(low < 0 || (!steady && s.now - h.born < s.samples(128))) return false;
    int n = sp.samples(34) / 3, d = sp.samples(steady ? (s.now - h.born < s.samples(82) ? 55 : 72) : 54);
    double base = tau * hz(h.pitch) / sp.r;
    double support = 0, past = 0, intermediate = 0;
    int fades = 0;
    for(int j = 2; j <= 4; j++) {
        double a = bassComponent(sp, x, n, j * base).amp(), b = bassComponent(sp, x - d, n, j * base).amp();
        support += a * a;
        past += b * b;
        if(steady) intermediate += bassComponent(sp, x - sp.samples(o.grace), n, j * base).power();
        if(b > max(3. * o.threshold, .115 * h.level) && a < (steady ? .47 : .3) * b) fades++;
    }
    if(fades < 2 || past < sq((steady && h.combined ? .19 : .42) * h.level) ||
       support > (steady ? .42 : .08) * past || intermediate > .54 * past)
        return false;
    // A bend or vibrato can move harmonics out of these narrow bands.
    // Wait for broadband high-frequency detail to fall as well.
    if(steady) {
        auto detail = [&](int k) {
            double e = 0.;
            for(int u = 1; u <= sp.samples(15); u++) e += sq(x[-k - u] - 2 * x[-k - u - 1] + x[-k - u - 2]);
            return e;
        };
        if(detail(0) > .61 * detail(d)) return false;
    }
    s.held[low].link = 0;
    s.close(i, out, Decisions::Decay);
    return true;
}

// The short-period tracker sees only the upper pitch. Require independent
// loss of the lower fundamental before letting go of its public ID. Release
// the neighbour from the private fit, preserving its channel and pitch.
template <class Tracker>
bool missingBass(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& out) {
    auto& v = s.held[i];
    if((v.key >= 43 && !v.independent) || s.now - v.born <= s.samples(170) ||
       s.now - s.lastPick <= s.samples(85) || v.fromChord || v.ensemble || s.lag.err >= .12 ||
       s.lag.note <= v.pitch + (v.key >= 43 ? 4 : 8))
        return false;
    int high = -1;
    for(int j = 0; j < 6; j++)
        if(j != i && s.held[j].id) {
            if(high >= 0) return false;
            high = j;
        }
    if(high < 0) return false;
    auto& upper = s.held[high];
    if(abs(upper.pitch - s.lag.note) >= 1.24 || s.now - upper.born <= s.samples(110)) return false;
    double w = tau * hz(v.pitch) / sp.r;
    int n = sp.samples(48) / 3;
    double before = bassComponent(sp, x - sp.samples(45), n, w).amp();
    double after = bassComponent(sp, x, n, w).amp();
    if(before <= max(1.6 * o.threshold, .16 * v.level) || after >= .21 * before) return false;
    s.close(i, out, Decisions::Decay);
    upper.link = 0;
    upper.loss = never;
    upper.glideAt = s.now;
    return true;
}

// During a bend the private pair can fall back to a single pitch.
// Require several independently moving partials before detaching the
// lower public voice from that estimate.
template <class Tracker, class Held>
bool retainLower(Tracker& s, Held& h, const Spectrum& sp, const double* x, double floor) {
    if(!h.independent || h.key < 43 || s.now - h.born < s.samples(300)) return false;
    for(auto& v : s.held)
        if(v.id && v.id != h.id && v.pitch > h.pitch + 5 && s.now - v.born > s.samples(230)) {
            auto m = direction(s, h, sp, x, floor);
            if(m.votes < 3 || m.level < max(.5 * h.level, .42 * s.energy) || abs(m.step) > 1.1)
                return false;
            h.glideAt = s.now;
            return true;
        }
    return false;
}
} // namespace pitch::clarity
