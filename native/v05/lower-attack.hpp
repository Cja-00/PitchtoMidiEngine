#pragma once
#include "strike.hpp"

namespace pitch::clarity {
// One short-lived alternative to the long spectrum's octave assignment.
// The old peak may supply a vote but cannot issue a start. The current
// phase and rise estimates still have to support the new string.
inline int alternatives(Poly& s, const Strike::Fit& phase, int (&keys)[11], int& count) {
    int prior = s.now - s.hintAt <= s.samples(6) ? s.lowHint : 0;
    auto add = [&](int key) {
        if(key >= 44 && key <= 64 && count < 11 && std::find(keys, keys + count, key) == keys + count)
            keys[count++] = key;
    };
    add(prior);
    const auto& g = phase.g;
    if(g.key >= 44 && g.key <= 64 && g.hits >= 6 && g.attacks >= 5 && g.low >= 2 &&
       (g.root || g.shape[2] > .4 * g.novelty) && phase.purity > .46 &&
       (phase.accuracy < .36 || (g.low == 4 && phase.purity > .85 && phase.accuracy < .48)) &&
       abs(g.pitch - g.key) < .36 && g.novelty > .48 * s.energy) {
        s.lowHint = g.key;
        s.hintAt = s.now;
    }
    add(keys[0] - 12);
    add(keys[1] - 12);
    return prior;
}

// A young neighbour takes precedence in a close contest. Retain an
// independent key that just entered beneath an older, fading neighbour.
inline bool belowRinging(const Poly& s, int key, const Harmonics::Group& g) {
    if(key > 64 || s.owner(g) >= 0) return false;
    for(const auto& v : s.held)
        if(v.id && v.pitch < key + 3 && (s.now - v.born < s.samples(295) || v.pitch < key - 3))
            return false;
    return true;
}

// Reject an alias supported by only even harmonics or only multiples of
// three. If both leading estimates agree on the key but the level rise
// is biased by leakage, keep the phase-derived pitch.
inline bool confirmedRoot(const Poly& s,
                          int key,
                          const Strike::Fit& phase,
                          const Strike::Fit& rise,
                          const Strike::Fit& f,
                          Strike::Fit& q) {
    const auto& g = f.g;
    auto& y = q.g;
    if(s.pick.depth <= 3.2 || g.hits < 5 || g.attacks < 4 || g.low < 2 || y.hits < 3 || y.attacks < 3 ||
       g.score < .82 * phase.g.score || y.score < .82 * rise.g.score || abs(g.pitch - key) >= .38 ||
       max(f.accuracy, q.accuracy) >= .46 || f.purity <= .47 || q.purity <= .40 ||
       g.novelty <= .52 * s.energy || y.novelty <= .16 * s.energy)
        return false;
    double odd = 0, other = 0;
    for(int h = 1; h <= 12; ++h) {
        if(h % 2) odd += sq(g.shape[h - 1]);
        if(h % 3) other += sq(g.shape[h - 1]);
    }
    if(min(odd, other) <= .16 * sq(g.novelty)) return false;
    bool same = key == phase.g.key && key == rise.g.key && g.root && y.root && abs(y.pitch - key) < .82 &&
                min(f.purity, q.purity) > .68;
    if(!same && abs(y.pitch - g.pitch) >= .38) return false;
    if(abs(y.pitch - key) > .4) y.pitch = g.pitch;
    return true;
}

// A sharp change on an existing upper note can resemble an octave
// beneath it on the leading edge. Revisit after the peak.
inline bool risingOctave(const Poly& s, const Harmonics::Group& g) {
    if(s.now - s.pick.crest >= s.samples(2)) return false;
    for(const auto& v : s.held)
        if(v.id && abs(v.pitch - g.pitch - 12) < .65) return true;
    return false;
}

// A live voice has evidence in its own right. In a tie let two strong,
// precise measurements on its unshared partials confirm a fresh strike.
inline bool
unsharedAttack(const Poly& s, int slot, const Strike& rise, const Strike::Fit& fit, double floor) {
    const auto& g = fit.g;
    if(slot < 0 || s.now - s.held[slot].born <= s.samples(238) || g.hits < 7 || g.attacks < 5 ||
       fit.accuracy >= .115 || fit.purity <= .43 || s.pick.change <= 3.6)
        return false;
    auto f = rise.evaluate(s, g.key);
    int unique = 0;
    for(int h = 1; h <= 12; ++h)
        if(g.shape[h - 1] > .13 * g.novelty && !s.shared(slot, h * hz(g.pitch))) ++unique;
    return unique >= 2 && f.accuracy < .125 && f.g.hits >= 4 && f.g.attacks >= 3 &&
           f.g.novelty > max(.09 * s.energy, 2.4 * floor) && abs(f.g.pitch - g.pitch) < .26;
}
} // namespace pitch::clarity
