#pragma once
#include "harmonics.hpp"

namespace pitch::clarity {
// Give credit for independently tuned harmonics. Measure their
// rotation on the original mix before subtracting any candidates.
template <int keys, int orders> struct Rotation {
    double weights[keys][orders]{};
    Z prior[PartialFrame::bins]{};
    template <class Fit>
    void measure(const Fit& fit,
                 const PartialFrame& frame,
                 const PartialFrame::View& data,
                 const PartialFrame::View& past) {
        double stride = tau * double(data.end - past.end) / frame.rate;
        for(int i = 0; i < PartialFrame::bins; i++) prior[i] = past.data[i].z * fit.phase[i];
        for(int k = 0; k < keys; k++) {
            double f = hz(Fit::first + k);
            Z advance = unit(-stride * f), mix = advance;
            for(int j = 0; j < fit.count[k]; j++) {
                auto& a = fit.atoms[k][j];
                auto delta = a.read(fit.rest) * a.read(prior).conj() * mix;
                double tolerance = stride * (7 + .02 * f * (j + 1));
                weights[k][j] = .25 + 1.03 * max(0., 1. - abs(delta.phase()) / tolerance);
                mix = mix * advance;
            }
        }
    }
};

// Slow beats between octave neighbours can sound like a new pick to
// the short spectral-change detector. Check for a steady partial as
// well as stable high-frequency detail before suppressing it.
template <class Tracker>
bool beating(
    const Tracker& s, int i, const Harmonics::Group& g, const Spectrum& sp, const double* x, double floor) {
    if(s.now - s.lastPick < s.samples(80) || g.attacks > 4 || s.pick.depth > 5.4 ||
       g.novelty > .32 * s.energy || g.change > .79)
        return false;
    auto& h = s.held[i];
    if(h.link || s.now - h.born < s.samples(68) || abs(h.pitch - g.pitch) > .65) return false;
    int count = 0;
    bool octave = false;
    for(auto& v : s.held)
        if(v.id && v.id != h.id) {
            count++;
            if(abs(abs(v.pitch - h.pitch) - 12) < .5) octave = true;
        }
    if(count < 3 || !octave) return false;
    auto edge = [&](int age) {
        double sum = 0;
        for(int u = 1; u <= sp.samples(16); u++)
            sum += sq(x[-age - u] - 2 * x[-age - u - 1] + x[-age - u - 2]);
        return sum;
    };
    double high = edge(0), past = edge(sp.samples(25));
    if(high > past * 1.48 || high < past * .64) return false;
    int n = sp.samples(22), d = sp.samples(18);
    double base = hz(h.pitch);
    for(int j = 1; j <= 10 && base * j < 4000; j++) {
        double w = tau * base * j / sp.r;
        auto a = sp.project(x, n, w), b = sp.project(x - d, n, w), c = sp.project(x - 2 * d, n, w);
        if(a.amp() < (n - 1) * max(.46 * floor, .033 * h.level) || a.amp() < .76 * b.amp() ||
           a.amp() > 1.29 * b.amp() || b.amp() < .76 * c.amp() || b.amp() > 1.29 * c.amp())
            continue;
        double phase = wrap((a * b.conj()).phase() - w * d);
        if(abs(phase) < .74 && abs(wrap(phase - ((b * c.conj()).phase() - w * d))) < .46) return true;
    }
    return false;
}

} // namespace pitch::clarity
