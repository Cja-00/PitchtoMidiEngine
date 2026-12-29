#pragma once
#include "bass-pair.hpp"

namespace pitch {
struct Transitions : BassPair {
    // A rapid change can sound like a two-note hold in the long
    // spectrum. Test just the older voice while the newer pitch
    // accounts for the local period. Established independent tones
    // continue through the long-term motion and sustain checks.
    void fadingString(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        if(turn % 3 != 1 || lag.err > .11 || energy < o.threshold * 2.5 || now - lastPick < samples(35))
            return;
        int older = -1, newer = -1;
        for(int i = 0; i < 6; ++i)
            if(held[i].id) {
                auto& v = held[i];
                if(v.ensemble || v.fromChord || v.handoff != never || abs(v.pitch - v.key) > .75) return;
                if(older < 0)
                    older = i;
                else if(newer >= 0)
                    return;
                else if(v.born < held[older].born) {
                    newer = older;
                    older = i;
                } else
                    newer = i;
            }
        if(newer < 0) return;
        auto& a = held[older];
        auto& b = held[newer];
        // A returning bass underneath a ringing neighbour is a re-pick.
        // Earlier evidence for both pitches rules out a simple change.
        if(retired[b.key] >= a.born) return;
        if(b.born - a.born < samples(31) || b.born - a.born > samples(225) || now - b.born > samples(300) ||
           now - b.born < samples(14) || now - a.born < samples(81) || abs(lag.note - b.pitch) > .47 ||
           abs(a.pitch - b.pitch) < 2.55 || b.key < 35)
            return;
        int n = sp.samples(25), d = sp.samples(48);
        if(n > 320) return;
        double old = hz(a.pitch), fresh = hz(lag.note), p = sp.r / fresh;
        int multiple = rnd(old / fresh);
        if(multiple >= 2 && multiple <= 8 && abs(12 * std::log2(old / (multiple * fresh))) <= .66) {
            // The higher string's orders coincide with harmonics of
            // the lower one. Require a large drop in at least two of
            // them. Never end a voice on the fundamental alone.
            int losses = 0;
            double before = 0, lost = 0;
            for(int j = 2; j <= 8 && j * old < 3500; ++j) {
                double w = tau * j * old / sp.r;
                double a0 = sp.project(x - d, n, w).amp() * 2. / (n - 1);
                if(a0 < max(1.50 * o.threshold, .082 * a.peak)) continue;
                double a1 = sp.project(x, n, w).amp() * 2. / (n - 1);
                before += sq(a0);
                if(a1 <= .32 * a0) {
                    losses++;
                    lost += sq(a0);
                }
            }
            if(losses < 2 || lost < max(sq(max(.30 * a.peak, 3.4 * o.threshold)), .38 * before)) return;
        } else {
            // Remove the newer period on both sides of the putative
            // stop. Omit near-null orders and restore the gain elsewhere.
            double y[320], z[320];
            for(int k = -n; k < 0; k++) {
                y[k + n] = x[k] - linear(x, k - p);
                z[k + n] = x[k - d] - linear(x, k - d - p);
            }
            int seen = 0;
            double before = 0, after = 0, body = 0;
            for(int j = 1; j <= 7 && j * old < 3200; ++j) {
                double w = tau * j * old / sp.r;
                double gain = 2 * abs(std::sin(.5 * w * p));
                if(gain < .70) continue;
                double m = 2. / (gain * (n - 1));
                double earlier = sp.project(z + n, n, w).amp() * m;
                double current = sp.project(y + n, n, w).amp() * m;
                before += sq(earlier);
                after += sq(current);
                if(j <= 2) body += sq(earlier);
                if(earlier > max(1.3 * o.threshold, .075 * a.peak) && current < .28 * earlier) ++seen;
            }
            if(!seen || before < sq(max(.42 * a.peak, 3 * o.threshold)) || body < .15 * before ||
               after > .056 * before)
                return;
        }
        b.link = 0;
        b.loss = never;
        close(older, out, Decisions::Decay);
    }

    // A strong upper note and a new lower one a fifth apart can
    // share the period of a missing bass. Subtract the older period
    // before measuring the new one. Require several new independent
    // partials and keep the older ID available to the release path.
    void beneathString(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(lag.err > .25 || lag.note < 35.5 || lag.note > 55.48 || pick.depth < 3.15 ||
           now - pick.crest < samples(4) || now - pick.crest > samples(30) || energy < 6 * o.threshold ||
           now - verified < samples(94))
            return;
        int i = one();
        if(i < 0) return;
        auto& v = held[i];
        if(v.link || v.handoff != never || v.ensemble || v.fromChord || now - v.born < samples(48) ||
           v.key < 44 || abs(v.pitch - v.key) > .52 || v.pitch < lag.note + 3.5)
            return;
        int width = search.width;
        if(width > 384) return;
        int gap = sp.samples(38);
        double p = sp.r / hz(v.pitch);
        double residual[384], prior[384];
        for(int j = -width; j < 0; ++j) {
            residual[width + j] = x[j] - linear(x, j - p);
            prior[width + j] = x[j - gap] - linear(x, j - gap - p);
        }
        const double* y = residual + width;
        auto q = search.find(y);
        if(q.err > .17 || q.key() < 36 || q.key() > 55 || q.note > v.pitch - 3.5 ||
           abs(q.note - q.key()) > .37 || now - retired[q.key()] < samples(86) ||
           min(abs(q.note - lag.note), abs(q.note - lag.note - 12)) > .39)
            return;
        if(q.key() >= 43 && abs(q.note - lag.note) < .42 && now - pick.crest < samples(15)) return;
        int n = sp.samples(q.key() <= 42 ? 20 : 15);
        if(n > width) return;
        double power = 0, odd = 0, third = 0, root = 0, base = hz(q.note);
        int growing = 0;
        for(int j = 1; j <= 10 && base * j < 3400; j++) {
            double w = tau * j * base / sp.r;
            double scale = 2 * abs(std::sin(.5 * w * p));
            if(scale < .72) continue;
            double m = 2. / (scale * (n - 1));
            double a = sp.project(y, n, w).amp() * m;
            if(a < max(.048 * energy, 1.5 * o.threshold)) continue;
            double b = sp.project(prior + width, n, w).amp() * m;
            if(a < 2. * b) continue;
            if(j == 1) root = a;
            power += sq(a);
            if(j % 2) odd += sq(a);
            if(j % 3) third += sq(a);
            ++growing;
        }
        if(growing < 4 || root < max(.14 * std::sqrt(power), 2.5 * o.threshold) ||
           min(odd, third) < .18 * power || power < sq(.47 * energy))
            return;
        Group g;
        g.key = q.key();
        g.pitch = q.note;
        g.level = std::sqrt(.5 * power);
        g.hits = growing;
        g.root = root;
        open(g, -1, serial, out, Decisions::Resolution);
    }
};
} // namespace pitch
