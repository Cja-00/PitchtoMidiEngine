# Phase 2 · Verification record

**19 December 2026 local session · protocol phase2-1 · in progress.** The host-independent tools and synthetic dry run are ready. The [Phase 2 exit](04-roadmap.md#phase-gates) still requires real recordings, reviewed labels and evidence from the target route. These checks exercised a scripted responder. No detector, production plugin or trained model was built or evaluated.

[Run commands and contracts](../bench/README.md) · [NST player sheet](05-nst-recordings.md) · [Live 11 and Surge XT test](06-live11-surge.md)

**21 December update.** [Development session through B01](08-date-a.md) covers the first recordings, 270 scripted replays, interference controls and remaining review items. The original synthetic results below predate the recording session.

## Evidence collected

| Check | Observed outcome |
| --- | --- |
| Environment | Windows NT 10.0.26200, AMD Ryzen 7 Microsoft Surface Edition, x64 Node 24.24.0, built-in modules only. |
| Automated tests | 20 passed, 0 failed. Golden and corrupted events, opaque capture, clocks, prefix changes, block offsets, stalled work, dry reversals, WAV handling, controlled mixtures and MIDI export. |
| Generated material | 32 mono WAVs across two rates. Four deliberately ambiguous examples excluded. Inputs include a changing bass, weak and missing fundamentals, entries and both mute orders, bends, vibrato, limits, hum and silence. |
| Replay | 28 eligible clips × 6 block schedules = 168 runs per pass. All supplied attacks matched with no extra or open voice in this scripted positive control. |
| Repeatability | Independent generations agreed on deterministic SHA-256 `f14db88b614919b24d1ed2b5565695984ed3bb62cf7522675f04abaeaae11ca1`. Wall time and memory excluded from that hash. |
| Hand-written N03 | Two matches, delays 33.33 and 21.33 ms. Counts by 10, 20, 30, 50 ms were 0, 0, 1, 2. Correct joint upper entry at 30 ms. |
| Intentional faults | 41 ms missed the 30 ms deadline. 81 ms produced an FP and FN. Wrong-first octave, duplicated repeat, missing Off, channel inheritance, wrong motion and ID swap were caught. Prefix checks caught both within-block leakage and false whole-file dependencies. |
| Pacing smoke test | One two-second 48 kHz C2+C3 scripted take, 64 samples, 1500 callbacks. Zero observed width-budget misses in that run. Callback p99 14.8 µs and maximum 239.3 µs. Only the scripted callback is timed. Pacing uses CPU. This is not a stress test or a plugin performance estimate. |
| Split and M01 smoke test | Six temporary synthesized stem WAVs, two dummy dates. Inventory and audit passed, the CLI rendered all 80 combinations. An intentional cross-split derivative was rejected in the unit test. No real player recordings processed. |
| MPE offline | Eight variants per rate, including a deliberate range mismatch. MIDI export read back with intact sample ticks. Each of 16 Windows sender preflights prepared 179 messages and sent zero. |

Outputs are local and Git-ignored. See `bench-out/demo/manifest.json` for the current tool hashes and `bench-out/demo/ledger.csv` for per-clip deadlines. The source fixtures and commands recreate them in a new folder.

## Outstanding at the first review

The [later handoff](09-phase2-review.md) supersedes the initial inventory and recording status below. All nine development cards are present.

1. **2.3, physical route.** Inventory found Live 11 Intro 11.3.42 and Surge XT 1.3.4. The WinMM scan returned Microsoft GS Wavetable Synth as the only output and no inputs. No dedicated loopback pair or verified scripted VST3 audio-effect sender was available. No test message went to a synth. This is a missing test endpoint, not evidence of Live dropping expression. Capture the direct receiver and Live paths separately. Inspect an appropriate event bus before deciding on VST3. A port result alone cannot retire that question.
2. **2.6, NST reference set.** Date A is checked through B01 and the player authorized local benchmark scoring of those recordings. Z01, the final tuning check, reviewed labels and a separate sealed date B remain open. Use only reviewed stems from the same partition for scored M01.
3. **2.7, review.** Repeat the external capture and cost checks with exact rig settings, record limits and deviations, and review the exit evidence. Keep detector selection and implementation in Phase 3.
