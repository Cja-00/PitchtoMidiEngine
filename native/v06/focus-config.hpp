#pragma once
// The upper bit selects the new tracker. Only the offline replay can
// ablate individual changes. The saved selector chooses a complete tracker.
namespace focus {
constexpr unsigned active = 1u << 31;
constexpr unsigned owner = 1;
constexpr unsigned support = 2;
constexpr unsigned returnPick = 4;
constexpr unsigned residual = 8;
constexpr unsigned innovation = 16;
constexpr unsigned protect = 32;
constexpr unsigned damp = 64;
constexpr unsigned pairHold = 128;
constexpr unsigned pairOff = 256;
constexpr unsigned upperHold = 512;
constexpr unsigned shortLoss = 1024;
constexpr unsigned softHold = 2048;
constexpr unsigned upperOff = 4096;
constexpr unsigned contactGap = 8192;
constexpr unsigned nearerEnd = 16384;
constexpr unsigned restrike = 32768;
constexpr unsigned reunion = 65536;
constexpr unsigned remaining = 131072;
constexpr unsigned passage = 262144;
}
constexpr unsigned focusDefault = clarityDefault | focus::active;
