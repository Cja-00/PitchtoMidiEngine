// Included inside namespace pitch. Zero is the unchanged Ensemble path.
// Individual passes are selectable only in the offline replay executable.
namespace fast {
constexpr unsigned damping=1u<<0;       // short rests, including near silence
constexpr unsigned period=1u<<1;        // isolated onsets
constexpr unsigned rising=1u<<2;        // spectral growth over ringing notes
constexpr unsigned phase=1u<<3;         // less exposed picks inside a chord
constexpr unsigned transition=1u<<4;    // removal of a replaced string
constexpr unsigned repeat=1u<<5;        // renewed, stable single-string period
constexpr unsigned harmonic=1u<<6;      // vetoes for upper and lower aliases
}
constexpr unsigned rapidDefault=fast::damping|fast::period|fast::rising|fast::phase|
    fast::transition|fast::repeat|fast::harmonic;
