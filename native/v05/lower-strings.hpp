#pragma once
#include "articulate.hpp"

namespace pitch {
// Evidence for established, lower guitar strings in the mixed DI. This
// class uses the same owner and channels as the rest of the tracker.
struct LowerStrings : Articulate {
    void reset() {
        Articulate::reset();
        rootPeriod = {};
        rivalPeriod = never;
    }

    // G2 through the fret below A3 can provide a second observation of
    // the upper line. Establish the string alone, using its actual period.
    // Remember this attribution briefly across a re-pick of the same key.
    // That memory cannot create a note. The old ID always ends first.
    void rememberLower() {
        for(auto& h : held) {
            if(!h.id || h.key < 43 || h.key >= 57 || h.ensemble || h.fromChord || h.handoff != never)
                continue;
            if(h.key == baseKey && now - lastBase < samples(80) && now - h.born >= samples(24) &&
               abs(h.pitch - h.key) < .51)
                h.independent = true;
            if(!h.independent && now - h.born < samples(245)) continue;
            bool only = true;
            for(auto& v : held)
                if(v.id && v.id != h.id) {
                    only = false;
                    if(v.pitch > h.pitch + 3.5 && (v.born - h.born >= samples(200) || h.independent))
                        h.higher = max(v.born, h.higher);
                }
            if(only && h.loss == never && abs(lag.note - h.pitch) < .42 && lag.err < .115)
                h.independent = true;
            if(h.independent) {
                baseKey = h.key;
                lastBase = now;
            }
        }
    }

    bool observeLower(const Held& h) const {
        return h.id && now - h.born >= samples(116) && h.independent && !h.link && !h.ensemble &&
               h.handoff == never && now - h.higher <= samples(240);
    }

    // The upper attack can mask a break on a ringing string. Check that
    // the first three orders of the latter returned together. Recover
    // velocity from their measured energy, separately from phase evidence.
    void restrikeLower(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        for(int i = 0; i < 6; i++) {
            auto& h = held[i];
            if(!observeLower(h)) continue;
            int n = sp.samples(52) / 3, d = sp.samples(12);
            double base = tau * hz(h.pitch) / sp.r;
            double power = 0, value = 0;
            int votes = 0;
            for(int k = 1; k <= 3; k++) {
                double w = k * base;
                auto a = bassComponent(sp, x, n, w);
                if(a.amp() < max(.105 * energy, 2.45 * o.threshold)) break;
                auto b = bassComponent(sp, x - d, n, w);
                if(a.amp() < 1.23 * b.amp()) break;
                double phase = wrap((a * b.conj()).phase() - w * d) / (w * d);
                if(abs(phase) > (k == 1 ? .047 : .030)) break;
                auto c = bassComponent(sp, x - 2 * d, n, w).amp();
                if(a.amp() < (k == 1 ? 1.19 : 1.67) * c) break;
                if(k == 3 && a.amp() < 1.38 * bassComponent(sp, x - 5 * d, n, w).amp()) break;
                ++votes;
                power += a.power();
                value += phase;
            }
            if(votes != 3 || power < .28 * sq(energy)) continue;
            Group g;
            g.key = h.key;
            g.pitch = h.pitch + clip(.36 * 12 * std::log2(1 + value / 3), -.18, .18);
            g.level = std::sqrt(.5 * power);
            g.hits = 3;
            open(g, i, serial, out, Decisions::Pluck);
            return;
        }
    }

    // Only accelerate a mute when the lower fundamental has fallen
    // sharply with independent corroboration. During a bend or at an
    // ambiguous edge, let the normal release and pitch evidence decide.
    void dampLower(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        for(int i = 0; i < 6; i++) {
            auto& h = held[i];
            if(!observeLower(h)) {
                h.dipStart = never;
                continue;
            }
            int n = sp.samples(52) / 3, d = sp.samples(12);
            double w = tau * hz(h.pitch) / sp.r;
            double a = bassComponent(sp, x, n, w).amp();
            auto e = bassComponent(sp, x - 4 * d, n, w);
            if(abs(h.pitch - h.key) < .82 && e.amp() >= max(3.5 * o.threshold, .18 * h.peak) &&
               a < .48 * e.amp()) {
                auto f = bassComponent(sp, x - 5 * d, n, w);
                double other = bassComponent(sp, x - 4 * d, n, 2 * w).amp();
                if((other > 3 * o.threshold && bassComponent(sp, x, n, 2 * w).amp() < .31 * other) ||
                   (a < .34 * e.amp() && e.amp() > .68 * f.amp() && e.amp() < 1.4 * f.amp() &&
                    abs(wrap((e * f.conj()).phase() - w * d)) < .023 * w * d)) {
                    if(h.dipStart == never) h.dipStart = now;
                    if(now - h.dipStart >= samples(max(12, o.grace))) close(i, out, Decisions::Decay);
                    continue;
                }
            }
            h.dipStart = never;
        }
    }

    // An early estimate in the lowest register needs a full low period
    // plus a short comparison. Normalise the level and first difference
    // over rolling 2.7 ms windows so a steep attack cannot dominate both.
    struct PulseEvidence {
        double pitch = 0, score = 0, margin = 0, body = 0, slope = 0;
    };
    // Same delay search for the rolling estimate and a local edge.
    // Each lane evaluates a neighbouring delay, in sample order. The final
    // vector may read up to three zeroes beyond the last useful delay.
    static PulseEvidence shortPulse(const Spectrum& sp, const double* x, double floor, double width = 0) {
        constexpr int lanes = 4;
        bool edge = width > 0;
        int last = int(std::ceil(sp.r / hz(34.75)));
        int n = sp.samples(edge ? width : 8.4), w = sp.samples(2.7);
        if(n + last + lanes > 384 || last + lanes >= 256) return {};
        double body[384], slope[384];
        if(edge) {
            for(int j = 0; j < n + last + 1; ++j) {
                body[j] = x[-1 - j];
                slope[j] = body[j] - x[-2 - j];
            }
        } else {
            double minimum = sq(.75 * floor) * w, slopeMinimum = sq(.25 * floor) * w;
            double a = minimum, b = slopeMinimum;
            for(int j = 1; j <= w; j++) {
                a += sq(x[-j]);
                b += sq(x[-j] - x[-j - 1]);
            }
            for(int j = 0; j < n + last + 1; j++) {
                double y = x[-1 - j], d = y - x[-2 - j], z = x[-1 - j - w];
                body[j] = y / std::sqrt(max(a, minimum));
                slope[j] = d / std::sqrt(max(b, slopeMinimum));
                a += sq(z) - sq(y);
                b += sq(z - x[-2 - j - w]) - sq(d);
            }
        }
        for(int j = n + last + 1; j < n + last + lanes; ++j) body[j] = slope[j] = 0;
        double u = 0, v = 0;
        for(int j = 0; j < n; j++) {
            u += sq(body[j]);
            v += sq(slope[j]);
        }
        if(edge && (u < sq(4 * floor) * n || v < sq(.3 * floor) * n)) return {};
        double scores[256], x0[256], x1[256];
        scores[0] = 0;
        double minimum = edge ? 1.e-15 : 1.e-17;
        for(int k = 4; k <= last + 1; k += lanes) {
            double p[lanes]{}, q[lanes]{}, h[lanes]{}, t[lanes]{};
            for(int j = 0; j < n; ++j) {
                for(int i = 0; i < lanes; ++i) {
                    double y = body[j + k + i], z = slope[j + k + i];
                    p[i] += sq(y);
                    q[i] += sq(z);
                    h[i] += body[j] * y;
                    t[i] += slope[j] * z;
                }
            }
            for(int i = 0; i < lanes; ++i) {
                x0[k + i] = h[i] / std::sqrt(p[i] * u + minimum);
                x1[k + i] = t[i] / std::sqrt(q[i] * v + minimum);
                scores[k + i] =
                    edge ? .56 * x0[k + i] + .44 * x1[k + i] : .51 * x0[k + i] + .49 * x1[k + i];
            }
        }
        auto peak = [&](int k) { return scores[k] > scores[k - 1] && scores[k] >= scores[k + 1]; };
        int best = 0;
        for(int k = edge ? max(5, int(sp.r / hz(37))) : 5; k <= last; ++k)
            if(peak(k) && scores[k] > scores[best]) best = k;
        if(!best || best < int(sp.r / hz(40))) return {};
        if(edge && (x1[best] < .26 || scores[best] < .48)) return {};
        double rival = 0;
        for(int k = 5; k <= last; k++)
            if(peak(k) && abs(k - best) > (edge ? 5 : 6)) rival = max(rival, scores[k]);
        double p = best + parabola(scores[best - 1], scores[best], scores[best + 1]);
        return {midi(sp.r / p), scores[best], scores[best] - rival, x0[best], x1[best]};
    }

    // If a full period of the transient is visible, compare both edges.
    // Peaks must be behind us and a substantial earlier signal must exist.
    bool shortEdge(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(now <= pick.crest || now - pick.crest > samples(26) ||
            now - lastPick < samples(2) || energy < 9 * o.threshold || pick.depth < 5)
            return false;
        // Three consistent periods elsewhere are stronger evidence than
        // the local match of two short edges.
        if(lag.note > 37 && votes(lag.note, .34, .34) >= 3) return false;
        double recent = rms(x - sp.samples(6), sp.samples(6));
        double before = rms(x - sp.samples(21), sp.samples(6));
        if(before < max(3.5 * o.threshold, .23 * recent)) return false;
        auto a = shortPulse(sp, x, o.threshold, 2);
        if(a.pitch < 35.62 || a.pitch > 36.59 || a.score < .61 || a.margin < -.045) return false;
        auto b = shortPulse(sp, x, o.threshold, 3.5);
        if(b.pitch < 35.62 || b.pitch > 36.59 || abs(a.pitch - b.pitch) > .32 || b.margin < -.045 ||
           max(a.margin, b.margin) < .07 || min(a.slope, b.slope) < .31)
            return false;
        double pitch = .5 * (a.pitch + b.pitch);
        double p = sp.r / hz(pitch);
        auto wave = cycle(x, p);
        auto [level, base, odd, other, count] = low_string::Orders(sp, wave, .065);
        if(count < 8 || base < .12 * level || base > .83 * level || min(odd, other) < sq(.78 * level) ||
           level < max(.32 * energy, 7 * o.threshold) || sp.bin(wave, 3).amp() < .41 * level)
            return false;
        if(mismatch(x, sp.samples(12), .5 * p) < .96 || mismatch(x, sp.samples(12), p) > .64) return false;
        double ind = 0;
        for(int k : {5, 7, 11, 13}) ind += sp.bin(wave, k).power();
        if(ind < sq(.24 * level)) return false;
        Group g;
        g.key = 36;
        g.pitch = clip(36. + .6 * (pitch - 36.), 36., 36.4);
        g.level = level;
        g.hits = count;
        g.change = a.score;
        g.novelty = a.margin;
        open(g, -1, serial, out, Decisions::LowAttack);
        return true;
    }

    // Only C2 (36, 65.41 Hz) may use this shorter start. Preserve the
    // regular estimator for other pitches, fresh changes and chords.
    Pending rootPeriod{};
    Tick rivalPeriod = never;
    void earlyLow(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(energy < 7 * o.threshold || now - lastPick > samples(26) || pick.depth < 3.5 ||
           now - verified < samples(140) || now - sounding < samples(21) || strongest < .5 * o.threshold)
            return;
        int prev = -1;
        for(int i = 0; i < 6; ++i) {
            auto& v = held[i];
            if(!v.id) {
                if(now - v.last < samples(165)) return;
                continue;
            }
            if(prev >= 0 || v.key != 36 || v.link || v.ensemble || v.handoff != never || v.fromChord ||
               now - v.born < samples(270) || now - sounding > samples(58) ||
               energy < max(20 * o.threshold, 6 * v.level))
                return;
            prev = i;
        }
        auto t = shortPulse(sp, x, o.threshold);
        // A recent longer-window estimate favouring an adjacent fret
        // rules out the short C2 window, even on a passing match.
        if(t.pitch > 36.67 && t.pitch < 38.5 && t.score >= .50 && t.body > .48 && t.slope > .28)
            rivalPeriod = now;
        if(now - rivalPeriod <= samples(8)) return;
        if(prev < 0 && (t.pitch < 36.5 || t.score < .48) && shortEdge(sp, x, o, out, serial)) return;
        bool strongPulse = t.score >= .57 && t.slope >= .41 && t.body > .6 && t.pitch < 36.5 &&
                           now - rootPeriod.at <= samples(6) && abs(t.pitch - rootPeriod.pitch) < .34;
        if(t.score < .485 || (!strongPulse && t.margin < .025) || t.body < .35 || t.slope < .28 ||
           t.pitch < 35.52 || t.pitch > 36.67)
            return;
        double p = sp.r / hz(t.pitch);
        auto wave = cycle(x, p);
        auto [level, base, odd, other, count] = low_string::Orders(sp, wave, .065);
        if(level < 7 * o.threshold || level < .25 * energy || base < .126 * level || base > .80 * level ||
           count < 8)
            return;
        if(odd < sq(.81 * level) || other < sq(.76 * level)) return;
        // Require odd-order support and opposing half cycles before
        // treating this as C2. These reject octave harmonics and short clicks.
        if(sp.bin(wave, 3).power() < sq(.46 * level)) return;
        if(mismatch(x, sp.samples(12), .5 * p) < 1.02) return;
        double independent = 0;
        for(int j : {5, 7, 11, 13}) independent += sp.bin(wave, j).power();
        if(independent < sq(.265 * level)) return;
        bool same = now - rootPeriod.at <= samples(6) && abs(rootPeriod.pitch - t.pitch) < .34;
        double center = (t.pitch + rootPeriod.pitch) * .5;
        rootPeriod = {now, t.pitch, same ? min(6, rootPeriod.hits + 1) : 1};
        // Count distinct observations before admitting the first event.
        bool agree = strongPulse && prev < 0 && independent >= sq(.55 * level) &&
                     mismatch(x, sp.samples(12), p) < .63 && mismatch(x, sp.samples(12), .5 * p) > 1.12;
        if(!same || t.score < .495 || (!agree && t.margin < .054) || t.slope < .315) return;
        double error = mismatch(x, sp.samples(12), p);
        if(error > .66 && (t.slope < .46 || (rootPeriod.hits < 3 && independent < sq(.45 * level)))) return;
        if(t.pitch > 36.45 && (t.score < .535 || t.slope < .345 || t.margin < .09)) return;
        if(prev >= 0 && (t.score < .51 || t.margin < .1 || t.slope < .32)) return;
        Group g;
        g.pitch = clip(36. + .6 * (center - 36.), 36., 36.4);
        g.key = 36;
        g.level = level;
        g.change = t.score;
        g.novelty = t.margin;
        g.hits = count;
        open(g, prev, serial, out, Decisions::LowAttack);
    }
};
} // namespace pitch
