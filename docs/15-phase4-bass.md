# Phase 4 · Quiet entries over sustained bass

**Decision, 21 December 2026 UTC.** Keep `verifiedStrike` as the reference. Take the frequency-dependent predictor in `riseBank` forward as an offline challenger. It substantially improves the first upper attack over a *steady* inharmonic bass. Do not promote it to the default. A shared timing correction in `driftBank` helps when the bass moves, but loses a possible real C3 on Date A. Both candidates struggle with simultaneous attacks and releases.

[Previous attack experiment](14-phase4-excitation.md) · [Benchmark rules](02-benchmark.md) · [Run instructions](../bench/README.md#phase-4-bass-prediction) · [Roadmap](04-roadmap.md)

## Diagnosis

The [previous detector](../bench/excitation.mjs) subtracts an older waveform shifted by approximately a whole number of bass cycles. A single delay that lines up the fundamental can leave an appreciable fraction of a stretched upper partial. The following tests isolate how much that matters for this engine.

The [factor screen](../bench/bass-cases.mjs) uses C2 (MIDI 36, 65.41 Hz), G2 (43, 98.00 Hz) and D3 (50, 146.83 Hz). The upper is a fifth, octave or 19 semitones higher. Each condition crosses three roots, three intervals, two level settings and both release orders. The −12 and −18 dB settings scale the pluck generator before its spectral envelope. The quieter note starts roughly 160 ms after the lower one. The synthesis law for partial h is `h f₀ √(1 + B h²)`. The two stiffness coefficients are 0.000070 and 0.000035. Pick positions multiply the modes by a sine at fractions 0.186 and 0.127 of the string length. These are controlled synthesis parameters. No such values enter detection.

| Change from harmonic pair | Baseline proposal | Pass period test | Timely baseline | Timely riseBank | With both releases, riseBank |
|---|---:|---:|---:|---:|---:|
| None | 36 | 36 | 28 | 36 | 36 |
| Bass stiffness | 14 | 0 | 0 | 36 | 34 |
| Upper stiffness | 36 | 36 | 28 | 36 | 35 |
| Bass pick position | 36 | 36 | 32 | 36 | 36 |
| Upper pick position | 36 | 34 | 22 | 36 | 36 |
| Both stiffnesses | 14 | 0 | 0 | 36 | 34 |
| Both stiffnesses and positions | 6 | 0 | 0 | 36 | 35 |

Counts are out of 36 at 48 kHz. A proposal is a residual pitch within 50 cents during the first 30 ms, before delivery. Passing here requires a repetition error at most 0.14 on at least one such frame. The last column requires both attacks by 30 ms, no extras or open notes and both releases within 20 ms early to 50 ms late. The baseline's failure with the stiff bass occurred **before** the final attack check. Weakening that check alone could not recover these notes.

The three roots share phases across levels, interventions and release orders. These 252 paired clips are not independent performances. A further 24 distinct bass-only controls per rate had no extra starts with either final method. Timely upper entries were 110 → 252 at 48 kHz and 106 → 252 at 44.1 kHz. Extras across the full screen changed from 2 to 0 and 5 to 1 respectively. The remaining 44.1 kHz extra was on `harmonic_43_19_-18_high`. Four early and two late releases remained at each rate.

## What the detector does

The [predictors](../bench/bass-prediction.mjs) use only the mono history and current voice estimate. The [existing stream](../bench/continuation.mjs) supplies causal downsampling, residual pitch search, pitch tracking, confirmation, voice IDs and ordered events. There are no new dependencies or fitted weights.

1. **Predict one established lower voice.** The new path requires about 100 ms on one voice in MIDI 33–60. The search restarts after a gap in solo tracking. It analyzes at one quarter of the input rate. For up to 36 partials, two trailing Hann projections estimate phase advance and exponential amplitude slope. The projection lengths are four estimated periods clipped to 24–72 ms. Centres are separated by 0.61 periods. The phase difference after removing the carrier gives the frequency correction. Estimates from partial six onward guide where to look for the next one. A missing or poorly resolved bin can mislead that extrapolation.
2. **Test the forecast before using it.** For the checked methods the fit ends 36 ms before its scheduled reference time. A further 10 ms of already available history tests the prediction. Relative RMS error above 7.5% routes the frame to the previous single-delay comparison. For the distributed versions, six groups of at most six partials are built across six 2 ms hops. The first hop uses history that already ends about 26 ms before that hop. A second buffer keeps the previous estimate available until the new one is complete. Actual sample counts, including 44.1 kHz rounding, set the phase. No waiting is concealed or delivery backdated.
3. **Look for a new pitch in the difference.** Retain the normal pitch, shape and periodicity tests. With a validation error of at most 3.5%, the residual can supply the level evidence when the original mixture masks a rise. Require a pitch at least four semitones higher, error at most 0.065, three substantial partials and level at least four times the validation error in amplitude. A key released during the same bass still needs the original mixed-level check. This prevented the loss of a previously missed sustain from reissuing an octave on the fixed comparison.
4. **Test the old harmonics as an alternative explanation.** For a candidate near a multiple k of the bass frequency, synthesize the predicted partials divisible by k. Veto a residual with absolute correlation above 0.88 against that series over 10 ms. Retain a short veto while the model becomes unreliable. If repeated positive correlation exceeds 0.97, fit a common level change to that subset and keep a forecast for up to 52 ms. A genuine new note may then be audible in the difference. When two detected notes suggest a third below both, ask for energy outside the union of their harmonics.
5. **Check slow beating and disappearance.** Compare with past forecast errors from roughly 24–38 ms earlier. When errors were already high and the current error has not risen enough, fall back to the old detector. In `riseBank`, the residual-based exception to the mixed-level gate additionally requires growth in at least two upper harmonics compared with the prediction. During an overlap, two successive returns close to the earlier bass alone can release the upper. This check expires after 0.8 s. Other releases and re-picks still use the existing tracker.

`guardedBank` calculates a complete fit at once. `slicedBank` spreads this work across hops. `carriedBank` adds the short level-adjusted continuation, `historyBank` checks past forecast errors and `riseBank` adds the two-harmonic rise requirement. All choices are explicit experimental settings.

The coherent-change rule is a hypothesis. A genuinely synchronous, phase-aligned octave can be acoustically indistinguishable from changing only the even bass harmonics. A recent veto can also suppress a real attack. The tests pair both interpretations where feasible.

## Alternatives

All counts in the next table use the entire 48 kHz factor screen, with 252 intended upper entries. Extras include the bass-only controls. Results are local measurements and represent different operating points.

| Method | Difference from reference or precursor | Timely upper | Extras |
|---|---|---:|---:|
| verifiedStrike | Single delayed waveform | 110 | 2 |
| equalizer | Regularized 17-tap filter around the delay | 188 | 5 |
| shaped | 31 taps | 200 | 5 |
| phaseBank | Per-partial frequency, constant amplitude | 132 | 41 |
| decayBank | Add per-partial decay | 168 | 61 |
| stretched | Follow estimated stretch across partials | 214 | 60 |
| checkedBank | Older fit with separate validation interval | 214 | 12 |
| exposedBank | Allow strong residuals to establish an attack | 252 | 10 |
| singleBank | Require uninterrupted solo history | 252 | 0 |
| riseBank | Distributed fit with the subsequent checks above | 252 | 0 |

The 17-tap filter was a useful simpler comparator. It recovered all 90 initial upper attacks on the earlier `crossings` set at 48 kHz, though only 188 of 252 on the factor screen. A shorter three-cycle fit limited to 32 partials lost 44 timely factor entries. Requiring stronger rejection of correlated residuals at 0.78 lost four. That is why the alternatives remain separate.

On the older `crossings` bank, `riseBank` improved timely first upper attacks from 14 to 90 at 48 kHz and from 10 to 90 at 44.1 kHz. Second picks rose from 6 to 12 of 45 and from 3 to 12. The first note now exists for the re-pick tracker to follow, but most of the re-picks still fail. At 48 kHz, 25 releases were late and absolute Off p95 reached 386 ms. Only two releases had been late with the baseline, which had missed 115 of the 225 attacks.

## Quiet entries, harmonic changes and bass movement

The `arrivals` screen has 12 parent groups, four bass pitches at MIDI 36, 40, 45 and 49 with three seeds each. Each parent has beating and independently damped partials. Compare it alone, with the even or every third partial boosted, with a noise burst, and with nine actual entries spanning three intervals and three generator levels. Counting the same upper in multiple conditions as independent evidence would overstate certainty.

At **each** rate, timely upper attacks rose from 1/108 with `verifiedStrike` to 108/108 with both `riseBank` and `driftBank`. Extras dropped from 25 to zero across the 156 clips. The intermediate `exposedBank` triggered on all 24 boost-only controls at 48 kHz. This is why a good subtraction error alone cannot authorize a note. A paired bootstrap of 10,000 draws of whole root and seed groups gave a gain of 99.1 percentage points, with a 95% interval of 97.2 to 100 at each rate. This describes variation across these twelve synthetic groups. We inspected and iterated on these cases. All results here are development results.

Releases remain much harder. At 48 kHz only **30, 26 and 11 of 36** entry clips met the full clean criterion at −12, −18 and −24 dB respectively with `riseBank`. Across all 264 attacks there were 11 early and 30 late releases. Absolute release error p95 was 205 ms despite the median and p95 matched onset delays of 21.3 and 29.3 ms. Observed pitch coverage was 94.5%, mean of clip p95 pitch errors was 7.87 cents and the scorer found no swaps. At 44.1 kHz there were 9 early and 26 late releases, with 204 ms p95 absolute error.

### What happens if the pitch changes?

The `proofs` pairs test the same upper with a steady lower note, with ±13 cents of 4.8 Hz bass vibrato, and with an overtone swell starting 36 ms before the upper. Each has a matching control without an upper. The screen was added after `slicedBank` and then used to develop the other methods. There are 18 opportunities per condition at each rate.

| Method at 48 kHz | Steady | Vibrato | After swell |
|---|---:|---:|---:|
| verifiedStrike | 2 | 1 | 1 |
| slicedBank | 18 | 3 | 0 |
| riseBank | 18 | 1 | 16 |
| shiftBank | 18 | 5 | 16 |
| driftBank | 18 | 13 | 16 |

A fixed bank can misalign during subtle vibrato. On `movingEntry_36_8719_12` at 48 kHz, the validation error of `riseBank` exceeded 20% as the new note arrived. We tested two small adjustments when validation error exceeds 3.5%. The first allows a common shift of up to 12 quarter-rate samples. The second also allows up to ±1.8% change in the time scale. Both use a coarse search and three bounded least-squares refinements. They resample an extrapolation of the earlier bass using cubic interpolation. All components share one correction. The fitted frequencies and gains stay fixed.

These alternatives adapt to audio through the current hop. They fit the correction separately on the validation and current intervals, so the corrected validation error is partly an in-sample measurement. This can absorb the new note or misalign the harmonic veto, which still uses the original phases. At 44.1 kHz the drift correction recovered 11/18 moving entries, compared with 1/18 for `riseBank`. Only 10/18 at 48 kHz and 7/18 at 44.1 kHz also met the clean criterion. Both final variants avoided extras on all 54 single-bass controls at each rate.

The same screen includes nine cases where a true low note joins two ringing upper notes a fifth apart and nine where it never arrives. At 48 kHz `riseBank` detected all nine real third attacks within 30 ms, with seven late releases across those clips. Two false starts remained in the fifth-only controls. Check the third-string example in the viewer before treating prevention of subharmonic errors as solved.

## What changed outside the new cases?

The table counts *all* intended attacks delivered within 30 ms, then extra starts across the whole set. Each arrow compares `verifiedStrike` to `riseBank`. Both rates use the same musical cases. The 64-sample replays charge one sample of simulated work per callback plus scheduling. Timing measurements are separate.

| Screen | Attacks per rate | 48 kHz timely | Extras | 44.1 kHz timely | Extras |
|---|---:|---:|---:|---:|---:|
| factors | 528 | 386 → 528 | 2 → 0 | 382 → 528 | 5 → 1 |
| arrivals | 264 | 157 → 264 | 25 → 0 | 157 → 264 | 25 → 0 |
| proofs | 207 | 132 → 188 | 38 → 2 | 131 → 189 | 40 → 2 |
| fixed | 233 | 226 → 226 | 0 → 0 | 212 → 212 | 0 → 0 |
| crossings | 225 | 110 → 192 | 5 → 4 | 103 → 192 | 6 → 4 |
| gestures | 270 | 246 → 246 | 28 → 26 | 248 → 248 | 26 → 24 |
| overlap | 430 | 416 → 416 | 7 → 7 | 415 → 415 | 9 → 10 |
| strings | 504 | 491 → 491 | 0 → 0 | 485 → 485 | 1 → 1 |
| transfer | 504 | 432 → 432 | 13 → 24 | 431 → 431 | 15 → 27 |
| audit | 288 | 225 → 230 | 22 → 20 | 227 → 230 | 21 → 15 |
| stress | 608 | 604 → 604 | 5 → 3 | 600 → 600 | 4 → 2 |
| challenge | 120 | 99 → 99 | 5 → 5 | 99 → 99 | 5 → 6 |
| interference | 48 | 32 → 32 | 19 → 19 | 32 → 32 | 24 → 24 |

The fixed comparison retained 98 and 96 joint successes out of 100 C2 tests at 48 and 44.1 kHz respectively. The overall results hide some costs. On `gestures` at 48 kHz, early releases rose from 13 to 17 despite two fewer extra notes. On `interference`, 17 voices were still open at the cut. Timing and pitch quality for each screen, misses, coverage, offsets, restarts and swaps are in `active.csv`, with breakdowns in the slice tables.

**Simultaneous attacks regressed.** If the upper is missed initially, one active voice need not mean one vibrating string. Beating and muting can leave what looks like an arriving note. On `transfer` at 48 kHz, `slicedBank` produced 44 extras. Checking past errors reduced this to 29 with `historyBank` and the rise test to 24. The reference had only 13. `driftBank` had 25, of which 19 occurred in pairs with the upper muted first, up from eight there for the reference. Bass-only controls had four apiece. The timing correction changed the `proofs` totals to 200 and 199 timely attacks with two extras at each rate. On `transfer` it added one extra at each rate compared with `riseBank`. On every other screen in the table their timely and extra counts agreed. Equal counts do not guarantee identical voices or timing.

## Recorded development material

All analysis stayed local. [Card verification](../bench/cards.mjs) checks Date A source and excerpt hashes. The 85 unmodified excerpts had 288, 290 and 289 starts for the reference, `riseBank` and `driftBank` respectively, with 16, 17 and 15 voices open at excerpt boundaries. Each had 53 starts on the scrape excerpts. The numbers of exact-key hits near 132 unreviewed cues (−50 to +120 ms) were 123, 123 and 122. On `N03-A3`, the first two methods delivered C3 at sample 113344 near the provisional cue at 112271, while `driftBank` emitted only C2. These are pointers for review. They provide no estimate of natural attack accuracy or release timing.

### Injecting a known note over a recorded bass

The [paired diagnostic](../bench/bass-injection.mjs) uses **15 excerpts from one N01 source recording** at 48 kHz. The signal is replayed alone and with a synthetic C3 (48, 130.81 Hz) or G3 (55, 196.00 Hz) lasting 240 ms. The upper starts 560 ms plus 17 samples per excerpt number after the provisional cue. Its first 80 ms RMS is scaled relative to the preceding 80 ms bass RMS. There are 30 opportunities per level. A success requires an initial pitch within 50 cents, delivered within 30 ms of the known onset, without an equivalent timely start in the control. All methods had zero such control hits. Earlier events were checked for exact agreement on the shared prefix.

| Method | −12 dB | −18 dB | −24 dB | Total / 90 | Also released in tolerance | Open at cut among timely |
|---|---:|---:|---:|---:|---:|---:|
| verifiedStrike | 18 | 2 | 0 | 20 | 15 | 3 |
| equalizer | 18 | 18 | 0 | 36 | 23 | 6 |
| stretched | 25 | 18 | 14 | 57 | 33 | 11 |
| slicedBank | 22 | 18 | 11 | 51 | 30 | 10 |
| riseBank | 19 | 18 | 11 | 48 | 30 | 7 |
| driftBank | 18 | 18 | 11 | 47 | 29 | 7 |

The best raw attack count came from `stretched`, which produced 60 extras on the 48 kHz factor screen. `riseBank` got 24/45 for each pitch. Of its 48 timely starts, one release was early, ten late and seven still open 180 ms after the intended end. On excerpts N01-07 through N01-12, only 1/36 was timely. These six had bass RMS between −34.6 and −27.0 dBFS in the measurement window. A lower threshold would also need to survive the scrape and interference controls.

All 90 mixes share one recorded parent and synthetic upper timbres. The number of independent recordings here is one. There is no defensible between-session interval. Mixtures were formed in memory and only the local parameters, hashes, traces and diagnostic results were saved. No Date B material was read.

### Changing the whole input gain

We repeated the same mixes and their controls with a common gain. All 90 unity-gain rows per method and their complete traces matched the original experiment exactly. All 15 excerpts could take −6 and +6 dB without clipping. The upper-to-bass ratio is unchanged.

| Input change | Timely reference | Timely riseBank | Also released in tolerance | Open among timely riseBank | Timely driftBank |
|---|---:|---:|---:|---:|---:|
| −6 dB | 20 | 42 | 38 | 1 | 41 |
| 0 dB | 20 | 48 | 30 | 7 | 47 |
| +6 dB | 20 | 50 | 23 | 23 | 49 |

Only five excerpts could take +12 dB. On those same 30 mixtures `riseBank` found 12 at both unity and +12 dB. Timely starts with a good release dropped from ten to five. Turning up the whole signal is a poor fix for this group.

On N01-07 through N01-12 `riseBank` remained at **1/36** for all three gains in the table. The predictor was used in the first 30 ms on only 8/36 of those unity-gain cases, compared with 54/54 elsewhere. For the −12 dB C3 additions, the best relative validation error on each of those six excerpts was 3.4–5.7%, compared with 0.9–1.5% elsewhere. The [intended order](05-nst-recordings.md) puts both near-bridge variations here. Playing position, spectrum and level may be confounded. The gain intervention alone did not account for the pattern. Review the attacks and test how the bass harmonics evolve on those clips before changing sensitivity.

## Replay and timing

See the [commands](../bench/README.md#phase-4-bass-prediction). This iteration used the individual runs with the same mode, method and output conventions as the suite. Raw manifests include input and source hashes, versions and settings. The aggregate rejects conflicting inputs, settings or repeated deterministic rows. The combined report contains 53,940 rows after 3,140 repeated deterministic rows agreed exactly. It includes 28 settings tested on different subsets. The injection tests are stored separately. The reference reproduced the previous attack experiment's complete event hashes on all 3,011 common clip and rate combinations, including Date A.

Timing was measured on Windows 10.0.26200, AMD Ryzen 7 Microsoft Surface Edition, Node v24.24.0. Two runs reverse method order within every clip and schedule. Each has 26 synthetic clips per rate at 44.1 and 48 kHz, 32, 64, 128 and 256 samples and two variable orders. There are 240,826 callback measurements per method per pass. The timer surrounds the block processor. Releases and attacks share this budget. Replays simulate block arrivals and charge accumulated delay. These are offline Node timings with scheduling and garbage collection effects. They cannot certify an audio callback.

Timing pairs are forward / reverse. Mean is weighted by callback count. The p99 column gives the largest clip p99 at 48 kHz with blocks of 64. Width misses count completions beyond the current block duration, while late counts use the actual next block interval. The other columns pool both rates and all schedules. RSS growth is the largest within-clip sampled change of the Node process.

| Method | Mean µs | p99 µs | Width misses | Late | Peak ms | Backlog samples | RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| verifiedStrike | 33.62 / 34.41 | 398.2 / 190.2 | 88 / 41 | 89 / 44 | 3.56 / 2.12 | 150 / 57 | 16.2 / 5.7 |
| guardedBank | 34.41 / 35.89 | 160.4 / 213.0 | 132 / 28 | 135 / 30 | 4.50 / 19.90 | 185 / 699 | 10.2 / 9.6 |
| slicedBank | 33.43 / 35.98 | 140.0 / 175.9 | 11 / 30 | 13 / 32 | 1.51 / 2.56 | 37 / 82 | 11.0 / 8.4 |
| riseBank | 33.51 / 36.88 | 142.2 / 187.2 | 18 / 39 | 21 / 41 | 2.82 / 7.48 | 56 / 295 | 8.3 / 15.4 |
| driftBank | 33.41 / 38.99 | 142.8 / 340.6 | 15 / 285 | 19 / 296 | 4.15 / 6.73 | 119 / 404 | 10.5 / 30.1 |

The timings vary with order and machine load. All five detectors missed deadlines. The worst calls for `riseBank` and `driftBank` exceeded the 2.67 ms available at 128 samples and 48 kHz. Distributing the fit limits work per hop without guaranteeing a deadline. Two earlier passes had isolated clock gaps of approximately 2,966 and 550 seconds in a single callback. Those entire passes were excluded and rerun. Their raw data remain separate. The final pair includes all measured callbacks, including spikes. A bounded native implementation and paced host tests still need separate evidence.

### Verification and decision

- All 66 tests passed with `node --test --test-isolation=none bench/*.test.mjs`. The short synthetic reproduction and six viewer panels were checked separately. The full matrix was assembled from component runs. The convenience suite was syntax checked.
- The [new tests](../bench/bass-prediction.test.mjs) check matched mono prefixes, both mute orders, genuine octave and G3 arrivals, coherent harmonic growth alone and before a real pick, moving bass, and a false octave at a mute. Checks also cover future changes, fixed and variable blocks, repeated traces, dry switching, stalls, silence, stop and fresh state. The gain study tests use synthetic parent audio, verify the RMS ratio and reject whole clipping groups.
- The viewer uses only synthetic cases. Check `bassStiff_36_12_-18_high` for the original failure, `movingEntry_36_8719_12` for the benefit of alignment, and `lowerThird_36_1601` for release order. Rebuild from [the benchmark commands](../bench/README.md#phase-4-bass-prediction). Keep local Date A traces and labels out of any blind review package.
- Phase 4 remains open. These runs do not establish a fresh-session gain at matched false-trigger and CPU budgets. We have no reviewed timing labels, blind listening result or live route measurement from this experiment. No host or plugin changes were made.

**Next experiment.** Maintain separate forecasts for the two strings after entry. Test whether removing each one in turn better explains the current waveform than continuing both. Require evidence that an upper was already fading before treating its disappearance as a new attack. Compare simultaneous starts, both mute orders, repeated upper picks, a quiet upper after a swell, independent bends and noise under frozen thresholds. Keep the missed N03-A3 cue and the quieter N01 cases for development review. Reserve a fresh session for a frozen comparison.
