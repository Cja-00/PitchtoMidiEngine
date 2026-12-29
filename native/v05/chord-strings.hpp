#pragma once
#include "motion.hpp"

namespace pitch::clarity {
// Extra state lives with a public voice and is cleared on slot reuse.
// Frequencies are in Hz, centres in MIDI semitones and times in input samples.
struct ChordMember {
    bool foundation = false;
    double lowPeak = 0, linePeak = 0;

    bool underlaid = false;
    double anchor = 0, ref = 0, original = 0;
    Tick moving = never, driftAt = never;
    double home = 0, trend = 0;
    Tick drop = never;
    int driftCount = 0;
    Tick travelSince = never;
    bool evenBass = false;
    Tick bent = never;
    Tick resumed = never;
};

// The first spectral frame can already contain two full harmonic groups.
// Require a separate growing series before waiving a confirmation hop.
template <class Tracker> bool simultaneousRoots(const Tracker& s, const Harmonics::Group& g) {
    if(g.key < 44 || g.hits < 8 || g.fresh < 7 || g.growth <= .70 || g.change <= .84 || g.index[0] < 0 ||
       g.attacks < 3 || sq(g.level) <= .19 * s.spec.total || s.lag.err <= .10 ||
       s.now - s.lastPick >= s.samples(38) || s.now - s.sounding >= s.samples(86))
        return false;
    // Strong even orders alone also fit the octave above this candidate.
    int odd = 0;
    for(int h = 0; h < Harmonics::H; h += 2) odd += g.index[h] >= 0;
    if(odd < 5) return false;
    for(int k = 0; k < s.model.count; k++) {
        auto& u = s.model.groups[k];
        if(abs(u.key - g.key) < 3 || !u.selected || u.low < 3 || u.fresh < 6 || u.hits < 8 ||
           u.index[0] < 0 || u.change < .82 || sq(u.level) < .15 * s.spec.total)
            continue;
        double ratio = hz(max(g.pitch, u.pitch)) / hz(min(g.pitch, u.pitch));
        if(abs(ratio - rnd(ratio)) > .105) return true;
    }
    return false;
}

// Suppress harmonics of a new lower pluck that would replace a ringing
// neighbour. The existing note, channel and bend continue in that case.
template <class Tracker> int sharedAttack(const Tracker& s, int own, const Harmonics::Group& g) {
    auto& voice = s.held[own];
    if(g.key != voice.key) {
        for(auto& h : s.held)
            if(h.id && h.key < g.key && s.now - h.born < s.samples(30) &&
               Harmonics::multiple(hz(g.pitch), hz(h.pitch)))
                return 35;
        for(auto& p : s.recent)
            if(p.err < .28 && p.note + 8 < g.pitch && Harmonics::multiple(hz(g.pitch), hz(p.note)))
                return 35;
    }
    if((g.key != voice.key || s.now - voice.bent < s.samples(58)) && s.now - voice.moving < s.samples(18) &&
       abs(g.pitch - voice.pitch) < .64)
        return 34;
    for(auto& h : s.held)
        if(h.id && h.foundation && s.now - h.born <= s.samples(18)) {
            double k = hz(g.pitch) / hz(h.pitch);
            if(abs(k - rnd(k)) < .15) return 33;
        }
    return 0;
}

// Low C2 can be hidden by both its octave and its twelfth. A separate
// upper partial is evidence for the attack, but a new low note on another
// string can excite it too. Check phase and level before keeping the root.
template <class Tracker>
void followFoundation(
    Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& batch) {
    auto& v = s.held[i];
    int n = sp.samples(52) / 3;
    double w = tau * hz(v.pitch) / sp.r;
    auto root = bassComponent(sp, x, n, w);
    double a = root.amp();
    double b = bassComponent(sp, x, n, 11 * w).amp();
    v.lowPeak = max(a, .979 * v.lowPeak);
    v.linePeak = max(b, .979 * v.linePeak);
    bool lost = a < max(.75 * o.threshold, .24 * v.lowPeak) && b < max(.60 * o.threshold, .36 * v.linePeak);
    if(s.energy < .22 * o.threshold) lost = true;
    if(!lost && s.now - v.born > s.samples(85)) {
        bool other = false;
        for(auto& h : s.held)
            if(h.id && h.key >= 39 && !h.underlaid && s.now - h.born < s.samples(130)) other = true;
        if(s.now - v.born > s.samples(146) && s.now - s.lastPick < s.samples(114))
            for(auto& p : s.recent)
                if(p.note >= 39 && p.err < .37) other = true;
        if(other && a < max(1.3 * o.threshold, .33 * v.lowPeak)) lost = true;
        if((other || s.pick.depth > 2.5) && a > .8 * o.threshold) {
            int gap = sp.samples(12);
            double k = tau * hz(v.key) / sp.r;
            auto z = bassComponent(sp, x, n, k);
            auto old = bassComponent(sp, x - gap, n, k);
            if(abs(wrap((z * old.conj()).phase() - k * gap) / (k * gap)) > .21) lost = true;
        }
    }
    if(lost) {
        if(v.loss == never) v.loss = s.now;
        if(s.now - v.loss >= s.samples(o.grace)) s.close(i, batch, Decisions::Decay);
        return;
    }
    v.loss = never;
    v.evenBass = false;
    if(s.now - v.born > s.samples(72) && a > max(2.1 * o.threshold, .66 * v.lowPeak)) {
        int d = sp.samples(12);
        auto old = bassComponent(sp, x - d, n, w);
        double inc = wrap((root * old.conj()).phase() - w * d) / (w * d);
        v.evenBass = abs(inc) < .034 && a > .77 * old.amp() && a < 1.28 * old.amp();
        if(abs(inc) < .148 && a > .78 * old.amp() && a < 1.36 * old.amp()) {
            double pitch = v.pitch + clip(9. * inc, -.225, .225);
            if(abs(pitch - v.key) < 2.45) {
                s.adjust(v, pitch, batch);
                // Require more displacement from a weak bass. Abrupt removal
                // of the octave can also deflect its apparent pitch.
                if(abs(pitch - v.key) > (a > 4.8 * o.threshold ? .54 : .82) ||
                   (abs(pitch - v.key) > .245 && a > max(7 * o.threshold, .18 * s.energy)))
                    v.moving = s.now;
            }
        }
    }
}

// If the first partial overlaps C2, test the frequency implied by the
// second. At least two other partials must support the same displacement.
template <class Held>
double supportedSecond(const PartialFrame& spec, const Held& v, bool clean, const Options& o) {
    double ridge = 0, best = 0;
    if(!clean && v.key >= 60 && v.key <= 74) {
        double base = hz(v.key);
        for(int j = 0; j < spec.count; j++) {
            auto& root = spec.lines[j];
            double tone = .5 * root.f;
            if(tone < .91 * base || tone > 1.158 * base || root.amp < .34 * v.original) continue;
            double support = 0;
            int hits = 0;
            for(int h = 3; h <= 8 && h * tone < 4000; ++h) {
                double band = 7 + .008 * h * tone;
                int m = spec.nearest(h * tone, band);
                if(m < 0) continue;
                auto& line = spec.lines[m];
                if(line.amp < max(.58 * o.threshold, .026 * v.original)) continue;
                support +=
                    min(1., line.amp / (.1 * v.original)) * (1. - .65 * sq((line.f - h * tone) / band));
                hits++;
            }
            double score = support * min(1., root.amp / (.69 * v.original));
            if(hits >= 2 && score > max(1.1, best)) {
                best = score;
                ridge = midi(tone);
            }
        }
    }
    return ridge;
}

// Cancel one period of the bass on an exposed line. On a shared line,
// difference two measurements aligned to a stationary string. Estimate
// the motion of the residual using a separate six millisecond interval.
template <class Tracker, class Held>
bool observeMotion(Tracker& s,
                   Held& v,
                   const Held* bass,
                   const Spectrum& sp,
                   const double* x,
                   const Options& o,
                   Batch& batch,
                   bool recent) {
    double f = hz(v.pitch);
    bool travelling = false;
    bool usable = abs(midi(v.anchor) - v.key) > .45 || v.original > max(.12 * s.energy, 4 * o.threshold);
    if(!recent && usable && (bass->evenBass || s.now - v.moving < s.samples(64)) &&
       v.original > 2 * o.threshold && abs(bass->pitch - bass->key) < .64) {
        int width = v.key < 59 ? 46 : (v.key < 69 ? 32 : (v.key < 77 ? 48 : 22));
        int lag = sp.samples(v.key < 59 ? 16 : (v.key < 72 ? 10 : 6)), gap = sp.samples(6);
        double carrier = tau * hz(v.key) / sp.r;
        double w = tau * f / sp.r;
        bool clean = abs(midi(v.anchor) - v.key) < .45;
        auto differ = [&](const double* y) {
            int n = sp.samples(width) / 3;
            auto a = bassComponent(sp, y, n, w);
            if(clean) {
                if(v.key >= 77) return a;
                auto b = bassComponent(sp, y - rnd(sp.r / hz(bass->pitch)), n, w);
                return (a - b) * .5;
            }
            auto b = bassComponent(sp, y - lag, n, w);
            return a - b * unit(carrier * lag);
        };
        auto a = differ(x), b = differ(x - gap);
        bool heldMotion = s.now - v.moving <= s.samples(70);
        double shift = wrap((a * b.conj()).phase() - w * gap) / (w * gap);
        double observed = v.pitch + 12 * std::log2(clip(1 + shift, .74, 1.3));
        double ridge = supportedSecond(s.spec, v, clean, o);
        if(ridge) observed = ridge;
        double offset = observed - v.key;
        double strength = a.amp() / v.original;
        if((ridge || (strength > (heldMotion ? .11 : .21) && strength < 2.8 && a.amp() > .64 * b.amp())) &&
           abs(offset) < 2.7 && (heldMotion || abs(offset) > .29) &&
           abs(observed - v.pitch) < (ridge ? 2.25 : (heldMotion ? .89 : 1.7))) {
            bool steady = s.now - v.driftAt <= s.samples(5) && abs(offset - v.trend) < .38;
            v.driftCount = steady ? min(v.driftCount + 1, 32) : 1;
            if(heldMotion || v.driftCount >= 2) {
                double step = clip(.65 * (observed - v.pitch), -.29, .29);
                s.adjust(v, v.pitch + step, batch);
                if(abs(v.pitch - v.home) > .7) v.bent = s.now;
                if(!heldMotion) v.travelSince = s.now;
                if(s.now - v.travelSince >= s.samples(36)) v.drop = never;
                v.moving = s.now;
                heldMotion = true;
            }
            v.driftAt = s.now;
            v.trend = offset;
        }
        if(heldMotion) {
            if(s.now - v.moving > s.samples(24))
                s.adjust(v, v.pitch + clip(v.home - v.pitch, -.25, .25), batch);
            travelling = true;
        }
    }
    return travelling;
}

// Look for the end of one contributor to a shared line. Its disappearance
// may make the line louder when cancellation ends. Three equally spaced
// complex measurements give a second difference at the nominal pitch.
template <class Tracker, class Held>
void independentDamping(Tracker& s,
                        Held& v,
                        const Held* bass,
                        const Spectrum& sp,
                        const double* x,
                        const Options& o,
                        bool recent,
                        bool separate) {
    if(!recent && !separate && v.original > max(3.35 * o.threshold, .135 * s.energy)) {
        int gap = sp.samples(32), n = sp.samples(48) / 3;
        auto acceleration = [&](double key) {
            double w = tau * hz(key) / sp.r;
            auto unitStep = unit(w * gap);
            auto a = bassComponent(sp, x, n, w);
            auto b = bassComponent(sp, x - gap, n, w) * unitStep;
            auto c = bassComponent(sp, x - 2 * gap, n, w) * unitStep * unitStep;
            return (a - b * 2 + c).amp();
        };
        double change = acceleration(v.key) / v.original;
        bool stopped = s.pick.depth < 3.8 && change > .55 && change < 1.55 &&
                       acceleration(bass->key) < max(1.5 * o.threshold, .15 * bass->lowPeak);
        if(stopped) {
            if(v.at == never) v.at = s.now;
            if(s.now - v.at >= s.samples(7)) {
                if(s.now - v.moving > s.samples(78) || s.now - v.travelSince < s.samples(36))
                    v.drop = s.now;
            }
        } else
            v.at = never;
    }
}

// True means this hop was handled, including when the note just ended.
// Otherwise the regular sustained projection resumes with its own clock.
template <class Tracker>
bool followMember(Tracker& s, int i, const Spectrum& sp, const double* x, const Options& o, Batch& batch) {
    auto& v = s.held[i];
    const typename Tracker::Held* bass = nullptr;
    for(auto& u : s.held)
        if(u.id && u.key == 36) bass = &u;
    auto z = s.stack.line(s.tail, v.anchor);
    if(bass) {
        v.resumed = never;
        // A replacement bass transient also includes the preceding tail.
        bool repeated = bass->born - s.retired[36] < s.samples(44);
        bool recent = s.now - bass->born < s.samples(repeated ? 107 : 78);
        if(recent && v.moving != never && v.moving < bass->born && s.now - v.travelSince < s.samples(128)) {
            s.adjust(v, v.home, batch);
            v.moving = v.drop = v.at = never;
        }
        if((s.now - bass->moving <= s.samples(66) ||
            (!bass->evenBass && s.now - v.travelSince <= s.samples(54) &&
             s.now - v.moving <= s.samples(26))) &&
           s.energy > o.threshold) {
            v.at = v.loss = never;
            v.moving = never;
            if(abs(v.pitch - v.home) > .12) s.adjust(v, v.pitch + clip(v.home - v.pitch, -.17, .17), batch);
            return true;
        }
        // Abrupt removal of another contributor can move the apparent
        // peak for a short interval. Continue established bends.
        bool neighbourStopped = false;
        for(auto& n : s.held)
            if(&n != &v) {
                if((!n.id && s.now - n.last < s.samples(38)) ||
                   (n.id && n.underlaid &&
                    (s.now - n.drop < s.samples(38) || s.now - n.at < s.samples(20))))
                    neighbourStopped = true;
            }
        bool uncertain =
            neighbourStopped && (s.now - v.moving > s.samples(38) || s.now - v.travelSince < s.samples(54));
        if(uncertain) v.moving = never;
        bool travelling = !uncertain && observeMotion(s, v, bass, sp, x, o, batch, recent);
        if((!travelling || recent) && abs(v.pitch - v.home) > .12)
            s.adjust(v, v.pitch + clip(v.home - v.pitch, -.20, .20), batch);
        double multiple = v.anchor / hz(v.home);
        bool separate = abs(multiple - rnd(multiple)) < .045;
        // A low period alone also fits a genuine held octave and twelfth.
        bool lost = (recent || separate) && z.amp() < max(.7 * o.threshold, .28 * v.ref);
        independentDamping(s, v, bass, sp, x, o, recent, separate);
        if(s.now - v.drop <= s.samples(49) && s.now - v.drop >= s.samples(12) &&
           s.now - v.moving >= s.samples(16)) {
            s.close(i, batch, Decisions::Decay);
            return true;
        }
        if(travelling && s.energy > .22 * o.threshold) {
            v.loss = never;
            return true;
        }
        if(lost || s.energy < .18 * o.threshold) {
            if(v.loss == never) v.loss = s.now;
            if(s.now - v.loss >= s.samples(o.grace)) s.close(i, batch, Decisions::Decay);
        } else
            v.loss = never;
        return true;
    }
    // Give an overlapping attack a chance to establish its own pitch.
    // Until then continue the ordinary projection. Once masked, use the
    // chord reference until the competing pitch settles or the guard expires.
    bool newPick = s.now - s.lastPick <= s.samples(102) || s.pick.depth >= 3.5;
    for(auto& u : s.held)
        if(u.id && u.key != 36 && s.now - u.born < s.samples(94)) newPick = true;
    if(v.resumed == never && newPick) {
        v.resumed = s.now;
        if(abs(v.pitch - v.home) > .16 && s.now - v.travelSince < s.samples(115))
            s.adjust(v, v.home, batch);
        v.at = v.loss = never;
    }
    if(v.resumed == never && s.now - s.retired[36] < s.samples(32)) {
        if(s.now - s.retired[36] <= s.samples(4)) {
            v.at = v.loss = never;
            double actual = .707 * s.stack.line(s.tail, hz(v.pitch)).amp();
            v.level = v.peak = min(actual, max(o.threshold, v.original));
        }
        s.projected(i, o, sp, x, batch);
        return true;
    }
    if(s.now - v.resumed < s.samples(242)) {
        if(s.energy < .28 * o.threshold || z.amp() < max(.60 * o.threshold, .32 * v.ref)) {
            if(v.loss == never) v.loss = s.now;
            if(s.now - v.loss >= s.samples(o.grace)) s.close(i, batch, Decisions::Decay);
        } else
            v.loss = never;
        return true;
    }
    v.at = v.loss = never;
    v.underlaid = false;
    v.level = v.peak = .707 * s.stack.line(s.tail, hz(v.pitch)).amp();
    return false;
}
} // namespace pitch::clarity
