#pragma once
#include "articulate-config.hpp"

// Only the offline harness selects individual changes. The player has
// the single fixed Clarity path and an Articulate comparison.
namespace clarity {
constexpr unsigned pluck      = 1u << 24;
constexpr unsigned decay      = 1u << 25;
constexpr unsigned filter     = 1u << 26;
constexpr unsigned quiet      = 1u << 27;
constexpr unsigned resolution = 1u << 28;
constexpr unsigned lift       = 1u << 29;
constexpr unsigned contact    = 1u << 30;
}
constexpr unsigned clarityDefault = articulateDefault | clarity::pluck | clarity::decay |
    clarity::filter | clarity::quiet | clarity::resolution | clarity::lift | clarity::contact;
