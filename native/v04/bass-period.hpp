#pragma once
#include "dsp.hpp"

namespace pitch::low_string {
// The wrapper accepts 44.1 and 48 kHz. At the internal quarter rate
// the lag of MIDI 34 is at most 206 samples, including the guard
// on the low side of the mandatory C2 (36, 65.41 Hz).
constexpr int delayCapacity = 256;

struct Orders {
    double level, base = 0, odd = 0, other = 0;
    int count = 0;

    // Energy at orders that are not divisible by two or by three
    // helps distinguish a real low string from a shared period.
    Orders(const Spectrum& sp, const Shape& wave, double cutoff) : level(rms(wave.data(), 128)) {
        for(int h = 1; h <= 12; h++) {
            double a = sp.bin(wave, h).amp();
            count += a > cutoff * level;
            if(h == 1) base = a;
            if(h % 2) odd += sq(a);
            if(h % 3) other += sq(a);
        }
    }
};

// A plucked bass can change overall level rapidly while the ripples
// on its waveform already repeat. Compare both the waveform and its
// slope at exactly the same delay. Reject competing shorter periods.
inline Pitch broadband(const Spectrum& sp, const double* x) {
    int n = sp.samples(6.5);
    int high = int(std::ceil(sp.r / hz(34)));
    if(high + 1 >= delayCapacity) return {};
    double score[delayCapacity]{}, slope[delayCapacity]{};
    double ref = 0, edges = 0;
    for(int j = 1; j <= n; j++) {
        ref += sq(x[-j]);
        edges += sq(x[-j] - x[-j - 1]);
    }
    if(edges < .004 * ref) return {};
    auto corr = [](double dot, double a, double b) {
        return dot * (1 / (a + b + 1.e-16) + .5 / std::sqrt(a * b + 1.e-18));
    };
    for(int k = 5; k <= high + 1; k++) {
        double power = 0, cross = 0, hp = 0, dh = 0;
        for(int j = 1; j <= n; j++) {
            double b = x[-j - k], d = b - x[-j - k - 1];
            power += sq(b);
            cross += x[-j] * b;
            hp += sq(d);
            dh += (x[-j] - x[-j - 1]) * d;
        }
        slope[k] = corr(dh, hp, edges);
        score[k] = .65 * corr(cross, power, ref) + .35 * slope[k];
    }
    int best = 0;
    double rival = 0;
    for(int k = 6; k <= high; k++) {
        if(score[k] <= score[k - 1] || score[k] < score[k + 1]) continue;
        if(score[k] > score[best]) {
            if(k > best + 6) rival = max(rival, score[best]);
            best = k;
        } else if(k > best + 6)
            rival = max(rival, score[k]);
    }
    if(slope[best] < .355 || rival > score[best] - .085) return {};
    if(edges < .016 * ref && slope[best] < .64) return {};
    if(score[best] < .60 && (score[best] < .505 || edges < .052 * ref || rival > score[best] - .14))
        return {};
    double lag = best + parabola(score[best - 1], score[best], score[best + 1]);
    double pitch = midi(sp.r / lag);
    if(pitch < 35.62 || pitch > 39.43 || pitch - rnd(pitch) < -.20 || pitch - rnd(pitch) > .445) return {};
    return {lag, 1 - score[best], pitch};
}

// Find non-zero local maxima of autocorrelation. A smooth low string
// correlates extremely well with itself a few samples away from zero,
// even when there is no peak at that short delay.
inline Pitch body(const Spectrum& sp, const double* x) {
    int n = sp.samples(6);
    int high = int(std::ceil(sp.r / hz(34)));
    if(high + 1 >= delayCapacity) return {};
    double score[delayCapacity]{};
    double square = 0;
    for(int j = 1; j <= n; j++) square += sq(x[-j]);
    double best = 0;
    for(int k = 3; k <= high + 1; k++) {
        double power = 0, cross = 0;
        for(int j = 1; j <= n; j++) {
            double b = x[-j - k];
            power += sq(b);
            cross += x[-j] * b;
        }
        score[k] = cross * (1 / (power + square + 1.e-16) + .5 / std::sqrt(power * square + 1.e-18));
    }
    auto peak = [&](int k) { return score[k] > score[k - 1] && score[k] >= score[k + 1]; };
    for(int k = 4; k <= high; k++)
        if(peak(k)) best = max(best, score[k]);
    if(best < .67) return {};
    for(int k = 4; k <= high; k++)
        if(peak(k) && score[k] >= best - .075) {
            double lag = k + parabola(score[k - 1], score[k], score[k + 1]);
            return {lag, 1 - score[k], midi(sp.r / lag)};
        }
    return {};
}

} // namespace pitch::low_string
