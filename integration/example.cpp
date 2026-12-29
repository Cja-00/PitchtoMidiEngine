// Offline contract test. The host owns the audio clock and MIDI transport.
#include "engine.hpp"
#include <array>
#include <cmath>
#include <cstdio>
#include <numbers>

static bool check(int rate) {
    pitch::Engine detector;
    detector.prepare(rate);
    pitch::Options settings;
    settings.model = pitch::Model::Coupled; // player mode, version-specific defaults
    std::array<int, 8> held{};
    int ons = 0, offs = 0;
    pitch::Tick requested = -1;

    // A single synthetic C2 with attack and release ramps, followed by silence.
    for (int i = 0; i < 2 * rate; ++i) {
        double t = double(i - rate / 10) / rate;
        double di = 0;
        if (t >= 0 && t < 1.) {
            for (int k = 1; k <= 12; ++k)
                di += std::sin(2 * std::numbers::pi * 65.406391325 * t * k) / k;
            di *= .1 * std::min({1., t / .003, (1. - t) / .010});
        }

        pitch::Batch batch{};
        detector.push(di, settings, batch);
        if (batch.overflow) return false;
        for (int j = 0; j < batch.n; ++j) {
            const auto& m = batch.e[j];
            if (m.channel < 2 || m.channel > 7) return false;
            int& id = held[m.channel];
            switch (m.kind) {
            case pitch::On:
                if (id || m.id <= 0 || m.value != 36 || m.amount < 1 || m.amount > 127) return false;
                id = m.id;
                ++ons;
                requested = i + 1; // first unobserved sample, not measured delivery
                break;
            case pitch::Off:
                if (!id || id != m.id || m.value != 36) return false;
                id = 0;
                ++offs;
                break;
            case pitch::Bend:
                if (m.value < 0 || m.value > 16383) return false;
                break;
            case pitch::Control:
                return false; // no setup script in this detector-only run
            }
        }
    }
    std::printf("%d Hz: C2 On %d, Off %d, requested sample %lld\n",
                rate, ons, offs, static_cast<long long>(requested));
    if (ons != 1 || offs != 1 || requested <= rate / 10 || requested >= rate) return false;
    for (int id : held) if (id) return false;
    detector.reset();
    for (int i = 0; i < rate / 5; ++i) {
        pitch::Batch batch{};
        detector.push(0., settings, batch);
        if (batch.overflow || batch.n) return false;
    }
    return true;
}

int main() {
    return check(44100) && check(48000) ? 0 : 1;
}
