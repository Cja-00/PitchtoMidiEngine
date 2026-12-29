#pragma once
#include "chord-bass.hpp"
#include "isolated.hpp"

namespace pitch {
struct Clarity : ChordBass {
    clarity::Isolated track;
    Confirmation again[6]{};
    Harmonics broad;
    Pending latched[128]{};
    Pending fastEntry[128]{};
    Tick lifted = never;

    void prepare(int sr) {
        Articulate::prepare(sr);
        broad.prepare();
    }
    void reset() {
        ChordBass::reset();
        std::fill_n(again, 6, Confirmation{});
        std::fill_n(latched, 128, Pending{});
        std::fill_n(fastEntry, 128, Pending{});
        lifted = never;
    }

    void returnOfString(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(pick.change < .9 || pick.depth < 2 || pick.depth > 7.5 || energy < o.threshold * 4 ||
           now - verified < samples(112))
            return;
        int count = 0;
        for(auto& v : held)
            if(v.id) {
                if(now - v.born < samples(66) || v.link || v.ensemble || v.handoff != never) return;
                ++count;
            }
        if(count < 2 || count > 4) return;
        for(int i = 0; i < 6; ++i) {
            auto& v = held[i];
            if(!v.id || now - v.born < samples(130) || v.key < 44 || v.key > 86 ||
               abs(v.pitch - v.key) > .53)
                continue;
            if(!track.setup(*this, sp, x, i)) continue;
            double f = hz(v.key);
            auto a = track.watch(sp, f, o.threshold);
            if(!a.good || a.here > a.then * 1.2 || a.then < o.threshold * 4) continue;
            auto b = track.watch(sp, 2 * f, o.threshold);
            // If the second harmonic disappeared into a neighbour, look for
            // another rising partial at the same pitch after a clear phase reset.
            bool split = false;
            if(!b.good && a.low < .42 * a.then && a.here > max(1.62 * a.low, .44 * a.then) &&
               a.reset > 1.06 && a.here > 4 * o.threshold && abs(a.pitch) < .33) {
                for(int h = 3; h <= 12 && h * f < 4100; h++) {
                    auto high = track.watch(sp, h * f, .10 * o.threshold);
                    if(high.good && high.here > max(1.26 * o.threshold, 3.2 * high.then) &&
                       high.here > 2.3 * high.low && abs(high.pitch - a.pitch) < .27) {
                        b = high;
                        split = true;
                        break;
                    }
                }
            }
            if(!b.good || abs(a.pitch - b.pitch) > .64) continue;
            // A second string can raise the mix without a new pick here.
            // Require a dip and recovery on the isolated pair of partials.
            bool struck = split || (a.low < .76 * a.then && b.low < .65 * b.then && b.here > b.low * 1.30 &&
                                    a.here > a.low * .82 && max(a.reset, b.reset) > .70 &&
                                    (a.here > a.low * 1.18 || b.here > b.low * 1.85));
            // A nearly phase-aligned return still needs a growing,
            // independently tuned higher partial.
            if(!struck && a.here < .66 * a.then && b.low < .67 * b.then && b.here > 1.27 * b.low &&
               b.here > .62 * b.then && abs(a.pitch - b.pitch) < .25) {
                for(int h = 3; h <= 12 && h * f < 4100; h++) {
                    auto upper = track.watch(sp, h * f, .25 * o.threshold);
                    if(upper.good && upper.here > max(1.4 * upper.low, 1.25 * upper.then) &&
                       abs(upper.pitch - b.pitch) < .27) {
                        struck = true;
                        break;
                    }
                }
            }
            if(!struck) continue;
            auto& p = again[i];
            bool same = now - p.at <= samples(6) && p.id == v.id;
            p = {now, v.id, same ? min(5, 1 + p.hits) : 1};
            if(p.hits < 2) continue;
            Group g;
            g.key = v.key;
            g.pitch = g.key + .35 * (a.pitch + b.pitch) + .3 * (v.pitch - g.key);
            g.level = std::sqrt(.5 * (sq(a.here) + sq(b.here)));
            g.change = max(a.reset, b.reset);
            g.novelty = b.here - b.low;
            g.hits = 2;
            open(g, i, serial, out, Decisions::Pluck);
            return;
        }
    }

    // The short spectrum can be ambiguous during a strum, yet the
    // precise simultaneous fit also fails if the strings enter unevenly.
    // Test the existing 64 ms spectrum with a separate joint fit. Give
    // the normal attack decisions first choice and never restart a member.
    void softGroup(const Options& o, Batch& out, int& serial) {
        auto age = now - sounding;
        if(turn % 2 || age < samples(44) || age > samples(66) || now - verified < samples(80) ||
           now - cluster > samples(48) || now - lastPick < samples(22) || now - lastPick > samples(54) ||
           energy < 4 * o.threshold || tail.top < 5 * o.threshold || lag.err > .34)
            return;
        for(auto& v : held)
            if(v.id && (v.link || (v.ensemble && !v.preliminary) || v.born < sounding)) return;
        if(energy < .55 * tail.top) return;
        double high = 0;
        for(int i = 0; i < spec.count; ++i)
            if(spec.lines[i].f > 1200) high += sq(spec.lines[i].amp);
        if(high > .052 * spec.total) return;
        double peak = 0;
        for(int j = 0; j < min(28, pick.valid); ++j)
            peak = max(peak, pick.history[(pick.pos - j) & 31].flux);
        if(peak < 9) return;

        broad.fit(tail, o.threshold, true);
        int ids[Harmonics::maxGroups], n = 0, strong = 0, base = 0, ready = 0;
        for(int i = 0; i < broad.count; ++i) {
            auto& g = broad.groups[i];
            if(!g.selected || g.index[0] < 0 || g.hits < 3 || g.low < 2 || g.attacks < 2 ||
               g.revealed < 2 || g.root < max(.071 * tail.top, 1.35 * o.threshold) ||
               abs(g.pitch - g.key) > .42 || abs(tail.lines[g.index[0]].f / hz(g.pitch) - 1) > .041 ||
               now - retired[g.key] < samples(90))
                continue;
            auto& l = latched[g.key];
            bool same = now - l.at <= samples(9) && abs(l.pitch - g.pitch) < .44;
            l = {now, g.pitch, same ? min(12, l.hits + 1) : 1};
            ids[n++] = i;
            if(l.hits >= 2) ++ready;
            if(g.key < 60 && g.root > .22 * tail.top) ++base;
            if(g.hits >= 5 && g.low >= 3 && g.revealed >= 3 && g.root > .25 * tail.top) ++strong;
        }
        // Leave dense, ambiguous or harmonically related groups to the
        // original fit. Each added member needs six cycles of observation.
        if(n < 3 || n > 5 || ready < 2 || strong < 2 || !base || age < samples(48) ||
           now - lastPick < samples(30))
            return;
        for(int k = 0; k < n; ++k) {
            auto& g = broad.groups[ids[k]];
            if(latched[g.key].hits < 2 || owner(g) >= 0 || hz(g.pitch) * age < rate * 6.) continue;
            bool clash = false;
            auto near = [&](double p) {
                return abs(p - g.pitch) < (g.root < .24 * tail.top ? 2.5 : 1.55) ||
                       Harmonics::multiple(hz(max(p, g.pitch)), hz(min(p, g.pitch)));
            };
            for(auto& v : held)
                if(v.id && near(v.pitch)) clash = true;
            for(int j = 0; j < k; ++j)
                if(near(broad.groups[ids[j]].pitch)) clash = true;
            if(clash) continue;
            int slot = open(g, -1, serial, out, Decisions::SoftGroup);
            if(slot >= 0) held[slot].fromChord = true;
        }
    }

    // On a quick change, lifting a finger can leave a weaker open
    // vibration on the old string. Check that its earlier stable
    // series actually disappeared after cancelling the new period.
    void fingerLift(const Spectrum& sp, const double* x, const Options& o, Batch& out) {
        int prev = -1, next = -1;
        for(int i = 0; i < 6; ++i)
            if(held[i].id) {
                auto& v = held[i];
                auto age = now - v.born;
                if(v.ensemble || v.handoff != never || v.fromChord) return;
                if(age >= samples(12) && age <= samples(42)) {
                    if(next >= 0) return;
                    next = i;
                } else if(age >= samples(135) && age <= samples(610)) {
                    if(prev >= 0) return;
                    prev = i;
                } else
                    return;
            }
        if(prev < 0 || next < 0) return;
        auto& a = held[prev];
        auto& b = held[next];
        auto age = now - b.born;
        // The released string can still mask the next change.
        // Recheck a weak old tone only on a distinct new attack.
        if(now - lifted < samples(430) && !a.link && !b.link && a.key >= 43 &&
           now - a.born <= samples(320) && age >= samples(18) && lag.err < .09 &&
           abs(lag.note - b.pitch) < .31 && pick.depth >= 3 && a.level < .36 * b.level &&
           departed(sp, x, a.pitch, lag.note, int(age / 4) + sp.samples(74), o.threshold, true)) {
            close(prev, out, Decisions::Decay);
            return;
        }
        if(a.key < 40 || a.key > 75 || b.key - a.key < 4 || abs(b.pitch - b.key) > .44 ||
           a.pitch > a.key - .68 || a.pitch < a.key - 2.7)
            return;
        int gap = sp.samples(84) + int(age / 4);
        if(mismatch(x - gap, sp.samples(16), sp.r / hz(a.key)) > .18) return;
        if(!departed(sp, x, a.key, b.pitch, gap, o.threshold, true)) return;
        if(a.link) b.link = 0;
        lifted = now;
        close(prev, out, Decisions::Decay);
    }

    // A finger can make a new note without a new pick. Require both a
    // stable new period and a break in the old harmonic relationships.
    void fretContact(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(lag.err > .045 || now - lastPick < samples(54) || pick.depth < 1.6 || energy < 5 * o.threshold ||
           lag.key() < 51 || lag.key() > 91 || abs(lag.note - lag.key()) > .23)
            return;
        int own = -1;
        for(int i = 0; i < 6; i++)
            if(held[i].id) {
                auto& h = held[i];
                if(own >= 0 || h.link || h.ensemble || h.handoff != never || h.fromChord ||
                   now - h.born < samples(82) || abs(h.pitch - h.key) > .35 || h.loss != never)
                    return;
                own = i;
            }
        if(own < 0) return;
        auto& h = held[own];
        int step = abs(lag.key() - h.key);
        if(step < 1 || step > 2 || abs(lag.note - h.pitch) < .72 || now - retired[lag.key()] < samples(90))
            return;
        auto& prior = recent[(turn + 5) % 6];
        auto& from = recent[(turn + 1) % 6];
        if(abs(prior.note - lag.note) > .27 || prior.err > .07 || abs(from.note - h.pitch) > .39 ||
           from.err > .125)
            return;
        double w = tau * hz(h.pitch) / sp.r;
        int n = sp.samples(14), d = sp.samples(20);
        double limit = (n - 1) * .5;
        auto old = sp.project(x - d, n, w), fresh = sp.project(x, n, w);
        if(fresh.amp() < .92 * old.amp() ||
           min(old.amp(), fresh.amp()) < max(o.threshold * 2, .15 * h.level) * limit)
            return;
        auto r = fresh * old.conj();
        int support = 0, changes = 0;
        double power = fresh.power();
        for(int j = 2; j <= 6 && j * hz(h.pitch) < 4200; j++) {
            auto a = sp.project(x, n, j * w), b = sp.project(x - d, n, j * w);
            if(b.amp() < limit * max(o.threshold, .095 * h.level)) continue;
            double drift = abs(wrap((a * b.conj()).phase() - j * r.phase()));
            if(drift < .65 && a.amp() > .5 * b.amp()) support++;
            if(j <= 4 && drift > 2.0 && a.amp() < .47 * b.amp() && a.amp() > .55 * o.threshold * limit)
                changes++;
            power += a.power();
        }
        if(!support || !changes || energy < .52 * h.level) return;
        Group g;
        g.key = lag.key();
        g.pitch = lag.note;
        g.level = std::sqrt(.5 * power) / limit;
        g.hits = support;
        g.attacks = changes;
        open(g, own, serial, out, Decisions::Pluck);
    }
    // A loud octave can overlap the same upper just struck. Require
    // a real dip and recovery on three of its own partials, separated
    // from a continuing lower fundamental.
    void upperAgain(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(now - lastPick < samples(9) || now - lastPick > samples(32) || pick.depth < 5 || lag.err > .17 ||
           abs(lag.note - 36) > .44 || energy < 6 * o.threshold)
            return;
        int lo = -1, hi = -1;
        for(int i = 0; i < 6; i++)
            if(held[i].id) {
                auto& v = held[i];
                if(!v.link || v.ensemble || v.fromChord || abs(v.pitch - v.key) > .52) return;
                if(v.key == 36)
                    lo = i;
                else if(hi < 0 && (v.key == 48 || v.key == 55) && now - v.born > samples(48) &&
                        lastPick - v.born > samples(26))
                    hi = i;
                else
                    return;
            }
        if(lo < 0 || hi < 0 || held[hi].born - held[lo].born < samples(200)) return;
        int n = sp.samples(36) / 3, d = sp.samples(22), gap = sp.samples(47);
        double w = tau * hz(36) / sp.r;
        double root = bassComponent(sp, x, n, w).amp(), pre = bassComponent(sp, x - gap, n, w).amp();
        if(root < max(4 * o.threshold, .76 * pre) || root > 1.24 * pre) return;
        auto& v = held[hi];
        int k = v.key == 48 ? 2 : 3;
        double value = 0, low = 0;
        for(int j = 2; j <= 4; ++j) {
            double a = bassComponent(sp, x, n, w * k * j).amp();
            double b = bassComponent(sp, x - d, n, w * k * j).amp();
            double c = bassComponent(sp, x - gap, n, w * k * j).amp();
            if(a < max(3 * o.threshold, 2.15 * b) || b > .53 * c || c < 3 * o.threshold) return;
            value += sq(a);
            low += sq(b);
        }
        if(value < sq(.37 * energy) || value < 9 * low) return;
        Group g;
        g.key = v.key;
        g.pitch = v.pitch;
        g.level = std::sqrt(.5 * value);
        g.hits = 3;
        g.change = g.level / max(std::sqrt(low), o.threshold);
        int link = v.link;
        open(g, hi, serial, out, Decisions::Pluck);
        held[hi].link = link;
    }

    // Subtract the ringing neighbour one period apart before testing the
    // upper string. A change of amplitude alone keeps its phase. A bend
    // moves several partials in proportion to their order. A new pick
    // can disrupt their relative phase as well as the fundamental.
    void isolatedReturn(const Spectrum& sp, const double* x, const Options& o, Batch& out, int& serial) {
        if(turn % 2 || energy < o.threshold * 4) return;
        int lo = -1, hi = -1;
        for(int i = 0; i < 6; i++)
            if(held[i].id) {
                auto& v = held[i];
                if(v.ensemble || v.fromChord || v.handoff != never || abs(v.pitch - v.key) > .45 ||
                   now - v.born < samples(54) || now - v.glideAt < samples(50))
                    return;
                if(lo < 0)
                    lo = i;
                else if(hi >= 0)
                    return;
                else if(v.pitch < held[lo].pitch) {
                    hi = lo;
                    lo = i;
                } else
                    hi = i;
            }
        if(hi < 0) return;
        auto& v = held[hi];
        auto& b = held[lo];
        if(b.born + samples(31) > v.born || v.pitch - b.pitch < 3.4 || v.pitch - b.pitch > 10.8 ||
           now - v.born > samples(310) || v.key < 49 || !v.link || !b.link)
            return;

        int n = sp.samples(14), d = sp.samples(20), size = n + 2 * d;
        if(size > 768) return;
        double buf[768]; // At 48 kHz, the 54 ms at quarter rate require 648 samples.
        double f = hz(v.pitch), period = sp.r / hz(b.pitch);
        double w = tau * f / sp.r;
        for(int j = -size; j < 0; ++j) buf[size + j] = x[j] - linear(x, j - period);
        const auto* y = buf + size;
        double shift = 0, power = 0, root = 0;
        int hits = 0;
        for(int h : {1, 3, 5, 7}) {
            double scale = 2 * abs(std::sin(.5 * h * w * period));
            if(scale < 1.15 || h * f > 3800) continue;
            auto read = [&](int off) { return sp.project(y - off, n, h * w) * (2. / ((n - 1) * scale)); };
            auto a = read(0), p = read(d), c = read(2 * d);
            double floor =
                h == 1 ? max(1.6 * o.threshold, .10 * v.level) : max(.48 * o.threshold, .05 * root);
            if(min(a.amp(), min(p.amp(), c.amp())) < floor || a.amp() < .37 * p.amp() ||
               a.amp() > 1.75 * p.amp()) {
                if(h == 1) return;
                continue;
            }
            double pre = wrap((p * c.conj()).phase() - h * w * d);
            double delta = wrap((a * p.conj()).phase() - h * w * d - pre);
            if(h == 1) {
                if(abs(pre) > .55 || abs(delta) < 1.32 || a.amp() > .92 * p.amp()) return;
                root = a.amp();
                shift = delta;
            } else if(abs(pre) > 1.2 || abs(delta) < .17 || abs(wrap(delta - h * shift)) < .86)
                continue;
            power += a.power();
            ++hits;
        }
        if(hits < 3 || root == 0) return;
        Group g;
        g.pitch = v.pitch;
        g.key = v.key;
        g.level = std::sqrt(.5 * power);
        g.change = abs(shift);
        g.hits = hits;
        int partner = v.link;
        open(g, hi, serial, out, Decisions::Pluck);
        held[hi].link = partner;
    }
    // A subharmonic of a high string can run into another bass line
    // or a nearby peak. Test for the missing intervening partials of
    // each proposed parent without counting the shared ones twice.
    bool subSeries(const Group& g) const {
        double base = hz(g.key);
        for(int k = 2; k <= 6 && base / k > 60; k++) {
            double lower = base / k;
            double root = spec.ago(0)->data[rnd(lower / spec.binHz)].z.amp();
            if(root < .23 * g.root) continue;
            double fit = 0;
            int count = 0;
            for(int j = 1; j <= 12 && lower * j < 4300; j++)
                if(j % k) {
                    ++count;
                    double f = lower * j;
                    double span = .014 * f + 12;
                    int q = spec.nearest(f, span);
                    double match = q < 0 ? 0 : 1. - abs(spec.lines[q].f - f) / span;
                    int index = rnd(f / spec.binHz);
                    if(index >= PartialFrame::bins) return true;
                    double amp = spec.ago(0)->data[index].z.amp();
                    fit += (match + .2) * min(1., amp * j / (.65 * spec.top));
                }
            if(fit * std::pow(min(2., root / g.root), .35) > .9 * count) return true;
        }
        return false;
    }
    // The long simultaneous fit makes the final choice on uncertain
    // chord members. Stronger roots can arrive earlier when many of
    // their upper partials already agree in both frequency and phase.
    void entry(const Options& o, Batch& out, int& serial) {
        if(turn % 2 || now - sounding > samples(60) || now - sounding < samples(18) ||
           now - cluster > samples(26) || lag.err < .10 || spec.count < 16 || spec.top < 5 * o.threshold ||
           energy < max(4 * o.threshold, 1.08 * spec.top) || now - verified < samples(88))
            return;
        for(auto& v : held)
            if(v.id && (v.link || v.born < sounding)) return;
        auto* a = spec.ago(0);
        auto* b = spec.ago(1);
        if(!b) return;
        double gap = double(a->end - b->end) / spec.rate;
        if(gap < .003 || gap > .005) return;
        Group roots[10];
        int n = 0;
        for(int i = 0; i < spec.count && n < 10; i++) {
            auto& line = spec.lines[i];
            if(line.f > 660) break;
            if(line.amp < .32 * spec.top) continue;
            int key = rnd(midi(line.f));
            if(key < 44 || key > 79 || abs(midi(line.f) - key) > .39 || now - retired[key] < samples(76))
                continue;
            double base = hz(key), fit = 0;
            int order = 0, hits = 0, odd = 0, bodyLines = 0;
            for(int j = 1; j <= 12 && j * base < 4300; j++) {
                double f = j * base;
                int z = rnd(f / spec.binHz);
                if(z + 2 >= PartialFrame::bins) break;
                auto fresh = a->data[z].z;
                double body = fresh.amp() * j / spec.top;
                if(body > .17) {
                    double rate = wrap((fresh * b->data[z].z.conj()).phase() - tau * z * spec.binHz * gap) /
                                  (tau * gap);
                    fit += .25 * max(0., 1. - abs(rate) / (.011 * f + 8)) * min(body / .35, 1.);
                }
                fit += .4 * min(body / .42, 1.);
                double span = .009 * f + 8;
                int q = spec.nearest(f, span);
                if(q >= 0) {
                    auto& peak = spec.lines[q];
                    double amp = peak.amp * j / spec.top;
                    fit += .35 * (1. - abs(peak.f - f) / span) * min(amp / .28, 1.);
                    if(j <= 6 && amp > .22 && body > .18 && abs(peak.f - f) < .009 * f + 6.5) ++bodyLines;
                    if(amp > .20) {
                        ++hits;
                        if(j % 2) ++odd;
                    }
                }
                ++order;
            }
            if(order < 6 || hits < 5 || odd < 2) continue;
            fit /= order;
            if(fit < .61) continue;
            auto& g = roots[n++];
            g.key = key;
            g.pitch = key;
            g.root = line.amp;
            g.score = fit;
            g.level = .72 * g.root;
            g.low = bodyLines;
            g.change = fit;
            g.hits = hits;
        }
        for(int j = 0; j < n; j++) {
            auto& g = roots[j];
            if(owner(g) >= 0) continue;
            double f = hz(g.key);
            bool shared = false;
            for(int k = 2; k <= 4 && f / k > 60; k++)
                if(spec.at(f / k) > .91 * g.root) shared = true;
            bool extended = shared || g.score < .65;
            if(extended) {
                if(g.low < 6 || now - lastPick < samples(14) || subSeries(g)) continue;
                bool occupied = false;
                for(auto& v : held)
                    if(v.id) occupied = true;
                if(occupied) continue;
            }
            auto& p = fastEntry[g.key];
            p.hits = now - p.at <= samples(5) ? min(p.hits + 1, 12) : 1;
            p.at = now;
            if(p.hits < 2 && (extended || g.score < .77)) continue;
            if(now - lastPick < samples(14) && g.score < .84) continue;
            int slot = open(g, -1, serial, out, Decisions::SoftGroup);
            if(slot >= 0) held[slot].preliminary = held[slot].ensemble = held[slot].fromChord = true;
        }
    }
    void step(const Spectrum& sp, const double* x, Tick end, const Options& o, Batch& out, int& serial) {
        Articulate::step(sp, x, end, o, out, serial);
        if(o.rapid & clarity::resolution) earlyLow(sp, x, o, out, serial);
        if(o.rapid & clarity::pluck) clarity::alignedPick(*this, sp, x, o.threshold, out, serial);
        if(o.rapid & clarity::resolution) clarity::descendingAttack(*this, sp, x, o.threshold, out, serial);
        if(o.rapid & clarity::pluck) returnOfString(sp, x, o, out, serial);
        if(o.rapid & clarity::quiet) {
            entry(o, out, serial);
            softGroup(o, out, serial);
        }
        if(o.rapid & clarity::lift) {
            fingerLift(sp, x, o, out);
            fadingString(sp, x, o, out);
        }
        if(o.rapid & clarity::lift) fretContact(sp, x, o, out, serial);
        if(o.rapid & clarity::resolution) {
            restrikeLower(sp, x, o, out, serial);
            dampLower(sp, x, o, out);
            rememberLower();
            returnBass(sp, x, o, out, serial);
            lowAgain(sp, x, o, out, serial);
            aboveBass(sp, x, o, out, serial);
            duringMute(sp, x, o, out, serial);
            overlapPitch(sp, x, o, out, serial);
            beneathString(sp, x, o, out, serial);
            isolatedReturn(sp, x, o, out, serial);
            upperAgain(sp, x, o, out, serial);
            belowChord(sp, x, o, out, serial);
        }
    }
};
} // namespace pitch
