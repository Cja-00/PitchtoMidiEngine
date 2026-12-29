#pragma once
#include "rapid.hpp"
#include "bass-period.hpp"

namespace pitch {
struct Articulate : Rapid {
    // All observation state belongs to this instance. Time in ticks is
    // measured on the input clock. Spectrum indices are at one quarter
    // of the input rate. x is one past the newest decimated sample.
    void reset() {
        Rapid::reset();
        pulse = {};
        echo = {};
        std::fill_n(buried, 128, Pending{});
        bass = {};
        above = {};
        std::fill_n(resurgence, 6, Pending{});
        trusted = never;
        chordLevel = {};
        collapsed = never;
        declining = 0;
    }

    // Track a short interruption of a previously regular vibration. Use
    // the old pitch to predict how the sound would continue without it.
    struct Rupture {
        Tick at = never;
        int id = 0;
        double power = 0;
    } pulse;
    Pending echo{};
    static double mismatch(const double* x, int n, double period) {
        double sum = 0, err = 0;
        for(int k = -n; k < 0; k++) {
            double y = linear(x, k - period);
            sum += sq(x[k]) + sq(y);
            err += sq(x[k] - y);
        }
        return err / (sum + 1.e-16);
    }

    int votes(double pitch, double error, double span) const {
        int count = 0;
        for(int i = 1; i <= 4; i++) {
            auto& p = recent[(turn + 6 - i) % 6];
            count += p.err <= error && abs(p.note - pitch) < span;
        }
        return count;
    }

    int one() const {
        int which = -1;
        for(int k = 0; k < 6; k++)
            if(held[k].id) {
                if(which >= 0) return -1;
                which = k;
            }
        return which;
    }

    void fresh(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        int i = one();
        if(i < 0) return;
        auto& v = held[i];
        if(v.link || v.ensemble || v.handoff != never || v.key < 40 || now - v.born > samples(265) ||
           now - v.born < samples(27))
            return;
        double p = sp.r / hz(v.pitch);
        int n = sp.samples(4);
        double d = mismatch(x, n, p);
        if(d > .35 && d > mismatch(x - sp.samples(13), sp.samples(10), p) + .26) {
            double prior = rms(x - sp.samples(24), sp.samples(11));
            if(prior > 2 * o.threshold) pulse = {now, v.id, prior};
        }
        if(pulse.id != v.id || now - pulse.at > samples(27) || now - pulse.at < samples(4) ||
           now - v.born < samples(41) || pick.depth < 2.35 || now - pick.crest > samples(28) ||
           energy < max(o.threshold * 3, .39 * pulse.power))
            return;

        bool shortNote = now - v.born < samples(106);
        if(!shortNote && energy < .84 * v.level && pick.depth < 8) return;
        if(abs(lag.note - v.pitch) > .55 && now - v.born > samples(96) &&
           (pick.depth < 5 || energy < .80 * v.level))
            return;
        if(abs(v.pitch - v.key) > .65) return;
        // Earlier in the attack a quiet root and a strong upper can give
        // the best waveform match one octave or a twelfth too low.
        if(shortNote && pick.valid >= 25 && pick.change > 1.55 && now - pulse.at >= samples(4) &&
           now - pulse.at <= samples(24)) {
            Strike change;
            change.change(*this, o.threshold);
            double margin = 0;
            auto fit = change.best(*this, margin);
            if((o.rapid & attack::change) && lag.err < .25 && lag.key() <= v.key - 6) {
                Strike delta;
                delta.measure(*this, o.threshold);
                double ratio = 0;
                auto up = delta.best(*this, ratio);
                auto& s = up.g;
                if(s.key >= 48 && s.hits >= 4 && s.low >= 2 && up.purity > .55 && up.accuracy < .065 &&
                   ratio > 1.35 && Harmonics::multiple(hz(s.pitch), hz(lag.note))) {
                    if(s.key == v.key)
                        fit = up;
                    else if(abs(s.pitch - v.pitch) > 1.5 && up.purity > .82 && ratio > 2 && s.attacks >= 3 &&
                            s.novelty > max(.09 * energy, 2 * o.threshold)) {
                        bool valid = echo.at >= now - samples(4) && abs(echo.pitch - s.pitch) < .34;
                        echo = {now, s.pitch, valid ? min(10, echo.hits + 1) : 1};
                        if(echo.hits >= 2 && gone(sp, x, v, s.pitch, sp.samples(25), o.threshold)) {
                            s.level = s.novelty;
                            open(s, i, serial, out, Decisions::Change);
                        }
                        return;
                    }
                }
            }
            auto& g = fit.g;
            if((o.rapid & attack::repeat) && g.key == v.key && g.hits >= 4 && g.attacks >= 2 && g.low >= 2 &&
               fit.purity > .40 && g.novelty > max(2.5 * o.threshold, .085 * energy) &&
               abs(g.pitch - v.pitch) < .48 && fit.accuracy < .22 && margin > 1.06) {
                bool valid = echo.at >= now - samples(4) && abs(echo.pitch - g.pitch) < .34;
                echo = {now, g.pitch, valid ? min(10, echo.hits + 1) : 1};
                if(echo.hits >= 2) {
                    g.level = energy;
                    g.pitch = .5 * (v.pitch + g.pitch);
                    open(g, i, serial, out, Decisions::Reattack);
                    return;
                }
            }
        }
        // Slow beating can modulate the upper partials without a new
        // excitation. Demand a clean return when there is no pick edge.
        if(pick.depth < 4 && now - lastPick > samples(36) && lag.err > .145) return;
        if(lag.key() < 40 || lag.key() > 96 || lag.err > .32 || votes(lag.note, .36, .34) < 2) return;
        if(!shortNote && (pick.depth < 4.5 || energy < .62 * pulse.power)) return;
        if(lag.key() != v.key) {
            if(!(o.rapid & attack::change) || !shortNote || votes(lag.note, .34, .36) < 3) return;
            double diff = abs(lag.note - v.pitch);
            if(diff < .7 || diff > 17 || abs(lag.note - lag.key()) > .41) return;
            if(lag.err > .14 && (lag.key() >= 60 || votes(lag.note, .31, .33) < 3)) return;
            if(!gone(sp, x, v, lag.note, sp.samples(25), o.threshold)) return;
            Group g;
            g.pitch = lag.note;
            g.key = lag.key();
            g.level = energy;
            open(g, i, serial, out, Decisions::Change);
            return;
        }
        if(!(o.rapid & attack::repeat) || abs(lag.note - v.pitch) > .48 || abs(lag.note - v.key) > .4) return;
        // Early in a rolled chord the next string can disturb the
        // period while the first is still dominant. Give a weak
        // repeat a few more observations before replacing that ID.
        if(lag.err > .19 && (!shortNote || now - v.born < samples(50) || votes(lag.note, .32, .36) < 3))
            return;
        // Require independent evidence in the root. A stationary string
        // can change level or the balance of its higher harmonics.
        int len = min(sp.samples(27), max(sp.samples(10), rnd(2 * p)));
        int shift = sp.samples(26);
        double w = tau / p;
        auto then = sp.project(x - shift, len, w) * unit(w * shift);
        auto here = sp.project(x, len, w);
        double root = max(then.amp(), here.amp());
        if(root < .08 * (len - 1) * energy || (here - then).amp() < .34 * root) return;
        double accent = 0;
        for(int j = 0; j < 11; j++) accent = max(accent, edges[(turn + 23 - j) % 24]);
        if(accent < 1.25 * o.threshold || (!shortNote && fading(x, p))) return;
        Group g;
        g.pitch = lag.note;
        g.key = lag.key();
        g.level = energy;
        open(g, i, serial, out, Decisions::Reattack);
    }

    // Project the subtraction onto the old harmonics. When the new
    // vibration is much louder, its own prediction error away from
    // those frequencies is not evidence for keeping the old string.
    bool departed(const Spectrum& sp, const double* x, double old, double pitch, int gap, double floor,
                  bool longer = false) const {
        double f = hz(pitch), b = hz(old), p = sp.r / f;
        if(abs(old - pitch) < .65 || Harmonics::multiple(b, f)) return false;
        int n = sp.samples(longer ? 19 : 12);
        double prior[256], last[256];
        for(int k = 0; k < n; k++) {
            int i = k - n;
            prior[k] = x[i - gap] - linear(x, i - gap - p);
            last[k] = x[i] - linear(x, i - p);
        }
        double before = 0, after = 0;
        for(int h = 1; h <= 6 && b * h < 4200; h++) {
            double w = tau * h * b / sp.r;
            if(abs(b * h - rnd(b * h / f) * f) < 40) continue;
            before += sp.project(prior + n, n, w).power();
            after += sp.project(last + n, n, w).power();
        }
        return before > sq(floor * 1.6 * (n - 1)) && after < before * .19;
    }

    // A harmonic of the new pitch can replace an old fundamental.
    // Measure how much of the old, phase-aligned series survives.
    bool gone(const Spectrum& sp, const double* x, const Held& prev, double pitch, int gap,
              double floor) const {
        if(departed(sp, x, prev.pitch, pitch, gap, floor)) return true;
        if(now - prev.born >= samples(145)) return false;
        double b = hz(prev.pitch), p = sp.r / b;
        if(mismatch(x - gap, sp.samples(9), p) > .34) return false;
        double power = 0, kept = 0, after = 0;
        int n = sp.samples(11);
        for(int h = 1; h <= 6 && h * b < 4200; h++) {
            double w = tau * b * h / sp.r;
            auto before = sp.project(x - gap, n, w) * unit(w * gap);
            auto now = sp.project(x, n, w);
            double a = before.power();
            power += a;
            after += min(a, now.power());
            kept += min(a, max(0., before.dot(now)));
        }
        return power > sq(floor * 1.8 * (n - 1)) && (kept < .26 * power || after < .32 * power);
    }

    void clear(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        int recent = -1, old = -1;
        for(int k = 0; k < 6; k++)
            if(held[k].id) {
                auto& v = held[k];
                auto age = now - v.born;
                if(v.ensemble || v.link || v.handoff != never || age > samples(250)) return;
                if(age <= samples(30)) {
                    if(recent >= 0) return;
                    recent = k;
                } else {
                    if(old >= 0) return;
                    old = k;
                }
            }
        if(recent < 0 || old < 0 || held[recent].born - held[old].born < samples(35)) return;
        auto& cur = held[recent];
        auto& prior = held[old];
        if(cur.key < 40 || prior.key < 40) return;
        double p = sp.r / hz(cur.pitch);
        int gap = int((now - cur.born) / 4) + sp.samples(19);
        if(mismatch(x, sp.samples(7), p) > .32 && !(now - prior.born < samples(140) && pick.depth > 4))
            return;
        if(gone(sp, x, prior, cur.pitch, gap, o.threshold)) close(old, out, Decisions::ClearTail);
    }

    Pending buried[128]{}, resurgence[6]{};
    // A pick masked by other notes can be clear in phase before it is
    // louder than the previous mixture. Require a rising series on the
    // same pitch and several independent observations.
    void mixed(const Options& o, Batch& out, int& serial) {
        if(pick.valid < 25 || pick.change < 1.9 || pick.depth < 2.15 || now - cluster < samples(90) ||
           now - verified < samples(90))
            return;
        int active = 0;
        for(auto& v : held)
            if(v.id) {
                if(v.link || v.handoff != never || v.ensemble || now - v.born < samples(64)) return;
                active++;
            }
        if(active < 2 || active > 4 || energy < 4 * o.threshold ||
           (now - soloAt < samples(4) && lag.err < .06))
            return;
        Strike rise, phase;
        rise.measure(*this, o.threshold);
        phase.change(*this, o.threshold);
        double m = 0, r = 0;
        auto a = phase.best(*this, m);
        auto b = rise.best(*this, r);
        // A quieter return can be masked by the bass at the fundamental.
        // A joint change in level and phase in several upper partials
        // can still identify a string that was already ringing.
        bool moving = false;
        for(auto& v : held)
            if(v.id && v.key != b.g.key && now - v.born < samples(260)) moving = true;
        if(moving && b.g.key >= 48 && b.g.key <= 86 && r > 1.18 && b.g.hits >= 3 && b.g.attacks >= 3 &&
           b.purity > .61 && b.accuracy < .18 && b.g.novelty > max(.055 * energy, 1.65 * o.threshold)) {
            int i = owner(b.g);
            if(i >= 0 && now - held[i].born > samples(180) && abs(b.g.pitch - held[i].pitch) < .45) {
                auto f = phase.evaluate(*this, b.g.key);
                if(f.g.hits >= 4 && f.g.attacks >= 2 && abs(f.g.pitch - b.g.pitch) < .36 &&
                   f.accuracy < .24 && f.purity > .22 && f.g.novelty > .115 * energy) {
                    auto& p = resurgence[i];
                    bool same = now - p.at <= samples(5) && abs(b.g.pitch - p.pitch) < .28;
                    p = {now, b.g.pitch, same ? min(12, p.hits + 1) : 1};
                    if(p.hits >= 3 || (p.hits >= 2 && f.purity > .50 && b.purity > .76 && f.accuracy < .125 &&
                                       b.accuracy < .12 && b.g.novelty > 2.2 * o.threshold)) {
                        auto g = b.g;
                        g.pitch = .6 * held[i].pitch + .4 * g.pitch;
                        g.level = max(g.novelty, .4 * f.g.novelty);
                        g.change = f.purity;
                        open(g, i, serial, out, Decisions::Overlap);
                        return;
                    }
                }
            }
        }
        int keys[8] = {a.g.key, b.g.key};
        int count = 2;
        for(auto& v : held)
            if(v.id && v.key != keys[0] && v.key != keys[1] && now - buried[v.key].at <= samples(6))
                keys[count++] = v.key;
        for(int k = 0; k < count; k++) {
            if(k == 1 && a.g.key == b.g.key) continue;
            auto key = keys[k];
            if(key < 44 || key > 84) continue;
            auto f = k ? phase.evaluate(*this, key) : a;
            auto q = key == b.g.key ? b : rise.evaluate(*this, key);
            auto& g = f.g;
            auto& y = q.g;
            bool growing = q.purity > .54 && q.accuracy < .23 && y.hits >= 3 && y.attacks >= 2 &&
                           y.novelty > max(.07 * energy, 1.7 * o.threshold) && y.score > .73 * b.g.score;
            bool changed = g.hits >= 5 && g.attacks >= 3 && g.low >= 2 && f.purity > .52 &&
                           f.accuracy < .34 && g.novelty > max(.22 * energy, 4 * o.threshold) &&
                           g.score > .74 * a.g.score;
            bool precise = growing && q.accuracy < .06 && q.purity > .77 && key == b.g.key &&
                           y.attacks >= 3 && y.hits >= 4 && r > 1.4;
            bool masked = changed && key == a.g.key && g.hits >= 7 && g.attacks >= 4 && f.purity > .71 &&
                          f.accuracy < .28 && m > 1.12 && pick.depth > 4.1;
            if(!(growing && changed) && !precise && !masked) continue;
            if(g.hits < 4 || g.novelty < max(.11 * energy, 2 * o.threshold)) continue;
            if(!growing && (!g.root || f.purity < .78)) continue;
            if(!changed && g.score < .48 * a.g.score) continue;
            double pitch = growing ? y.pitch : g.pitch;
            if(abs(pitch - key) > .43 || (growing && abs(g.pitch - y.pitch) > .51)) continue;
            int own = owner(g);
            if(own >= 0) {
                if(abs(held[own].pitch - pitch) > .48 || now - held[own].born < samples(100)) continue;
            } else {
                if(now - retired[key] < samples(46) || g.hits < 5 ||
                   (!g.root && g.hits < 6 && (!growing || !changed)))
                    continue;
                bool conflict = false;
                for(auto& v : held)
                    if(v.id)
                        conflict |= abs(v.pitch - pitch) < 1.6 || Harmonics::multiple(hz(pitch), hz(v.pitch));
                if(conflict || sharedAttack(*this, g)) continue;
            }
            auto& p = buried[key];
            p.hits = now - p.at <= samples(8) && abs(pitch - p.pitch) < .37 ? min(10, p.hits + 1) : 1;
            p.at = now;
            p.pitch = pitch;
            if(p.hits < 2) continue;
            if(own >= 0) {
                int independent = 0;
                for(int h = 1; h <= 12; h++) {
                    if(y.shape[h - 1] < .14 * y.novelty) continue;
                    if(!shared(own, hz(pitch) * h)) independent++;
                }
                if(independent < 2 && !precise) continue;
                if(!precise && pick.depth < 3.25) continue;
                if(now - pick.crest < samples(2) && (k < 2 || !growing || q.accuracy > .12)) continue;
                if(now - held[own].born < samples(220) && q.accuracy > .10 &&
                   (g.novelty < .75 * energy || g.hits < 7 || f.purity < .8))
                    continue;
            } else if(now - pick.crest < samples(2) || (g.novelty < .55 * energy && y.novelty < .27 * energy))
                continue;
            if(!changed && p.hits < 3) continue;
            if(!growing && g.hits < 8 && p.hits < 3 && f.purity < .8) continue;
            g.pitch = own < 0 ? pitch : .6 * held[own].pitch + .4 * pitch;
            g.level = max(y.novelty, .4 * g.novelty);
            g.change = f.purity;
            open(g, own, serial, out, Decisions::Overlap);
            return;
        }
    }

    // Common periods in a chord can line up at a lower root. A fresh
    // series without independent overtones is a poor reason to pre-empt
    // the longer multi-pitch test.
    bool crowded(const Spectrum& sp, const double* x, const Pitch& guess, const Shape& wave, double level,
                 double floor) const {
        if(guess.key() > 50) return false;
        double support = 0;
        for(int order : {5, 7, 11}) support += sq(sp.bin(wave, order).amp());
        if(guess.key() >= 40) return guess.err > .09 && support < sq(.225 * level);
        if(support < sq(.14 * level) || level < 9 * floor) return true;
        if(now - cluster > samples(14) || pick.depth < 8) return false;
        double err = mismatch(x, sp.samples(13), guess.p);
        if(err < .355) return false;
        if(err > .49 && energy > .5 * level) return true;
        return (energy < 1.14 * level || support < sq(.285 * level)) && guess.err > .16;
    }

    Pending bass{};
    Tick trusted = never;
    void lower(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        bool alone = true;
        for(auto& v : held) {
            if(v.id) return;
            if(now - v.last < samples(165)) alone = false;
        }
        if(alone && energy > 6 * o.threshold && pick.depth >= 3.5 && now - lastPick <= samples(26) &&
           now - verified >= samples(120) && now - sounding >= samples(15) &&
           now - pick.crest < samples(23) && energy >= .25 * previous) {
            auto b = low_string::broadband(sp, x);
            if(b.p > 0 && (b.note > b.key() - .06 || b.err < .27) && now - retired[b.key()] > samples(160)) {
                auto wave = cycle(x, b.p);
                auto [level, base, odd, other, lines] = low_string::Orders(sp, wave, .06);
                bool strong = lines >= 10 && level > 18 * o.threshold && pick.depth >= 12 &&
                              mismatch(x, sp.samples(13), b.p) < .50;
                if(!crowded(sp, x, b, wave, level, o.threshold) && (b.err < .4 || strong) && lines >= 8 &&
                   base > .12 * level && base < .90 * level && min(odd, other) > sq(.76 * level) &&
                   level > (b.err < .27 ? 8 : 10) * o.threshold && level > .35 * energy &&
                   strongest > .25 * o.threshold && !fading(x, b.p)) {
                    Group g;
                    g.pitch = b.note;
                    g.key = b.key();
                    g.level = level;
                    open(g, -1, serial, out, Decisions::LowPeriod);
                    return;
                }
            }
        }
        if(energy < 4 * o.threshold || pick.depth < 4.25 || now - lastPick > samples(24) ||
           now - verified < samples(70))
            return;
        if(!alone && (now - lastPick > samples(22) || pick.depth < 9.5 || energy < previous * .55)) return;
        auto q = low_string::body(sp, x);
        if(q.err > .36 || (!alone && q.key() < 40)) return;
        if(q.key() >= 40 && abs(lag.note - q.note) > .48) return;
        if(q.key() < 36 || q.key() > 56 || q.note - q.key() < -.30 || q.note - q.key() > .44 ||
           now - retired[q.key()] < samples(100))
            return;
        auto wave = cycle(x, q.p);
        auto [rmsLevel, base, odd, other, count] = low_string::Orders(sp, wave, .065);
        if(rmsLevel < .34 * energy || energy < .35 * previous) return;
        if(q.key() < 40 && crowded(sp, x, q, wave, rmsLevel, o.threshold)) return;
        if(count < 5 || base < .09 * rmsLevel || min(odd, other) < sq(.45 * rmsLevel)) return;
        if(rmsLevel < 7 * o.threshold || strongest < o.threshold) return;
        if(q.key() >= 40 && (now - pick.crest > samples(22) || q.err > .24 || lag.err > .365 ||
                             pick.depth < 8.5 || fading(x, q.p) || now - lastPick < samples(3) ||
                             abs(lag.note - q.note) > .23 || now - stopped < samples(26)))
            return;
        if(q.key() < 40 && (odd < sq(.86 * rmsLevel) || other < sq(.72 * rmsLevel) ||
                            (base > .78 * rmsLevel && lag.err > .32) || fading(x, q.p)))
            return;
        auto& p = bass;
        bool same = now - p.at <= samples(7) && abs(p.pitch - q.note) < .39;
        p = {now, q.note, same ? min(10, p.hits + 1) : 1};
        if(q.key() < 40) {
            if(q.err > .20 && lag.err > .25 && mismatch(x, sp.samples(13), q.p) > .56) return;
            if(base > rmsLevel && count <= 7) return;
            if(rmsLevel < 10 * o.threshold && lag.err > .18) return;
            if(now - cluster < samples(20) && q.err > .14 && lag.err > .24 && p.hits < 3 && pick.depth > 9)
                return;
            if(p.hits < 2 && (q.err > .20 || abs(lag.note - q.note) > .32 || count < 7)) return;
            if(now - pick.crest < samples(2) && q.err > .17) return;
        } else {
            if(q.err <= .095) trusted = now;
            bool clear = q.err < .09 && lag.err < .195 && now - pick.crest >= samples(6) &&
                         base > .28 * rmsLevel && strongest < .34 * rmsLevel &&
                         now - lastPick >= samples(10) && now - cluster > samples(36);
            if(now - trusted > samples(6) || (p.hits < 2 && !clear)) return;
            if(strongest > .53 * rmsLevel && lag.err > .15) return;
        }
        Group g;
        g.pitch = q.note;
        g.key = q.key();
        g.level = rmsLevel;
        open(g, -1, serial, out, Decisions::LowPeriod);
    }

    // Keep a long bass with the tracker that already owns it while
    // unrelated upper strings arrive. Do not bypass the octave and
    // twelfth separation model or interfere with an existing pair.
    void couple(const Spectrum& sp, const double* x, const Voice* v, int count, Tick u, double floor,
                Batch& out, int& serial, unsigned flags) {
        if((flags & attack::bass) && count == 1 && v[0].pitch < 40 && v[0].onset() == u && lag.err > .055) {
            bool single = true;
            for(auto& h : held)
                if(h.id || h.link) single = false;
            // A nearly even cycle on a new string is consistent with
            // the octave above. Wait for another measurement.
            if(single && sp.bin(v[0].shape, 1).amp() < .17 * v[0].level) {
                double odd = 0;
                for(int j = 1; j < 12; j += 2) odd += sq(sp.bin(v[0].shape, j).amp());
                if(odd < sq(.68 * v[0].level)) return;
            }
        }
        // A tentative waveform can drift before the pair is ready.
        // If the short period still agrees with its starting key,
        // defer the conflicting fit. Keep active bends under their ID.
        if((flags & attack::pair) && count == 2) {
            for(int j = 0; j < count; ++j) {
                if(abs(v[j].pitch - v[j].key) <= .7) continue;
                bool published = false;
                for(auto& h : held)
                    if(h.id && (h.link == v[j].id || h.key == v[j].key || abs(h.pitch - v[j].pitch) < .7))
                        published = true;
                if(!published && abs(lag.note - v[j].key) < .55) return;
            }
        }
        if((flags & attack::heldBass) && count == 2) {
            bool linked = false, settled = false, sameRoot = false;
            const Voice& lowerVoice = v[v[0].pitch > v[1].pitch ? 1 : 0];
            for(auto& h : held)
                if(h.id) {
                    linked |= h.link != 0;
                    if(h.key < 43 && u - h.born > samples(300)) {
                        settled = true;
                        sameRoot |= u - lowerVoice.onset() >= samples(100) && abs(h.pitch - lowerVoice.pitch) < .5;
                    }
                }
            double step = abs(v[0].pitch - v[1].pitch);
            // The short estimator can publish the upper voice before
            // the joint fit is ready. Let the fit take over both voices
            // when the lower period belongs to the actual held bass
            // and the lower waveform has been stable for several cycles.
            bool related = abs(step - 7.02) <= .65 || abs(step - 12) <= .65 || abs(step - 19.02) <= .65;
            int hi = max(v[0].key, v[1].key);
            bool returning = hi >= 0 && hi < 128 && u - retired[hi] < samples(72);
            // A quiet upper string can skip a cycle of repeated
            // picking. A fresh strike over the same steady lower
            // waveform can then return after the short reuse window.
            if(sameRoot && hi >= 0 && hi < 128 && retired[hi] > lowerVoice.onset() &&
               u - retired[hi] < samples(360) && pick.depth > 6 && u - pick.crest < samples(22))
                returning = true;
            for(auto& h : held)
                if(h.id && h.key == hi) {
                    returning = false;
                    // A newly recognised top note and its subharmonic can
                    // arrive in the same fit. Do not restart an established
                    // bass just because that pair is new to the waveform path.
                    if(settled && !linked && u - h.born < samples(125) && !(sameRoot && related)) return;
                }
            if(settled && !linked && !returning && !related) return;
        }
        Rapid::couple(sp, x, v, count, u, floor, out, serial, flags);
    }

    Pending above{};
    // When an established low string obscures the local period, look
    // for the upper series in a second, bass-attenuated observation.
    // The full-band chord and pitch trackers always receive the DI.
    void upper(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        int low = -1, count = 0;
        for(int j = 0; j < 6; j++)
            if(held[j].id) {
                auto& v = held[j];
                if(v.link || v.ensemble || v.handoff != never) return;
                if(v.key < 43 && now - v.born >= samples(240))
                    low = j;
                else
                    count++;
            }
        if(low < 0 || count > 3 || pick.depth < 2.4 || now - pick.crest > samples(30) ||
           energy < 3 * o.threshold)
            return;
        if(now - verified < samples(60)) return;
        // Eighty ms at the maximum internal rate, enough for the
        // 49 ms shift, a 12 ms comparison and one period of E2 or above.
        // The four identical poles work only on this observation.
        double data[960];
        std::copy_n(x - 960, 960, data);
        for(int k = 0; k < 4; k++) {
            double l = 0;
            for(double& v : data) {
                l += .123 * (v - l);
                v -= l;
            }
        }
        auto y = data + 960;
        auto q = search.find(y);
        if(q.key() <= held[low].key + 5 || q.key() > 90 || q.err > .235 || abs(q.note - q.key()) > .44)
            return;
        double recent = rms(y - sp.samples(9), sp.samples(9));
        if(recent < max(1.4 * o.threshold, .045 * energy)) return;
        auto& p = above;
        p.hits = now - p.at <= samples(4) && abs(q.note - p.pitch) < .32 ? min(p.hits + 1, 20) : 1;
        p.at = now;
        p.pitch = q.note;
        if(p.hits < (q.err < .11 ? 2 : 3)) return;
        Group g;
        g.key = q.key();
        g.pitch = q.note;
        int own = owner(g);
        if(own >= 0 && now - held[own].born <= samples(30)) {
            for(int k = 0; k < 6; k++) {
                auto& h = held[k];
                if(!h.id || k == low || now - h.born < samples(38) || now - h.born > samples(215)) continue;
                int gap = sp.samples(19) + int((now - held[own].born) / 4);
                if(gone(sp, y, h, q.note, gap, o.threshold * .45)) close(k, out, Decisions::ClearTail);
            }
            return;
        }
        if(own == low) return;
        // Weak sympathetic resonances can masquerade as a pedal
        // during a scrape. Only give the extra observation permission
        // to open a note over a clearly measurable bass. This does
        // not raise the ordinary threshold for the upper string.
        double w = tau * hz(held[low].pitch) / sp.r;
        double root = bassComponent(sp, x, sp.samples(74) / 3, w).amp();
        if(root < max(4 * o.threshold, .33 * held[low].level)) return;
        int gap = sp.samples(24);
        if(own >= 0) {
            auto& v = held[own];
            auto age = now - v.born;
            if(age < samples(40) || age > samples(258)) return;
            double old = sp.r / hz(v.pitch);
            double shock = 0;
            for(int j = 4; j <= 20; j += 2)
                shock = max(shock, mismatch(y - sp.samples(j), sp.samples(4), old));
            if(shock < .38 || mismatch(y - gap, sp.samples(9), old) > .42) return;
            if(recent < .36 * rms(y - gap, sp.samples(10))) return;
            if(age > samples(118) && pick.depth < 5) return;
        } else {
            if(now - retired[g.key] < samples(32) || fading(y, q.p)) return;
            // A nearly even pair of cycles can borrow the bass
            // partials between them. Wait for an independent odd
            // component before accepting the longer period.
            if(q.err > .075 && mismatch(y, sp.samples(9), q.p * .5) < .42) return;
            for(auto& v : held)
                if(v.id && (now - v.born < samples(38) || abs(v.pitch - g.pitch) < 1.45)) return;
            if(Harmonics::multiple(hz(q.note), hz(held[low].pitch))) {
                double ratio = hz(q.note) / hz(held[low].pitch);
                if(ratio < 3.4 || pick.depth < 3 || q.err > .115 || p.hits < 3) return;
            }
            if(recent < .44 * rms(y - gap, sp.samples(12)) && q.err > .085) return;
        }
        g.level = min(energy, 3 * recent);
        open(g, own, serial, out, Decisions::Upper);
        for(int j = 0; j < 6; j++) {
            auto& v = held[j];
            if(!v.id || j == low || now - v.born < samples(38) || now - v.born > samples(235)) continue;
            if(gone(sp, y, v, q.note, gap, o.threshold * .4)) close(j, out, Decisions::ClearTail);
        }
    }

    // A pluck may follow a much softer pitched fret contact. Require
    // a new edge and a large measured level change for a short restart.
    void landing(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(lag.key() < 40 || lag.key() > 92 || lag.err > .24 || abs(lag.note - lag.key()) > .395 ||
           votes(lag.note, .31, .34) < 3 || pick.depth < 7 || now - pick.crest > samples(24) ||
           energy < 4 * o.threshold || now - retired[lag.key()] < samples(27))
            return;
        int i = one(), count = 0;
        for(auto& h : held) count += h.id != 0;
        if(count > 1 || now - verified < samples(90)) return;
        int gap = sp.samples(25);
        double last = rms(x - gap - sp.samples(10), sp.samples(10));
        double fresh = 0, past = 0;
        for(int j = 0; j < 11; j++) {
            fresh = max(fresh, edges[(turn + 23 - j) % 24]);
            past = max(past, edges[(turn + 11 - j) % 24]);
        }
        if(fresh < 1.65 * o.threshold) return;
        bool strong = now - lastPick < samples(24) && pick.depth >= 8.5;
        if(i >= 0) {
            auto& v = held[i];
            if(v.link || v.ensemble || v.handoff != never || v.key < 40 || now - v.born < samples(30) ||
               now - v.born > samples(285) || abs(v.pitch - v.key) > .64)
                return;
            double distance = abs(lag.note - v.pitch);
            if(lag.key() == v.key) {
                if(!strong || distance > .54 || lastPick - v.born < samples(15) || lag.err > .125 ||
                   now - v.born > samples(110) || pick.depth < 11 || fresh < 2.3 * past ||
                   energy < 1.95 * last || now - lastPick < samples(9))
                    return;
            } else if(!strong) {
                double p = sp.r / hz(v.pitch);
                if(distance < 1.55 || distance > 5.5 || pick.depth < 8.8 || energy < .84 * v.peak ||
                   lag.err > .05 || votes(lag.note, .08, .31) < 3 || now - pick.crest > samples(17) ||
                   mismatch(x - gap, sp.samples(9), p) > .14 || mismatch(x, sp.samples(7), p) < .34)
                    return;
            } else if(distance < .66 || distance > 16 || now - v.born < samples(40))
                return;
        }
        if(i < 0 || held[i].key != lag.key()) {
            if(strong) {
                if(now - lastPick < samples(5) || energy < .5 * previous) return;
                if(i >= 0 && abs(lag.note - held[i].pitch) < 2.45 && lag.err > .025 &&
                   abs(lag.note - lag.key()) > .24)
                    return;
                if(lag.key() < 50) {
                    if(i < 0 && lag.note - lag.key() < -.28 && now - pick.crest > samples(15)) return;
                    if(lag.err > .225 || (lag.err > .16 && votes(lag.note, .28, .36) < 3)) return;
                    auto wave = cycle(x, lag.p);
                    if(sp.bin(wave, 1).amp() < .10 * energy) return;
                    if(i < 0 && crowded(sp, x, lag, wave, rms(wave.data(), 128), o.threshold)) return;
                } else if(lag.err > .1 || votes(lag.note, .16, .27) < 3 || fading(x, lag.p))
                    return;
            } else if(i < 0)
                return;
        }
        Group g;
        g.pitch = lag.note;
        g.key = lag.key();
        g.level = energy;
        bool replaced = i >= 0 && (held[i].key == g.key || gone(sp, x, held[i], g.pitch, gap, o.threshold));
        if(i >= 0 && !replaced && abs(held[i].pitch - g.pitch) < 1.5) return;
        open(g, replaced ? i : -1, serial, out, Decisions::Landing);
    }

    struct ChordFrame {
        int id = 0;
        double root = 0, second = 0;
    };
    std::array<ChordFrame, 64> chordLevel{};
    Tick collapsed = never;
    int declining = 0;
    // A damped chord may leave a very quiet, almost sinusoidal ring.
    // Check the surviving string's own partials against its earlier
    // chord level. Neither a quiet note alone nor a lost neighbour is
    // enough to end it.
    void groupMute(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        if(turn % 4) return;
        int pos = int((turn / 4) % 64);
        auto& current = chordLevel[pos];
        current = {};
        int low = -1, count = 0;
        bool settled = true;
        for(int i = 0; i < 6; i++)
            if(held[i].id) {
                count++;
                if(low < 0 || held[i].pitch < held[low].pitch) low = i;
                settled &= now - held[i].born >= samples(160);
            }
        if(low < 0 || !settled || now - lastPick < samples(160)) {
            collapsed = never;
            return;
        }
        auto& v = held[low];
        if(v.key > 57 || v.link || v.ensemble || v.handoff != never || abs(v.pitch - v.key) > .6 ||
           now - v.born < samples(280)) {
            collapsed = never;
            return;
        }
        auto& ref = chordLevel[(pos + 12) % 64];
        if(count <= 2 && ref.id != v.id) {
            collapsed = never;
            return;
        }
        double f = hz(v.pitch);
        if(shared(low, 2 * f)) {
            collapsed = never;
            return;
        }
        double w = tau * f / sp.r;
        int n = sp.samples(32);
        double a = sp.project(x, n, w).amp() * (2. / (n - 1));
        double b = sp.project(x, n, 2 * w).amp() * (2. / (n - 1));
        if(count >= 3) {
            current = {v.id, a, b};
            collapsed = never;
            return;
        }
        if(a > .40 * ref.root || b > .14 * ref.second || ref.second < .85 * o.threshold ||
           ref.root < 1.25 * o.threshold || energy > max(1.6 * o.threshold, .25 * ref.root)) {
            collapsed = never;
            return;
        }
        if(collapsed == never || declining != v.id) {
            collapsed = now;
            declining = v.id;
        }
        if(count == 1 && now - collapsed >= samples(o.grace)) {
            close(low, out, Decisions::GroupMute);
            collapsed = never;
        }
    }

    // A softer pick can have a clean new period below the level of
    // the note it replaces. Do not require a new peak in the mixture.
    void softer(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(lag.key() < 40 || lag.key() > 88 || lag.err > .285 || abs(lag.note - lag.key()) > .41 ||
           energy < 3.8 * o.threshold || pick.depth < 2.1 || now - pick.crest > samples(22) ||
           now - verified < samples(76) || now - retired[lag.key()] < samples(38))
            return;
        int i = -1;
        for(int j = 0; j < 6; j++)
            if(held[j].id) {
                if(i >= 0) return;
                i = j;
            }
        Group g;
        g.key = lag.key();
        g.pitch = lag.note;
        g.level = energy;
        if(i < 0) {
            if(!(o.rapid & attack::quiet) || now - stopped > samples(25) || now - stopped < samples(2))
                return;
            if(now - lastPick > samples(50) && now - pick.crest > samples(14) &&
               energy < .40 * rms(x - sp.samples(38), sp.samples(10)))
                return;
            if(pick.depth < 2.9 || lag.err > .092 || votes(lag.note, .15, .27) < 3) return;
            if(abs(g.pitch - g.key) > .33 || sp.bin(cycle(x, lag.p), 1).amp() < .23 * energy) return;
            open(g, -1, serial, out, Decisions::Change);
            return;
        }
        if(!(o.rapid & attack::crossing)) return;
        auto& v = held[i];
        auto age = now - v.born;
        if(age < samples(38) || age > samples(118) || v.link || v.ensemble || v.handoff != never ||
           v.key < 40 || abs(v.pitch - v.key) > .52)
            return;
        double diff = abs(lag.note - v.pitch);
        if(diff < 3 && age >= samples(96) && lastPick < v.born && energy < .8 * v.peak) return;
        if(diff < 1.6 || diff > 15 || votes(lag.note, .36, .32) < 3) return;
        if(now - pick.crest < samples(3) || now - lastPick < samples(6)) return;
        if(lag.err > .24 && votes(lag.note, .3, .34) < 4) return;
        int gap = sp.samples(35);
        double p = sp.r / hz(v.pitch);
        if(mismatch(x - gap, sp.samples(9), p) > .27 || mismatch(x, sp.samples(7), p) < .29) return;
        if(energy < .23 * rms(x - gap - sp.samples(10), sp.samples(10))) return;
        if(lag.err > .16 && lag.key() > 55) return;
        if(pick.depth < 4 && lag.err > .245) return;
        auto wave = cycle(x, lag.p);
        if(sp.bin(wave, 1).amp() < .13 * energy) return;
        if(!gone(sp, x, v, lag.note, gap, o.threshold)) return;
        open(g, i, serial, out, Decisions::Change);
    }

    // Use the same local level scale for isolated attacks, whichever
    // pitch test finished first. Leave overlapping and paired attacks
    // at their independently attributed levels. No effect on tracking.
    void dynamics(const Spectrum& sp, const double* x, Batch& out) const {
        int i = one();
        if(i < 0) return;
        auto& v = held[i];
        if(v.born != now || v.link || v.ensemble || v.key < 40) return;
        double period = sp.r / hz(v.pitch);
        int cycles = max(1, rnd(sp.samples(8) / period));
        int n = rnd(cycles * period);
        double mag = rms(x - n, n);
        for(int j = 0; j < out.n; j++) {
            auto& e = out.e[j];
            if(e.kind != On || e.id != v.id) continue;
            e.amount = velocity(mag);
        }
    }

    // A new upper attack can leave a plausible common period after a
    // lower string stops. Require separate losses of its own first two
    // partials and level. Only consider this while other notes continue.
    void buriedEnd(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        if(turn % 2) return;
        int low = -1, young = -1, count = 0;
        for(int i = 0; i < 6; i++)
            if(held[i].id) {
                if(low < 0 || held[i].pitch < held[low].pitch) low = i;
                if(young < 0 || held[i].born > held[young].born) young = i;
                count++;
            }
        if(count < 3 || now - held[young].born > samples(210)) return;
        auto& root = held[low];
        if(root.key >= 40 && root.key <= 58 && !root.ensemble && !root.link && root.handoff == never &&
           now - root.born >= samples(205) && root.level < .71 * root.peak &&
           abs(root.pitch - root.key) < 1.5) {
            int n = sp.samples(32), gap = sp.samples(105);
            double w = tau * hz(root.pitch) / sp.r;
            auto level = [&](int delay, int h) {
                return sp.project(x - delay, n, w * h).amp() * (2. / (n - 1));
            };
            double before = level(gap, 1);
            if(before > max(6 * o.threshold, .42 * root.peak) && level(0, 1) < .14 * before) {
                double second = level(gap, 2);
                if(second > max(5 * o.threshold, .5 * root.peak) && level(0, 2) < .49 * second) {
                    close(low, out, Decisions::ClearTail);
                    return;
                }
            }
        }
        auto& current = held[young];
        auto age = now - current.born;
        if(count != 3 || age < samples(18) || age > samples(52) || current.link || current.ensemble ||
           current.handoff != never || lag.err > .085 || abs(lag.note - current.pitch) > .31 ||
           pick.depth < 3)
            return;
        for(int i = 0; i < 6; i++)
            if(i != young && i != low && held[i].id) {
                auto& v = held[i];
                if(v.key < 43 || v.link || v.ensemble || v.handoff != never ||
                   v.level > .35 * current.level || now - v.born < samples(145) ||
                   now - v.born > samples(305))
                    return;
                // Longest access uses 52+74+19 ms and one period,
                // within the 2048-sample doubled history at either rate.
                int gap = int(age / 4) + sp.samples(74);
                if(departed(sp, x, v.pitch, lag.note, gap, o.threshold, true))
                    close(i, out, Decisions::ClearTail);
            }
    }

    // Preserve the Rapid order for its existing decisions. Check tails
    // before admitting further entries, with velocity finalized last.
    void step(const Spectrum& sp, const double* x, Tick end, const Options& o, Batch& out, int& serial) {
        Rapid::step(sp, x, end, o, out, serial);
        if(o.rapid & attack::separate) {
            clear(sp, x, o, out);
            buriedEnd(sp, x, o, out);
        }
        if(o.rapid & (attack::repeat | attack::change)) fresh(sp, x, o, out, serial);
        if(o.rapid & attack::mixed) mixed(o, out, serial);
        if(o.rapid & attack::bass) lower(sp, x, o, out, serial);
        if(o.rapid & attack::upper) upper(sp, x, o, out, serial);
        if(o.rapid & attack::landing) landing(sp, x, o, out, serial);
        if(o.rapid & attack::mute) groupMute(sp, x, o, out);
        if(o.rapid & (attack::quiet | attack::crossing)) softer(sp, x, o, out, serial);
        if(o.rapid & attack::dynamics) dynamics(sp, x, out);
    }
};
} // namespace pitch
