# Phase 4 · Hearing another attack over a ringing note

**Decision.** Keep delayed waveform subtraction as a source of evidence for staggered entries. It resolves many octave and fifth attacks that were missed by the same period test applied directly to the mixture. Keep simultaneous entries and releases as separate problems. No variant is ready for a live instrument.

[Earlier fixed comparison](10-fixed-comparison.md) · [Measurement contract](02-benchmark.md) · [Reproduce](../bench/README.md#phase-4-waveform-prediction)

## Why this experiment

The [first recording inspection](08-date-a.md) found that the shared harmonic could get quieter when a second string entered. A new string can change the phase of the combined waveform. Looking only for increases in magnitude loses that information.

Two lines of work motivated the tests. Delay-based cancellation can identify repeating structure by looking for a minimum in the difference between a sound and its delayed copy. [De Cheveigné, 1998](https://pubmed.ncbi.nlm.nih.gov/9514016/), [review, 2021](https://doi.org/10.1177/23312165211041422). Musical onset work has also combined energy and phase instead of relying on either cue alone. [Duxbury et al., DAFx 2003](https://www.dafx.de/paper-archive/details/0tcHajFEIBBM9iMBk2kNnA). Those papers motivate hypotheses. The implementation, constants and measurements below are local experiments, with no imported code, models or data.

The critical detail is **when to subtract**. After both C2 and C3 have settled, a lag of one C2 period can cancel both. At the moment of entry, the older waveform contains the bass alone. Subtract it before the new note becomes part of the history. A simultaneous octave lacks that separate observation. There is no general way to distinguish all such intentions from a single mixture.

## Controlled comparison

We changed the evidence and tracking model relative to Phase 3. The causal attribution test therefore uses a new direct-waveform control with the same note policy. Comparing the whole new system against the older FFT tracker cannot isolate the effect of cancellation.

The original synthetic set has 233 attacks, 110 active clips, two additional silence/noise clips and 100 two-note pairs per rate. Results below use 48 kHz and 64-sample blocks, with a single simulated work sample per callback. The same scenarios at 44.1 kHz are a sensitivity check. The counts measure delivery to the neutral block sink. They exclude the synthesizer and hardware.

| Method | Clean by 30 ms / 233 | Pairs / 100 | Pairs without any extra start | Active extras |
|---|---:|---:|---:|---:|
| Direct period test | 143 | 8 | 8 | 40 |
| Subtract delayed waveform | 203 | 80 | 80 | 22 |
| Include estimated decay | 203 | 80 | 80 | 25 |
| Subtract stored voice shapes | 193 | 73 | 56 | 52 |

These are the guarded variants. In the earlier unguarded comparison, direct and delayed again gave 8 and 80 pair successes, but only 44 delayed successes had no extra start in the clip. Requiring a plausible cycle and rejecting a same-key echo soon after release mattered. That protection can mask real re-picks.

**Where it works.** The delayed method passed 12/16 upper-first cases at −30 ms, 0/16 simultaneous cases and 16/16 at each of +30, +150 and +500 ms. It also passed all four S01 pairs and all sixteen phase perturbations. Both rates gave 80/100 overall. The direct and delayed methods used the same active clips and different achieved false-start rates. Comparison at matched rates remains outstanding.

The 100 pairs come from only three generated families. Resampling those families equally for 10,000 paired draws gave an average delayed-minus-direct joint difference of +0.883 with a descriptive 95% range of +0.650 to +1.000. Equal weighting differs from the pooled difference of +0.720. The apparent precision does not represent uncertainty across players. The equal-family difference in clean-start fraction across all six active families was +0.097, with a range spanning −0.133 to +0.322. No holdout was consulted.

## How the stream works

1. [The stream](../bench/continuation.mjs) applies a 41-tap causal FIR and decimates by four. A mirrored ring holds past samples. The 20 input samples of filter delay stay on the clock. Every 2 ms, the tracker checks a trailing 8 ms span against candidate periods, with sample rounding on the source timeline. No block suffix, tuning sheet, note label or string hint is used.
2. For the delayed variant, estimate the old period from a view ending 24 ms before the current observation. Use the smallest integer number of those periods covering at least 24 ms. Interpolate the delayed waveform. The direct control skips subtraction. Separate tests estimated the gain from old cycles, jointly fitted gain and a small delay adjustment on older samples, or predicted a sum of tracked waveforms.
3. Test repetition on the difference with first-order pre-emphasis. The default comparison uses `x[n] − 0.92 x[n−1]`. The lower-emphasis arm uses 0.50. Both use the original filtered waveform for amplitudes. The default normalized difference limit is 0.14. Require a repeatable candidate over two hops, a minimum signal level, a plausible cycle and multiple partials. A 32 ms same-key block after Off targets subtraction echoes. The raw trial set also includes tests without that block.
4. Store one cycle per new voice in a 128-point table. Track projected amplitude and phase after subtracting other predictions. Each committed ID retains a member channel until Off. Bend range is ±48 semitones. Velocity is derived from onset level independently of the periodicity threshold. Up to six voices are allowed. The ordinary loss grace is 16 ms. On a stream break, stop and clear owned members and create a fresh instance. Unreleased voices are counted at file end before cleanup.
5. [Additional tests](../bench/prediction-plus.mjs) address short periods, interference and simultaneous attacks. A fractional shift fit reduces the bias toward a longer integer multiple of a high note. A lower candidate aligned to a higher held voice must show power away from that voice's multiples. The test is intentionally asymmetric to protect new upper octaves.
6. The simultaneous attack experiment looks for two distinct harmonic series on two successive 24 ms spectra after a rise. It needs three unshared peaks per series and more than 80% combined peak power. It declines integer-related roots. A separate phase increment tracker follows each sounding fundamental. This is a bounded two-voice experiment. The dense six-note chord still fails.

## Changes tested individually

- On the simultaneous bend fixture, projection onto two stored waves found both voices but dropped the moving one on its return. Using fundamental phase increments raised 48 kHz coverage from 73.3% to 98.0%. Observed motion RMS error increased from 21.0 to 28.9 cents. Those errors cover different portions of the trajectory. On vibrato, coverage was 98% in both arms and error worsened from 13.2 to 26.5 cents. A phase lock alone cannot solve pitch movement cleanly.
- With new synthetic phases, the grid gave 64/80 successes with a full bass, 66/80 with its first partial reduced by 24 dB and 66/80 with that partial removed. All higher partials and upper gains were fixed. Late releases rose from 21 to 40 and 41. Rapid repeats yielded only 30/48 timely attacks. A gain and register sweep found 24 extras on 20 attacks with ordinary delayed subtraction. Fractional lag plus the lower-note independence test reduced this to zero on that sweep and reduced the 24 single-string change cases from ten extras to one.
- A removed note can leave an inverted copy of itself in the difference. During overlaps, we checked whether the residual has the held pitch and a sufficiently negative projection against that voice for two hops. At 48 kHz this reduced late Offs from 21 to 3 but added two extra starts. A separately tested 80 ms protection interval after a new commit limits accidental releases during entry. It can also delay a real early mute. A 30 ms joint hit alone does not guarantee a good release.

## Guitar checks

The 85 Date A excerpts and their derivatives remain private development material. The 132 suggested cues are approximate. A nearby exact MIDI key from 50 ms before through 120 ms after a cue is a navigation diagnostic only. The observed playing times must be reviewed independently. No guitar precision, recall, velocity or latency score is claimed.

On the 15 N01 low-C takes the delayed test placed a nearby C2 start at three cues. Lower emphasis raised that to twelve. The three scrape recordings also went from 53 to 99 starts. Tightening the period error to 0.07 on that arm gave ten nearby cues and 51 scrape starts. All three variants were silent on the idle pickup. A quiet-input test gives little guidance about fret noise.

**Controlled insertions.** Each of the 15 bass excerpts supplied one short window. Add a generated C3 or G3 at 700 ms after the provisional bass cue, at the original offset or half an upper period later. Set the first 100 ms RMS to −6, −12 or −18 dB relative to the concurrent unmodified DI. This is offline fixture construction only. Replay the untouched and modified versions separately and verify the entire event prefix through the last sample before the intervention. The comparison requires a control with no starts for 80 ms, exactly one start in the modified branch within that window, correct initial pitch and delivery by 30 ms. For the stricter outcome the same previously emitted C2 ID must survive for at least 100 ms in both branches. It does not prove the bass pitch remained accurate.

| Same bass with added upper | Clean with bass / 180 |
|---|---:|
| Direct | 0 |
| Delayed | 80 |
| Fractional lag and independent lower partials | 82 |
| Gain and delay fitted on prior waveform | 83 |
| Lower emphasis | 106 |
| Lower emphasis plus prior fit | 109 |

The lower-emphasis arm delivered 47/60 at −6 dB, 35/60 at −12 dB and 24/60 at −18 dB. These are repeated manipulations of 15 recordings. The 700 ms offset allows time for the bass to stabilize and can hide an unacceptable initial attack. Natural finger contact, string coupling, actual bass mutes and near-simultaneous notes require separate validation. No derivative audio was saved.

## Putting the changes together

The final sequence adds a protected signed release to delayed subtraction (`settled`), then fractional lag and the lower-note independence check (`refined`), then the simultaneous-series detector and phase lock (`combined`), then lower pre-emphasis (`softCombined`). The gain-and-delay variant stayed separate because its synthetic extra-start and release results were mixed. These are comparisons on reused development material. Several individual failures informed the choices. The results cannot establish an unbiased best method.

| 48 kHz active, 233 attacks | TP / FP / FN | Clean by 30 ms | Pairs / 100 | Early / late Off | Hanging flags |
|---|---|---:|---:|---:|---:|
| Delayed | 205 / 22 / 28 | 203 | 80 | 6 / 21 | 12 |
| Protected release | 206 / 23 / 27 | 205 | 80 | 6 / 3 | 3 |
| Refined | 207 / 13 / 26 | 206 | 80 | 5 / 3 | 3 |
| Combined | 211 / 13 / 22 | 210 | 80 | 5 / 3 | 3 |
| Combined with lower emphasis | 211 / 12 / 22 | 210 | 82 | 2 / 2 | 2 |

For the last row, counts by 10/20/30/50 ms were 7/74/210/211. Matched median/p95 were 28.0/29.3 ms. Matched absolute Off p95 was 29.3 ms. Pitch coverage was 86.5%. At 44.1 kHz, counts were 6/58/196/211, matched median/p95 27.7/30.6 ms, coverage 85.5%, 14 extras and 80 pair successes. The deadline remains sensitive to the host block and sample rate. At both rates all 16 simultaneous grid pairs failed. All 48 bass-first grid pairs passed. The dense strum yielded no matched attack. The hum and click control emitted an unwanted voice still active at the end. That noise clip is reported separately from the active rates.

The independent synthetic stress recipe supplied 310 additional clips per rate. With the lower-emphasis combination at 48 kHz the 24 single-string changes and 20 gain/range clips all produced the intended attack with no extras. All three additional grids scored 64/80 and produced 12 extras each. On faster repeats only 29/48 attacks were timely. The two-voice bend example had 98% pitch-frame coverage, 28.9 cents moving RMS error and 7.0 cents maximum error on the neighbour. No actual string trajectory has been adjudicated.

On the controlled guitar insertions, the combined versions yielded 82 and 107 clean entries with uninterrupted bass respectively. The 80 ms protection kept an existing bass ID active across the checkpoint in every case. On natural recordings, lowering emphasis brought the nearby-key cue count from 89 to 119 of 132, but starts across the 85 excerpts rose from 346 to 474. Scrape starts rose from 51 to 92 and muted-pick starts from 29 to 45. The two versions left 17 and 27 voices active at excerpt boundaries, including censored tails. These are counts before explicit stop. Do not assume every clip end is a real mute.

## Cost and decision

**Reproducibility.** The matrix contains 33 configurations across multiple experiments, 17,081 run rows and 1,344 identical repeat rows. Cost passes are separate observations. The guitar insertions add 13 configurations × 180 paired checks. The final suite passed 39 automated tests. During review we found that the original scorer could mark explicit initial tuning on a reused member as inherited. The corrected scorer checks intervening bend and reset messages in delivery order. Replaying both combined versions on 224 inputs each removed 40 spurious tags, with identical event hashes and every other recorded result unchanged. Disregard the historical raw `inheritedBend` field from earlier runs. It does not enter the comparison tables.

In the last timing pass, the lower-emphasis combination had worst-clip callback p99 of 134.2 µs, maximum 831.8 µs and zero width overruns in 6,713 callbacks at 48 kHz/64 samples. Across two rates and six schedules, 9 of 62,473 callbacks missed the current-width budget, 11 missed the next boundary, the largest spike was 2.59 ms and the largest sampled process RSS increase was 5.96 MiB. These are short, single-thread JavaScript screens with measured callback time and simulated arrivals. The runtime allocates, and the memory observations include the harness. No live audio or DAW test was performed.

The final two active rates for the lower-emphasis combination were **4.26 and 4.98 false starts/minute**, both above the 1/minute target. Keep both front ends as research controls. Before considering a playing-mode change, compare the modes on independently labelled real attacks and noise at matched false-start rates. Prioritize the failure when simultaneous notes separate at a mute, rapid re-picks and the hum false start. Preserve the independent Date B session for the frozen test. Phase 4 remains open.
