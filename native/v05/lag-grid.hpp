#pragma once

namespace pitch {
// Adjacent delays have independent accumulators. Give the optimiser
// contiguous observations across delays while retaining the exact
// order of additions in time for every single correlation.
inline void lagGrid(const double* y, int width, int first, int last, double reference, double* d) {
    constexpr int lanes = 8;
    int k = first;
    for(; k + lanes - 1 <= last; k += lanes) {
        double dot[lanes]{}, power[lanes];
        for(int j = 0; j < lanes; ++j) power[j] = reference;
        for(int i = 0; i < width; ++i) {
            for(int j = 0; j < lanes; ++j) {
                double v = y[i + k + j];
                dot[j] += y[i] * v;
                power[j] += v * v;
            }
        }
        for(int j = 0; j < lanes; ++j) d[k + j] = 1 - 2 * dot[j] / power[j];
    }
    for(; k <= last; ++k) {
        double dot = 0, power = reference;
        for(int i = 0; i < width; ++i) {
            double v = y[i + k];
            dot += y[i] * v;
            power += v * v;
        }
        d[k] = 1 - 2 * dot / power;
    }
}
} // namespace pitch
