#pragma once
#include "rapid-config.hpp"
// Only offline replay selects individual changes.
namespace attack {
constexpr unsigned repeat     = 1u << 7;
constexpr unsigned separate   = 1u << 8;
constexpr unsigned change     = 1u << 9;
constexpr unsigned mixed      = 1u << 10;
constexpr unsigned bass       = 1u << 11;
constexpr unsigned dynamics   = 1u << 12;
constexpr unsigned ownership  = 1u << 13;
constexpr unsigned heldBass   = 1u << 14;
constexpr unsigned anchor     = 1u << 15;
constexpr unsigned upper      = 1u << 16;
constexpr unsigned pair       = 1u << 17;
constexpr unsigned fret       = 1u << 18;
constexpr unsigned landing    = 1u << 19;
constexpr unsigned mute       = 1u << 20;
constexpr unsigned chord      = 1u << 21;
constexpr unsigned quiet      = 1u << 22;
constexpr unsigned crossing   = 1u << 23;
}
constexpr unsigned articulateDefault=rapidDefault|attack::repeat|attack::separate|
    attack::change|attack::mixed|attack::bass|attack::dynamics|attack::ownership|attack::heldBass|
    attack::anchor|attack::upper|attack::pair|attack::fret|attack::landing|attack::mute|attack::chord|
    attack::quiet|attack::crossing;
