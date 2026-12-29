// Delay-score equivalence test. Pseudorandom numeric vectors, no audio I/O.
#include "lag-grid.hpp"
#include <array>
#include <bit>
#include <chrono>
#include <cstdint>
#include <cstdio>

static void reference(const double* y, int w, int first, int last, double ref, double* d) {
    for(int k = first; k <= last; ++k) {
        double dot = 0, e = ref;
        for(int i = 0; i < w; ++i) {
            double v = y[i+k];
            dot += y[i] * v;
            e += v * v;
        }
        d[k] = 1 - 2 * dot / e;
    }
}

int main() {
    constexpr int count = 1024;
    std::uint32_t state = 9307;
    std::array<double, 384> x;
    std::array<double, 256> a, b;
    std::uint64_t tested = 0;
    std::int64_t scalar = 0, blocked = 0;
    for(int row = 0; row < count; ++row) {
        for(double& y : x) {
            state = 1664525u * state + 1013904223u;
            y = (state * (1. / 2147483648.) - 1.) / (row % 7 == 0 ? 65536 : 1);
        }
        int w = std::array{33, 36, 88, 96}[row % 4];
        int first = 2 + row % 5, last = 204 + (row / 4) % 24;
        double ref = 0;
        for(int i = 0; i < w; ++i) ref += x[i] * x[i];
        a.fill(-7);
        b.fill(-7);
        auto measure = [&](auto fn, double* out) {
            using namespace std::chrono;
            auto begin = steady_clock::now();
            fn(x.data(), w, first, last, ref, out);
            return duration_cast<nanoseconds>(steady_clock::now()-begin).count();
        };
        if(row % 2) {
            scalar += measure(reference, a.data());
            blocked += measure(pitch::lagGrid, b.data());
        } else {
            blocked += measure(pitch::lagGrid, b.data());
            scalar += measure(reference, a.data());
        }
        for(int k = 0; k < int(a.size()); k++) {
            if(std::bit_cast<std::uint64_t>(a[k]) != std::bit_cast<std::uint64_t>(b[k])) {
                std::fprintf(stderr, "row %d index %d differs\n", row, k);
                return 1;
            }
        }
        tested += last - first + 1;
    }
    std::printf("%llu scores equal, %d guarded arrays, scalar %.0f ns, blocked %.0f ns per call\n",
                (unsigned long long)tested, count, scalar / double(count), blocked / double(count));
}
