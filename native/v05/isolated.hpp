#pragma once
#include "poly.hpp"

namespace pitch::clarity {
// A second observation of an already sounding voice, never a source of
// fresh pitches. Subtract one delayed copy per neighbour so a dip on the
// tested string is still visible through the other notes. The raw mixture
// continues into every other tracker. Reusable per-instance storage.
struct Isolated {
    static constexpr int capacity = 1536;
    double signal[capacity];
    double delays[3]{};
    int count = 0;
    bool setup(const Poly& s, const Spectrum& sp, const double* x, int slot) {
        count = 0;
        int n = sp.samples(76);
        for(int i = 0; i < 6; i++) {
            auto& v = s.held[i];
            if(i == slot || !v.id) continue;
            if(count == 3) return false;
            double p = sp.r / hz(v.pitch);
            delays[count++] = p;
            n += int(p) + 1;
        }
        if(n > capacity) return false;
        std::copy_n(x - n, n, signal + capacity - n);
        for(int j = 0; j < count; j++) {
            int k = int(delays[j]);
            double a = delays[j] - k;
            n -= k + 1;
            for(int i = capacity - 1; i >= capacity - n; i--)
                signal[i] -= (1 - a) * signal[i - k] + a * signal[i - k - 1];
        }
        return true;
    }
    // Correct for the amplitude response of each interpolated delay.
    // Skip a harmonic when a neighbour nearly cancels it.
    double gain(double w, double rate) const {
        double power = 1;
        for(int j = 0; j < count; j++) {
            double p = delays[j];
            double step = w * p / tau;
            if(abs(step - rnd(step)) < 21 * p / rate) return 0;
            int k = int(p);
            double a = p - k;
            power *= (Z{1, 0} - unit(w * k) * (1 - a) - unit(w * (k + 1)) * a).power();
        }
        return std::sqrt(power);
    }

    struct Return {
        double then = 0, low = 0, here = 0, reset = 0, pitch = 0;
        bool good = false;
    };
    Return watch(const Spectrum& sp, double f, double floor) const {
        double w = tau * f / sp.r;
        double response = gain(w, sp.r);
        if(response < .6) return {};
        auto* y = signal + capacity;
        int n = sp.samples(16);
        double scale = 2 / ((n - 1.) * response);
        auto measure = [&](int pos) {return sp.project(y - sp.samples(pos), n, w) * scale;};
        auto cur = measure(0);
        double c = cur.amp();
        if(c < 1.6 * floor) return {};
        auto ref = measure(44);
        double a = ref.amp();
        if(a < 2 * floor || c < a * .12) return {};
        auto shift = [&](Z z, int delay) {
            double angle = w * sp.samples(delay);
            return (z * unit(-angle)).phase() / angle;
        };
        // First-order conversion from fractional frequency shift to semitones.
        double drift = 17.31234 * shift(cur * measure(4).conj(), 4);
        if(abs(drift) > .45) return {};
        double before = shift(ref * measure(56).conj(), 12);
        if(abs(before) > .024) return {};
        // Compare with the extrapolated phase of the *old* vibration.
        double delta = (cur * ref.conj() * unit(-w * (1 + before) * sp.samples(44))).phase();
        double b = min({measure(16).amp(), measure(12).amp(), measure(8).amp()});
        return {a, b, c, abs(delta), drift, true};
    }
};
} // namespace pitch::clarity
