#pragma once
#include "lower-strings.hpp"

namespace pitch {
// Reconcile the ordinary joint and waveform decisions only when
// there is evidence from the mixed signal of an established low string.
struct BassPair : LowerStrings {
    struct Confirmation {
        Tick at = never;
        int id = 0, hits = 0;
    } returningOctave{}, pairSeries[2]{};
    Tick recentBass = never;
    void reset() {
        LowerStrings::reset();
        recentBass = never;
        returningOctave = {};
        std::fill_n(pairSeries, 2, Confirmation{});
    }

    // When a low re-pick is hidden under an octave or twelfth the
    // ordinary onset can belong to the upper member. Require a gap
    // on the fundamental followed by growth outside both families
    // of shared harmonics. Never assign that growth to the upper ID.
    void lowAgain(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(now - recentBass > samples(72) || now - lastPick > samples(84) || lag.err > .29 ||
           abs(lag.note - 36) > .48 || energy < 4 * o.threshold)
            return;
        int slot = -1, high = -1;
        for(int i = 0; i < 6; i++)
            if(held[i].id) {
                auto& v = held[i];
                if(v.fromChord || v.handoff != never) return;
                if(v.key == 36 && now - v.born > samples(180) && !v.ensemble)
                    slot = i;
                else if((v.key == 48 || v.key == 55) && high < 0 && now - v.born < samples(152))
                    high = i;
                else
                    return;
            }
        if(slot < 0 && now - retired[36] > samples(70)) return;
        int n = sp.samples(36) / 3, d = sp.samples(28), back = sp.samples(76);
        double w = tau * hz(36) / sp.r;
        double a = bassComponent(sp, x, n, w).amp(), b = bassComponent(sp, x - d, n, w).amp();
        if(a < 4 * o.threshold) return;
        double prior = bassComponent(sp, x - back, n, w).amp();
        bool ordinary = a >= 1.75 * b && b <= .64 * prior;
        if(!ordinary) {
            if(high < 0 || lag.err > .16 || now - held[high].born > samples(90) ||
               now - lastPick > samples(82))
                return;
            double trough = bassComponent(sp, x - sp.samples(40), n, w).amp();
            for(int wait : {14, 20, 34})
                trough = min(trough, bassComponent(sp, x - sp.samples(wait), n, w).amp());
            if(a < 1.5 * trough || trough > .55 * prior) return;
        }
        double power = 0, old = 0;
        int growing = 0;
        for(int k : {5, 7, 11, 13}) {
            auto z = bassComponent(sp, x, n, w * k);
            auto p = bassComponent(sp, x - d, n, w * k);
            power += z.power();
            old += p.power();
            if(z.amp() < max(2.5 * o.threshold, 1.7 * p.amp())) continue;
            int span = sp.samples(8);
            auto u = bassComponent(sp, x - span, n, w * k);
            if(abs(wrap((z * u.conj()).phase() - w * k * span)) < .034 * w * k * span) ++growing;
        }
        if(!ordinary || growing < 2 || power < max(sq(5 * o.threshold), 3.24 * old)) {
            if(high < 0 || lag.err > .16 || growing < 1 || power < sq(5 * o.threshold)) return;
            int k = held[high].key == 48 ? 3 : 2;
            auto z = bassComponent(sp, x, n, w * k);
            if(z.amp() < max(12 * o.threshold, 1.75 * bassComponent(sp, x - d, n, w * k).amp())) return;
            int span = sp.samples(8);
            auto u = bassComponent(sp, x - span, n, w * k);
            if(abs(wrap((z * u.conj()).phase() - w * k * span)) > .061 * w * k * span) return;
            power += z.power();
            growing++;
        }
        Group g;
        g.key = 36;
        g.pitch = lag.note;
        g.hits = growing + 1;
        g.level = std::sqrt(.5 * (sq(a) + power));
        g.change = a / max(b, o.threshold);
        int m = open(g, slot, serial, out, Decisions::LowAttack);
        if(m >= 0) {
            if(high >= 0 && !held[high].ensemble) held[high].combined = true;
        }
    }

    // A re-picked low C can disappear behind the front of a stronger
    // upper note. Require both ordinary and locally normalised periods.
    // If the old ID is still sounding, also require a broken fundamental
    // and renewed independent orders outside both upper series.
    void returnBass(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        int k = 0, slot = -1;
        for(auto& h : held)
            if(h.id) {
                if(h.key == 36 && now - h.born >= samples(180) && abs(h.pitch - h.key) < .55) {
                    recentBass = now;
                    slot = int(&h - held);
                    continue;
                }
                if(h.key < 46 || h.ensemble || h.fromChord || h.handoff != never || ++k > 1) return;
            }
        if(now - recentBass > samples(62) || (slot < 0 && now - retired[36] > samples(60)) ||
           now - lastPick > samples(36) || pick.depth < 5 || energy < 6 * o.threshold || lag.err > .255 ||
           abs(lag.note - 36) > .48)
            return;
        auto wave = cycle(x, lag.p);
        auto [level, base, odd, other, count] = low_string::Orders(sp, wave, .065);
        if(base < .12 * level || base > .92 * level || min(odd, other) < sq(.48 * level) || count < 7 ||
           level < max(8 * o.threshold, .35 * energy))
            return;
        auto q = shortPulse(sp, x, o.threshold);
        if(q.score < .51 || q.slope < .32 || abs(q.pitch - lag.note) > .44 || q.margin < .06) return;
        if(slot >= 0) {
            auto& h = held[slot];
            int n = sp.samples(36) / 3, d = sp.samples(48);
            double w = tau * hz(h.pitch) / sp.r;
            auto a = bassComponent(sp, x, n, w), b = bassComponent(sp, x - d, n, w);
            auto c = bassComponent(sp, x - 2 * d, n, w);
            if(a.amp() < max(2 * o.threshold, .058 * level) || b.amp() < o.threshold ||
               c.amp() < o.threshold)
                return;
            auto old = b * b * c.conj() * (1. / (b.amp() * c.amp()));
            if((a - old).amp() < .37 * (a.amp() + b.amp())) return;
            double fresh = 0, past = 0;
            for(int j : {5, 7}) {
                fresh += bassComponent(sp, x, n, w * j).power();
                past += bassComponent(sp, x - d, n, w * j).power();
            }
            if(fresh < max(sq(.12 * level), 2 * past)) return;
            if(k) {
                // An octave pick can leak into the short fundamental estimate.
                // Keep a still-coherent lower voice on a longer observation.
                int full = sp.samples(52) / 3;
                auto z = bassComponent(sp, x, full, w);
                auto u = bassComponent(sp, x - d, full, w);
                auto y = bassComponent(sp, x - 2 * d, full, w);
                if(min(u.amp(), y.amp()) > 1.5 * o.threshold) {
                    auto predicted = u * u * y.conj() * (1. / (u.amp() * y.amp()));
                    if((z - predicted).amp() < .22 * (z.amp() + u.amp())) return;
                }
            }
        }
        Group g;
        g.pitch = lag.note;
        g.key = 36;
        g.level = level;
        g.change = q.score;
        g.hits = count;
        open(g, slot, serial, out, Decisions::LowAttack);
    }

    // The fifth, seventh and eleventh harmonics give a reference for
    // attack brightness. At a new octave or twelfth three consecutive
    // orders of that upper note must stand out and advance coherently.
    // The sixth harmonic alone cannot distinguish the two hypotheses.
    void aboveBass(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(now - recentBass > samples(78) || energy < 7 * o.threshold || now - lastPick > samples(62))
            return;
        int low = -1;
        for(auto& h : held)
            if(h.id) {
                if(h.key != 36 || low >= 0 || h.fromChord || h.ensemble || now - h.born > samples(48) ||
                   abs(h.pitch - 36) > .5)
                    return;
                low = int(&h - held);
            }
        if(low < 0) return;
        int n = sp.samples(36) / 3, d = sp.samples(8);
        double w = tau * hz(held[low].pitch) / sp.r, level[13]{}, err[13]{}, pre[13]{};
        for(int k = 1; k <= 12; k++) {
            auto a = bassComponent(sp, x, n, k * w), b = bassComponent(sp, x - d, n, k * w);
            err[k] = wrap((a * b.conj()).phase() - k * w * d) / (k * w * d);
            level[k] = a.amp();
            pre[k] = b.amp();
        }
        double lowPower = sq(level[1]) + sq(level[2]) + sq(level[3]);
        double unshared = sq(level[5]) + sq(level[7]) + sq(level[11]);
        if(lowPower < sq(6 * o.threshold) || level[1] < 1.4 * o.threshold) return;
        for(int h = 2; h <= 3; h++) {
            int key = h == 2 ? 48 : 55; // C3 or G3, above C2.
            if(now - retired[key] < samples(130)) continue;
            double body = 0, phase = 0;
            int lines = 0;
            for(int j = 2; j <= 4; j++) {
                int k = j * h;
                if(level[k] < 1.5 * o.threshold || level[k] < .067 * std::sqrt(lowPower) ||
                   sq(level[k]) < .10 * unshared || pre[k] < .34 * level[k] || abs(err[k]) > .024)
                    continue;
                body += sq(level[k]);
                phase += err[k];
                lines++;
            }
            if(lines < 3 || body < max(.105 * lowPower, 3. * unshared) || level[h] < 2.5 * o.threshold)
                continue;
            double difference = h == 2 ? sq(level[4]) + sq(level[8]) : sq(level[9]) + sq(level[12]);
            double rival = h == 2 ? sq(level[9]) + sq(level[12]) : sq(level[4]) + sq(level[8]);
            if(difference < .24 * body || difference < rival) continue;
            auto& p = pairSeries[h - 2];
            bool same = now - p.at <= samples(4) && p.id == held[low].id;
            p = {now, held[low].id, same ? min(10, p.hits + 1) : 1};
            if(p.hits < 2) continue;
            // The third harmonic is 19.01955 semitones above its root.
            Group g;
            g.key = key;
            g.pitch = held[low].pitch + (h == 2 ? 12 : 19.01955) +
                      clip(12 * std::log2(1. + phase / lines), -.26, .26);
            g.level = std::sqrt(.5 * body);
            g.hits = lines;
            g.change = body / lowPower;
            g.novelty = std::sqrt(difference);
            int slot = open(g, -1, serial, out, Decisions::Resolution);
            if(slot >= 0) {
                auto& v = held[slot];
                v.ensemble = true;
                v.combined = true;
                v.level = v.peak = .707 * level[h];
            }
            return;
        }
    }

    // A new upper note can arrive in a short gap between attacks on
    // low C. The continuing low ID can still dominate a long spectrum.
    // Require a fall in its fundamental and an emerging upper series
    // while unrelated bass harmonics are weak.
    void duringMute(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(now - recentBass > samples(28) || now - lastPick > samples(45) || energy < 5 * o.threshold ||
           pick.depth < 4)
            return;
        for(auto& h : held)
            if(h.id && (h.key != 36 || h.fromChord || h.ensemble || now - h.born < samples(130))) return;
        int n = sp.samples(36) / 3, d = sp.samples(8), gap = sp.samples(55);
        double w = tau * hz(36) / sp.r;
        double base = bassComponent(sp, x, n, w).amp();
        double was = bassComponent(sp, x - gap, n, w).amp();
        if(was < 4 * o.threshold || base > .51 * was) return;
        double other = 0;
        for(int j : {5, 7, 11}) other += bassComponent(sp, x, n, j * w).power();
        for(int h : {2, 3}) {
            int key = h == 2 ? 48 : 55;
            if(now - retired[key] < samples(130)) continue;
            double body = 0, phase = 0, previous = 0, unique = 0;
            int votes = 0;
            for(int j = 2; j <= 4; j++) {
                int k = h * j;
                auto a = bassComponent(sp, x, n, k * w), b = bassComponent(sp, x - d, n, k * w);
                if(a.amp() < 1.65 * o.threshold || a.amp() < .72 * b.amp()) break;
                double err = wrap((a * b.conj()).phase() - w * k * d) / (w * k * d);
                if(abs(err) > .031) break;
                body += a.power();
                if(k != 6) unique += a.power();
                previous += bassComponent(sp, x - gap, n, k * w).power();
                phase += err;
                ++votes;
            }
            if(votes < 3 ||
               body < std::max({sq(.24 * energy), 4. * other, 3. * previous, sq(.92 * base)}) ||
               unique < .26 * body)
                continue;
            double rival = bassComponent(sp, x, n, (h == 2 ? 9 : 4) * w).power() +
                           bassComponent(sp, x, n, (h == 2 ? 12 : 8) * w).power();
            if(unique < 1.2 * rival || body - unique < .09 * body) continue;
            double root = bassComponent(sp, x, n, h * w).amp();
            if(root < max(2. * o.threshold, .15 * std::sqrt(body))) continue;
            Group g;
            g.key = key;
            g.pitch = key + 12 * std::log2(1. + phase / 3.);
            g.hits = 3;
            g.level = std::sqrt(.5 * (sq(root) + body));
            g.change = std::sqrt(body / max(1e-9, previous));
            g.novelty = std::sqrt(body);
            int slot = open(g, -1, serial, out, Decisions::Resolution);
            if(slot >= 0) held[slot].combined = true;
            return;
        }
    }

    // An octave can partly cancel the second harmonic of a ringing
    // bass. Compare against that bass with the phase advance removed.
    // For three successive confirmations, require a common change at
    // several even orders and a much smaller change in the odd orders.
    // The earliest sample is under 123 ms old, within the existing ring.
    void overlapPitch(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(pick.depth < 3.5 || now - lastPick > samples(42) || energy < 4 * o.threshold ||
           now - verified < samples(75))
            return;
        int i = -1;
        for(int j = 0; j < 6; j++)
            if(held[j].id) {
                auto& v = held[j];
                if(i >= 0 || v.link || v.ensemble || v.key > 42 || v.handoff != never || v.fromChord ||
                   now - v.born < samples(76) || abs(v.pitch - v.key) > .55)
                    return;
                i = j;
            }
        if(i < 0) return;
        auto& h = held[i];
        if(now - retired[h.key + 12] < samples(104)) return;
        int n = sp.samples(42) / 3, d = sp.samples(40);
        double w = tau * hz(h.pitch) / sp.r;
        double present = 0, unrelated = 0, pre = 0;
        double power[9]{}, body[9]{};
        int hits = 0;
        for(int k = 1; k <= 8; k++) {
            auto a = bassComponent(sp, x, n, k * w);
            auto b = bassComponent(sp, x - d, n, k * w);
            auto c = bassComponent(sp, x - 2 * d, n, k * w);
            auto s = unit(k * w * d);
            power[k] = (a - b * s).power();
            body[k] = a.amp();
            pre += (b - c * s).power();
            if(k % 2)
                unrelated += power[k];
            else {
                present += power[k];
                hits += power[k] > sq(max(.085 * energy, 1.65 * o.threshold));
            }
        }
        if(hits < 3 || present < max(4. * unrelated, 2.6 * pre) || present < sq(.41 * energy) ||
           min(power[2], power[4]) < sq(.08 * energy) || power[1] > sq(.43 * body[1]) ||
           body[1] < 3 * o.threshold || body[2] < 2 * o.threshold || power[6] > .76 * present)
            return;
        auto& p = returningOctave;
        bool same = now - p.at <= samples(4) && p.id == h.id;
        p = {now, h.id, same ? min(p.hits + 1, 12) : 1};
        if(p.hits < 3) return;
        // A pick followed by an immediate mute leaves strong evidence
        // in the centre of the longer observation. Verify that the last
        // cycles still support that string before issuing a new voice.
        double current = 0, mixed = 0;
        for(int k = 1; k <= 8; k++) {
            auto a = bassComponent(sp, x, sp.samples(26) / 3, k * w);
            auto b = bassComponent(sp, x - d, sp.samples(26) / 3, k * w);
            auto delta = (a - b * unit(k * w * d)).power();
            if(k % 2)
                mixed += delta;
            else
                current += delta;
        }
        if(current < max(2.8 * mixed, .58 * present)) return;
        Group g;
        g.key = h.key + 12;
        g.pitch = h.pitch + 12;
        g.level = std::sqrt(.5 * present);
        g.hits = hits;
        g.novelty = g.level;
        g.change = std::sqrt(present / max(1e-9, unrelated));
        int slot = open(g, -1, serial, out, Decisions::Resolution);
        if(slot >= 0) {
            auto& v = held[slot];
            v.ensemble = true;
            v.level = v.peak = .707 * body[2];
        }
    }
};
} // namespace pitch
