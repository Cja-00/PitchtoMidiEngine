# Phase 4 consolidation · fixed tracker

[Handoff](23-phase6-handoff.md) · [Experiment log](24-prototype-worklog.md) · [DI review and comparison](25-di-evaluation.md) · [Benchmark](02-benchmark.md)

## Decision on 24 December 2026

Use the fixed six-voice mixed-input tracker as the prototype candidate, with the earlier Joint engine available as a fallback. Keep the installed v0.1 unchanged. This is an engineering choice for the next two phases. The evidence does **not** pass the fresh-session, human review or equal-budget gates.

Use the [native replay](../native/replay.cpp) mode numbers below when following the log. The only observations are successive samples of the mono mix. There is no guitar score, per-string input, annotation, clip context, training set or future sample in this analysis. Stem combinations and reference curves exist solely on the bench. The implementation uses the project's C++ and standard library, with no learned weights or new runtime dependency.

| Modes | Difference |
| --- | --- |
| 0 / 1 / 5 | Original Joint, Selective, offline Relative. Keep historical experiments 2–4 unchanged. |
| 6 / 7 / 8 | Change only legacy retention to remove the absolute close floor, update the phase-aligned waveform, or follow partial magnitudes and phase increments. |
| 9 / 10 | New multi-F0 attack and sustain tracker with a single greedy pass or four nonnegative fitting passes. |
| 11 / 12 | Add faster pitch motion, then explicit re-articulation. |
| 13 | Add two-voice waveform evidence from Relative for shared partials and low-bass entry. The new tracker owns all public note IDs and channels. |
| 14 / 15 | As 13, with adaptive or partial solo tracking in the auxiliary waveform model. |

### What the player hears

[Engine](../native/engine.cpp) applies a 41-tap low-pass filter and divides the sample rate by four. A source-clock hop every 2 ms alternates between a short update and a full update. All timing includes the history needed to make a decision. For an inclusive observation at sample u, the earliest requested sample is u + 1. The wrapper carries a decision across a block end as necessary. A 64 ms trailing window is available for older tones without requiring every attack to wait 64 ms. A fast path can make a wrong decision, which is scored even if corrected.

* **Start.** A [short spectral change](../native/pick.hpp) and high-frequency edge help reject fret contact. A stable period can establish an isolated tone. In the [partial view](../native/partial-frame.hpp), compare with a completed spectrum 28 ms earlier. Propose groups from the first 12 harmonics, refit competing groups with [bounded coordinate descent](../native/harmonics.hpp), and look for growing orders that an apparent upper partial cannot explain. A newly formed stack and a note over a ringing voice need different evidence. A [complex subtraction pass](../native/stack.hpp) can revisit undecided chords once there is more frequency resolution. Each delay is charged.
* **Keep.** [Poly](../native/poly.hpp) has six fixed slots on members 2–7 and does not steal an occupied slot. A voice can ring indefinitely, subject to continuing evidence. Update partials independently of the original cycle phase. Use a local lag only for an unambiguous isolated tone and shorter fundamental phase increments high up. A linked pair can use the separate waveform model while it is supported. An upper isolated by a bass mute gets a chance to continue on the quieter residual. An exact shared harmonic remains intrinsically ambiguous.
* **Re-pick.** Ask for an independent change in several partials. A particularly clear re-strike can skip a second vote. Removing a loud bass can also make an apparent attack in the prediction residual. Check the total signal before renewing an upper ID. A verified re-pick closes the old ID, centres its member and sets the new bend before the new On. Velocity is derived from attack level, separate from the votes for opening.
* **Stop.** An independent trailing level and damping edge drive release, with a configurable loss grace period. A reset or host panic is separate from an acoustic release. No time limit kills a legitimate sustain. In a dense fit, the independent complex projection can track a line through beats. False retention when a different string continues a shared partial is still possible.

### Range and calibration

New Standard Tuning at A4 = MIDI 69 = 440 Hz uses the following pitches, with Hz calculated as 440 × 2^((key−69)/12). Pitch bend is encoded for a receiver range of ±48 semitones. A tracked voice is locally limited to ±5 semitones around the starting key. That conservative algorithmic range differs from the wire range.

| String | Open | MIDI | Hz |
| --- | --- | ---: | ---: |
| 6 | C2 | 36 | 65.41 |
| 5 | G2 | 43 | 98.00 |
| 4 | D3 | 50 | 146.83 |
| 3 | A3 | 57 | 220.00 |
| 2 | E4 | 64 | 329.63 |
| 1 | G4 | 67 | 392.00 |

The fretted test includes G6 (91, 1567.98 Hz), A6 (93, 1760.00 Hz), B6 (95, 1975.53 Hz) and C7 (96, 2093.00 Hz), with a separate three-semitone sweep up to D♯7 (99, 2489.02 Hz). New isolated roots start at 34.75 semitones or above and reach key 96. A1 (33, 55.00 Hz) is outside this attack range and stays a miss in the stress set. A very high string can have few harmonics below the analysis band. Test pitch headroom independently of sensitivity.

## Measured development evidence

The private `windowed` run, using the wrapper's 64-sample block end without a compute charge, gave the following results on [provisional development labels](25-di-evaluation.md). The same working point used a 0.002 threshold and 16 ms grace. These measurements are useful for debugging. Use paced, identical comparison boundaries to evaluate the plugins.

| Card | Intended | By 30 ms | By 80 ms | Extra starts | Early / late Off |
| --- | ---: | ---: | ---: | ---: | ---: |
| P05 | 3 | 1 | 3 | 0 | 0 / 0 |
| P02 | 24 | 8 | 22 | 2 | 0 / 1 |
| P01 | 95 | 85 | 89 | 11 | 2 / 4 |
| P03 | 182 | 124 | 170 | 4 | 4 / 14 |
| P04 | 90 | 79 | 90 | 10 | 2 / 9 |
| N01 | 15 | 0 | 14 | 1 | 0 / 4 |
| N02 | 12 | 0 | 12 | 0 | 0 / 2 |
| N06 | 6 | 0 | 6 | 0 | 0 / 2 |
| Z01 | 6 | 0 | 6 | 8 | 3 / 1 |
| Total | 433 | 297 | 412 | 36 | 11 / 37 |

By 30 ms, 296 were clean-first. Matched attack median/p95 was 24.6/56.7 ms. The two extra P02 starts are late C3s following long build-ups, counted as two misses and two extras. The first two P01 octaves include early dark preparatory sounds. P03 includes weak repeated E♭4 entries and ambiguous ringing lanes. P04 retained all 90 intended attacks but generated audible-risk doubles. The first P05 ID remains the original ID throughout each interval after delivery. N06 is still active at file end. Keep the 22 hangs under the provisional release definition, including several P03 cases with ringing or inferred lane transitions. An open voice at a file cut never counts as an accurate Off.

### Single-factor checks on the fixed build

The new `candidate` executable reproduced all nine `windowed` event hashes. In `ablation` each variant was run on identical inputs, with the same threshold, grace and scorer. The timing column is unpaced mean wall time per 64-sample block under varying concurrent load. The identity measure is the fraction of valid intended grids present on the matched voice within 50 cents. Attack denominators are 433 throughout.

| Mode | By 30 ms | By 80 ms | Extras | Early / late Off | In tune on ID | µs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 6 · no close floor | 193 | 236 | 200 | 50 / 47 | 38.3% | 26.9 |
| 7 · adaptive | 175 | 222 | 193 | 26 / 85 | 58.4% | 27.7 |
| 8 · partials | 182 | 226 | 188 | 25 / 87 | 53.8% | 29.7 |
| 9 · greedy | 202 | 290 | 28 | 5 / 44 | 83.4% | 29.3 |
| 10 · refit | 204 | 294 | 28 | 7 / 47 | 84.5% | 28.9 |
| 11 · motion | 199 | 290 | 26 | 7 / 58 | 84.2% | 29.5 |
| 12 · re-pick | 292 | 412 | 28 | 9 / 38 | 93.9% | 29.1 |
| 13 · coupled | 297 | 412 | 36 | 11 / 37 | 93.9% | 54.1 |

The strongest simpler alternative is 12. It gave the same total associations at nearly half the cost, with five fewer P04 extras and three fewer Z01 extras. But on the 112 synthetic trials at 48 kHz, 12 delivered 118/233 by 30 ms, missed 99 attacks and completed seven trials. Mode 13 gave 226/233, one miss and 107 complete. Neither produced an extra. At 44.1 kHz, 108 vs 212 timely and 97 vs one miss. The quiet second note can have all its partials shared with an existing strong note. Retain the pair fit for the prototype. Do not claim that it wins on every playing style.

### Contradictions worth retaining

* Removing the absolute close floor left the P05 failures in place. Both alternative trackers kept the tone but did not fully solve the initial pitch or mute. Five-minute holds with aligned harmonics, controlled phase drift, changing amplitude or colour produced 30/30 successes per legacy retention arm at two rates. Letting stiff-string partials accumulate independent phase offsets broke 8/8 on original Joint and 8/8 without its absolute floor. Both alternative retention arms passed those eight. The [hold test](../native/hold-test.cpp) also checks silence, noise, impulse trains, independent sensitivity, hard stop and recovery.
* In a 48 kHz screen of 210 string exercises the explicit handover raised complete trials from 185 to 199 and reduced early releases from 16 to 2 with 491/504 timely and one extra. On the 150 date-A remixes, 54 were complete with 295/480 timely, 130 misses and 14 extras. Relative was competitive with 54 complete, 295 timely, 140 misses and 31 extras. These are shared-source derivatives.
* Common entries remain difficult. On the 96 synthetic cluster screen, one development fit reached 392/456 by 80 ms but just 24 by 30 ms with 75 extras. The shorter fit delivered 119 by 30 ms with 138 extras. Accepting unconfirmed new groups increased early delivery but also the number of wrong starts. Preserve the slower policy. No product latency target has been met on dense chords.
* The nine-point sweeps of three fixed legacy modes did not reach 2 active extras/min. The new default also missed that exploratory ceiling at 22/10.523 = 2.09 active extras/min. At −12 dB it reached 20/10.523 = 1.90 but matched just 387/433 instead of 412 and delivered 280 instead of 297 by 30 ms. No setting reached the 1/min primary target. Comparison at that target or equal compute remains inconclusive. The many exploratory revisions and one reviewer make these diagnostics optimistic.

### Late cuts on long octave pairs

The original choice failed four of 32 five-minute pair tests. With independently drifting octave partials it cut the low C around 149.7 s and the upper C around 219 s at 48 kHz. In the broad `rescue` variant, unshared harmonics of the lower note could support its ID when the pair model deteriorated. Removing the bass could still leave an apparently convincing upper. Checking the isolated survivor reduced a measured bass release lag from 374 to 38 ms.

Across 36 controlled set/rate cells and the remixes, this broad exception added 16 complete cases and 21 timely notes with four fewer extras. However, 33 matched releases moved beyond 200 ms late and only eight moved back. The low re-pick in `variations/hold_46_19_-16` at 44.1 kHz merged, changing the offset from +16.4 ms to +650.6 ms. A date-A remix `hold_N01-13_48` changed from +18.5 to +551.8 ms. Reject the broad version.

The final rule requires **both** voices to have passed the existing 1.2 s prediction horizon. Evidence for retaining the low ID does not increase its subtraction strength. The narrower rule matched the original counts in all 37 cells. Across 5,685 inputs including date-A originals, 49 event hashes differed, 37 on controlled sustains and 12 on date A. No start counts changed. One scored release moved, by +17.4 ms on `lateBass_49_12_-18` at 44.1 kHz. Three unscored date-A takes changed releases including two fewer open voices at the cut. In `N03-A1` the assigned survivor actually reversed, an important uncertainty on unlabelled material. P95 pitch error in these scored cases was unchanged or smaller by up to 0.86 cents. The initial five-minute checks at 44.1 kHz measured +38.0 and +32.0 ms on the dispersed octave in the two release orders.

The final compiled executable reproduced all nine development event streams at +0 dB. Seven of 72 non-default traces changed, all above 0 dB. No matched or extra start counts changed. `LockedRates` contains all 36 operating points, active exposure and paired rates. The +12 dB setting gave 96 extras at 410 matches. Raising sensitivity cannot explain or repair the long cuts.

Use [the command and decision log](24-prototype-worklog.md) and the ignored `bench-out/p6/` records, including the full traces, onset reasons, deadlines and failures. Product acceptance requires independent real play, more than this session, appropriate gain matching and an intact route.
