# Phase 4 · What survives a second bass attack?

**Decision.** Retain the native Relative study (replay mode 5) for comparison against Selective (1). Keep Joint (0) as the playable default. The biggest improvement was hearing a second upper pick without cutting a ringing neighbour. The biggest remaining uncertainty is how often the detector can do this on a played guitar part. All 85 unmodified development excerpts gave identical output for Selective and Relative. They lack a controlled example of this sequence. The [fresh session](21-fresh-session.md) is necessary for the [Phase 4 decision](04-roadmap.md#phase-gates).

## Intervention

The [previous study](16-phase4-duet.md) refitted the lower string after a confirmed bass re-pick. Its prediction could interpret a fading upper as a new attack and its release logic often cut notes during a temporary dip. The new experiment predicts what the two strings together would sound like over the same recent samples. Only one mixed DI enters the detector.

1. Keep the original staggered entry requirements. Once the lower re-pick is confirmed, fit the upper from two earlier residual windows ending 56 and 30 ms before the decision. Each Hann window spans about two bass periods, limited to 16–34 ms. Restore the lower pitch from the prior solo bank on re-entry. Retain the existing 1.2 s expiry of the solo prediction.
2. Every 4 ms project the recent mixture onto at most twelve upper harmonics. For a band shared with a bass partial, call the three complex observations A, B, C, spaced about 20 ms apart. Let L and U be the lower and upper complex rotations over that time, including decay. Two steady oscillators predict C as `L B + U (B − L A)`. This follows by subtracting the lower oscillator's predicted motion, advancing what remains at the upper rate and adding the new lower prediction. It avoids dividing by the spacing of two almost coincident frequencies. The implementation uses the actual sample spacings, with a first-order adjustment for unequal intervals. Rotation speeds come from the pre-change estimates. Exponential decay rates of 1.7 and 1.8 per second are working assumptions.
3. Compare the prediction error with the extrapolated upper vector. Small errors favour continuing both voices. An error opposed to the prior upper with limited perpendicular energy supports a mute. Large, persistent changes across multiple lines with substantial perpendicular energy support a fresh upper. A recent error floor limits reactions to an already poor fit. Two observations are needed for a new upper, with a 68 ms recovery interval. A new strike uses the same member, a new voice ID and a freshly initialized pitch bend. Neighbouring events stay independent.
4. The Verified variant requires a rise at the bass fundamental and surviving upper energy before the extra early bass rule can fire. It checks bands that brightened at upper entry before accepting a new attack. A broader version released the upper on *any* strong dip in those bands and cut real holds. Restrict the new check to proposed re-picks.
5. Relative compares bass presence with its recent gain. After a deep dip it delays upper decisions for 44 ms to let contaminated windows pass. When the bass really stops, refit the surviving upper waveform with its existing member and ID. This can hide a close upper re-pick during recovery. A possible common-period artifact an octave below the re-picked bass is also inhibited for 80 ms while both voices have support. This could suppress a genuine third voice. The two third-note controls per rate do not establish safety for earlier entries.

The [C++ predictor](../native/duet.hpp) uses a fixed eleven-column history. [Voice changes](../native/engine.cpp) occur at the current sample. No replay label, future sample or reference string reaches this path. The [offline driver](../native/replay.cpp) exposes modes 2 (continuation), 3 (earlier bass entry), 4 (verified entry) and 5 (relative bass level). None is mapped to a plugin parameter.

## Measured development results

The comparisons below use the same native executable, mono Float32-rounded samples, 64-sample blocks, fixed threshold 0.002 and 16 ms grace. The [scheduler](../bench/replay.mjs) charges one simulated work sample and waits for the next available boundary. A **complete** clip has every intended attack delivered by 30 ms and before its release, no extra starts, no open voices and no release more than 20 ms early or 50 ms late. This measure does not require perfect bend trajectories. Misses use the [scorer](../bench/score.mjs) with an 80 ms association window and 50-cent tolerance. A late match is counted in the denominator of timely starts.

Each cell gives **Selective → Relative**. Counts are clips or events, with the common denominator after the arrow. Matched delays show median and p95 in ms. Coverage is the percentage of scoreable five-millisecond reference frames with the matched voice sounding. Pitch is the median across clips of the within-clip p95 absolute error in cents on observed frames.

| Family and rate | Complete | Timely | Extra | Miss | Early / late | Matched delay | Coverage % | Pitch |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rebuilds 48 kHz | 29 → 80 / 90 | 246 → 281 / 288 | 19 → 0 | 42 → 2 | 38 / 33 → 0 / 4 | 21.13 / 28.44 → 21.13 / 28.44 | 73.84 → 94.77 | 19.52 → 20.86 |
| Rebuilds 44.1 | 27 → 70 / 90 | 230 → 271 / 288 | 16 → 0 | 43 → 2 | 29 / 31 → 1 / 5 | 21.50 / 30.14 → 21.79 / 30.14 | 76.48 → 94.39 | 20.11 → 19.92 |
| Variations 48 | 40 → 74 / 146 | 373 → 401 / 464 | 34 → 13 | 78 → 57 | 48 / 58 → 16 / 62 | 21.06 / 29.63 → 21.17 / 27.50 | 74.01 → 82.11 | 13.67 → 12.38 |
| Variations 44.1 | 40 → 65 / 146 | 360 → 384 / 464 | 29 → 13 | 78 → 49 | 54 / 49 → 21 / 43 | 22.04 / 30.25 → 22.09 / 30.25 | 73.83 → 83.03 | 16.09 → 15.75 |
| Decays 48 | 144 → 141 / 270 | 587 → 588 / 648 | 16 → 16 | 51 → 50 | 41 / 66 → 37 / 73 | 20.60 / 29.50 → 20.60 / 29.50 | 88.58 → 88.83 | 8.20 → 8.20 |
| Decays 44.1 | 134 → 132 / 270 | 575 → 576 / 648 | 9 → 8 | 41 → 40 | 47 / 65 → 43 / 70 | 21.25 / 30.07 → 21.04 / 30.07 | 89.19 → 89.44 | 8.20 → 8.20 |
| Recorded mixtures 48 | 32 → 54 / 150 | 284 → 295 / 480 | 39 → 31 | 150 → 140 | 13 / 79 → 0 / 69 | 23.46 / 35.48 → 23.46 / 35.48 | 62.30 → 64.88 | 16.41 → 16.41 |

All rows in this table had zero open voices at the end and zero scored swaps. Fewer premature cuts can expose more late releases. On ordinary decays that trade cost three complete clips at 48 kHz and two at 44.1 kHz. The measured rates and gaps are development evidence. The 146 variation clips contain about 2.85 minutes of full audio at each rate, so even 13 extras amount to about 4.57 per full minute. Active-only calibration must be assessed separately. No matched 1 FP/min comparison or independent generalization claim follows.

### What changed the result

- In the original [rebuilds](../bench/duet-cases.mjs), Selective caught the final upper re-pick within 30 ms in 1 of 18 at 48 kHz and 0 at 44.1. Relative caught **16 of 18 at each rate**. In `pickHigh_36_19_-10` at 48 kHz the control held G3 roughly 304 ms too long. Relative renewed it at 617 ms, 28 ms after its new attack, with the C2 member unchanged. The two weak fifths in `pickHigh_36_7_-17` and `pickHigh_47_7_-17` still missed the final attack. In the latter the first upper lasted about 320 ms too long.
- The [variations](../bench/reprise-cases.mjs) change phases, tuning, pick location, damping, timing and stiffness, and add bass dips and a third voice. We inspected these while developing Relative. They are development fixtures. Compared with Verified, Relative reduced extras during 24 bass dips from 15 to 8 at 48 kHz and 12 to 6 at 44.1. Verified completed one more original rebuild at 48 kHz. In `dipBass_46_19_-8` Relative kept the bass sounding where Verified released it at about 605 ms and restarted at 644 ms. In `stopBass_36_7_-8` the bass still lasted about 470 ms too long.
- The recorded-mixture experiment gates sustained portions of 15 date-A N01 and 12 N02 takes into 30 groups. Each group varies only the final action. The known targets are imposed envelopes and nominal pitches. Original pick transients, string coupling and player intent are missing. An early version applying phase changes alone made 66 extras, often exactly at a mute. Checking the raw bands was essential. On the 30 final upper re-picks the timely count rose from 4 to 15, with 9 fully complete sequences. Do not count reused takes as independent observations.
- The [paired summary](../native/paired.mjs) resamples whole synthetic families 10,000 times with seed 184421, equally weighting each parent. Descriptive 95% intervals for the change in complete percentage points at 48 / 44.1 kHz were +56.67 [41.11, 72.22] / +47.78 [31.11, 65.56] for 18 rebuild groups, +23.61 [10.42, 37.50] / +17.26 [5.56, 29.17] for 24 variation groups, and −1.11 [−2.96, 0.74] / −0.74 [−2.59, 1.11] for 27 decay groups. Shared generators, cross-rate siblings and inspection during tuning preclude treating these as population intervals.

## Controls and limits

Full native MIDI event hashes (time, type, member, value, velocity) matched Selective on all standard trial, rapid-picking audit, moving-neighbour, mains interference, long/close and unmodified recording cases at the available rates. This leaves substantial errors in common. The table gives timely starts / attacks, then extra starts. The matched pitch figure for crossings is the median of clip p95 errors, 12.30 / 12.93 cents at 48 / 44.1 kHz.

| Control | 48 kHz | 44.1 kHz |
| --- | --- | --- |
| Standard, 112 clips | 226 / 233, 0 | 212 / 233, 0 |
| Rapid picking, 72 | 276 / 288, 8 | 274 / 288, 8 |
| Moving neighbours, 90 | 220 / 225, 2 | 221 / 225, 4 |
| Mains interference, 48 | 32 / 48, 19 | 32 / 48, 24 |
| Close and long, 102 | 182 / 198, 3 | 183 / 198, 4 |

Mains interference left **17 / 18** voices open at the respective clip boundaries. The standard set still misses all six attacks of the dense example. The existing Joint rapid-picking reference remains stronger at 279 / 288 with three extras at 48 kHz and 276 / 288 with three extras at 44.1 kHz. A successful re-pick comparison does not warrant replacing Joint in the plugin.

On three selected rebuild groups, [gain and alignment tests](../native/offsets.mjs) changed one thing at a time. Each parent ran unchanged, with 3, 31 or 61 leading samples, or at +6 or −12 dB. For the 90 correlated examples per rate, Selective → Relative gave 34 → 63 complete and 35 → 15 extras at 48 kHz, 32 → 83 complete and 35 → 0 extras at 44.1. In particular `carry_47_7_-10` gained an extra at 31 samples of padding at 48 kHz. Onset alignment remains important. At each offset the common-prefix MIDI events of all five siblings agreed to the change sample.

### Noise and unmodified DI

All 85 unedited date-A excerpts at 48 kHz retained all 290 starts and 17 open voices at the cuts. Cues are unreviewed. Of 132 provisional targets, 122 had the same key within −50 to +120 ms. This is a navigation check. It cannot determine attack accuracy. There were 53 starts on scrape excerpts, 20 on clicks and 10 on brushes.

An [entry diagnostic](../native/entry-audit.mjs) measured the last 6 ms before each source decision without changing the detector. Rejecting strong second differences above 5% of signal RMS would leave 45 scrape starts and 19 click starts but only 116 nearby cues, including 3 of 6 B01 cues. Requiring at least 0.5 cycle correlation after a four-sample difference would leave 35 scrape starts, all 20 click starts and only 104 nearby cues. Raising it to 0.75 leaves 17 scrape starts and 66 nearby cues. These are static counts on the original proposals. A real rejection would change later state. Discard both filters. A bright attack is not reliable evidence of noise.

## Timing and correctness

Measured on AMD Ryzen 7 Microsoft Surface Edition, Windows 10.0.26200, Node v24.24.0. Native Release replay SHA-256 `422c50404ed9024cbc568fddab589c3c18056af045b881ed5455d90f3fb6f8a8`. Keep the executable and raw traces in the ignored workspace. The build and input digests, scorer rows, timings and optional event traces are recorded by [screen](../native/screen.mjs). The implementation uses fixed storage. Clang x64 layout reported 1,528,448 bytes for the engine core, including 2,336 for the continuation state. Layout is not a resident memory measurement.

The [schedule check](../native/verify-study.mjs) replayed 11 fixtures per rate in both orders through each mode at 32, 64, 128, 256 and a repeating variable block schedule. The 660 replays gave identical source events across block sizes and reset order after normalizing ID offsets. It checked future independence, a silence control, re-pick Off before On, distinct IDs, same-member reuse and both release orders on the C2 + G3 group. The separate Clang undefined-behavior sanitizer run also matched all 660 source streams without a diagnostic.

| Mode | Blocks | Mean µs | Worst clip p99 at width 64, µs | Peak across widths, µs | Width overruns |
| --- | --- | --- | --- | --- | --- |
| Selective | 186,260 | 24.95 | 128.4 | 487.0 | 0 |
| Verified | 186,260 | 24.41 | 109.0 | 289.1 | 0 |
| Relative | 186,260 | 24.54 | 106.5 | 434.8 | 0 |

Across the four larger screen jobs below, each of Selective and Relative processed 2,114,780 blocks, including short final blocks. Selective had nine overruns with a 2,898.6 µs peak and Relative had zero with a 542.7 µs peak. Jobs overlapped. These unpaced observations include host-machine scheduling variation. They do not establish a speed advantage, worst-case execution time, plugin callback safety, transport timing or live playability. The wrapper still exposes only the original modes.

The 76 JavaScript tests and Release VST3 host test passed. The old native smoke archive and the rebuilt Joint and Selective controls matched all 204 input and emitted MIDI hashes. Against JavaScript, all 204 agreed on note events and three Selective traces retained the [known pitch-event differences](18-v0.1-evidence.md). No installation or Live session change was made.

## Reproduction

Use fresh names under ignored `bench-out/`. The following Windows commands assume the [native toolchain](17-v0.1.md). Only the lines using `--dev`, `--remix` and the entry audit require the original private development material. Omit those switches and the DI-only commands for synthetic runs.

```powershell
.\native\build.ps1 -Test
node --test --test-isolation=none bench/*.test.mjs
node native/verify-study.mjs frozen4Verify
node native/screen.mjs frozen4Main 1,4,5 rebuilds variations --remix --trace
node native/screen.mjs frozen4Quick 1,5 trials audit crossings interference --trace
node native/screen.mjs frozen4Long 1,5 decays sustains --trace
node native/screen.mjs frozen4DI 1,5 --dev --trace
node native/paired.mjs 1 5 frozen4Main frozen4Quick frozen4Long frozen4DI
node native/entry-audit.mjs frozen4DI 5
node native/offsets.mjs frozen4Offsets
node native/compare.mjs frozen4Parity
```

For the additional sanitizer run, compile `native/replay.cpp` and `native/engine.cpp` with the same Clang toolchain using `-std=c++20 -ffp-contract=off -O2 -static -fsanitize=undefined -fno-sanitize-recover=all`. Point `PITCH_REPLAY` at that local executable for a separate verification run. Remove the override before timing. Each screen creates a new directory. Keep the earlier results for comparison.

## Phase decision

The development candidate is fixed for the next evaluation. No learned selector or playing-context changes were tested. The gate requires actual fresh performance evidence under matched false-start and compute budgets. Date-A cues still require independent review, and a rate sweep using approximate cues would give misleading false-start counts. Keep the new recordings sealed during date-A calibration. Use [the recording and review plan](21-fresh-session.md) before deciding whether Phase 5 is justified.
