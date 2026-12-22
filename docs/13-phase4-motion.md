# Phase 4 · Independent string motion and overlapping re-picks

**Decision, 21 December 2026.** Retain the new two-period comparison and tracking of individually supported harmonics for further experiments. Keep the phase-reset trigger optional. It recovers quiet re-picks in synthetic mixtures but can re-attack vibrato and increases activity on guitar scrapes. Keep the previous detector as the control. Phase 4 remains open.

[Previous separation trials](12-phase4-separation.md) · [Measurement rules](02-benchmark.md) · [Replay and viewer commands](../bench/README.md#phase-4-independent-strings) · [Phase gates](04-roadmap.md)

## What separates a second string

For an octave or a third partial, the upper series can occupy exactly the same frequencies as one set of lower harmonics. A composite wave alone cannot determine the number of strings in all cases. The question for a short prefix is whether changes at those frequencies can still be explained by the same decay and timing as the rest of the lower note. The strongest gains came from tracking harmonics that were initially clear and retaining their identity as pitch changed.

Joint periodic cancellation with amplitude variation and complex partial estimation informed the alternatives. [De Cheveigné and Baskind, 2003, section 3.3](https://www.ee.columbia.edu/~dpwe/papers/deChevB03-muptrack.pdf#page=3), [Fabiani, DAFx 2010](https://dafx.de/paper-archive/details/lD0FdB6MXkES73OwVxHlWw). The comparisons, thresholds and measurements here are local research. The stream uses one mixed channel. No external code, training, new dependency, score, future sample or source stem enters detection.

### Birth

The [previous spectral test](../bench/shared.mjs) keeps priority. For a confirmed low candidate with period P, the extra test tries upper periods H of P/2 and P/3. At the current sample it computes the following differences over available history.

~~~text
y(t) = x(t) − x(t − H)
d(t) = x(t) − g x(t − L)
~~~

The first difference reduces the proposed upper's contribution. Fit lag L close to P and gain g by aligning successive cycles of y, using three bounded fractional-lag refinements. Then check whether d has significant energy and repeats at H. Very short histories abstain. The extra proposal requires independent lower support, at least 0.6% relative change and normalized difference loss below 0.12. The conservative version also requires fitted gain at most 1.005. This last check removed a false G3 on the single C2 vibrato stress case. No delivery is backdated. A new voice still needs enough amplitude in the split waveform.

### Sustain and release

- **Clear upper harmonics.** Select bins well above adjacent bass partials at the common attack. For a later entry, compare with the same bins 32 ms earlier. With at least three supported harmonics, follow up to five using centred Hann projections, compensating for the moving analysis frequency. Use the median pitch correction and relative levels. This lets a bend stay on its original ID and lets tremolo fall in level without automatically becoming a mute.
- **Overlapping harmonics.** When clear upper bins are unavailable, test changes across whole low periods approximately 18 ms apart. A short smoothing filter reduces high-frequency interpolation error for this comparison alone. After repeated independent evidence, a collapse to one periodic lower source can release the upper immediately. Waiting another 16 ms caused late mutes. If the bass ends first, check that the survivor still repeats at the upper period.
- **Re-picking.** Compare the phases of higher harmonics in two short windows 30 ms apart. A smooth shift tends to move neighbouring phases systematically. A fresh pick can break that pattern even when it is quieter. Check only bins with evidence from the original staggered entry, protect an existing glide and require a single eligible owner. The optional reset test also compares the phase of each bin with its expected uninterrupted advance. This can detect a repeated pluck with the same initial harmonic phases. Off and tuning reset precede reuse. This route cannot distinguish every coherent reset from continuous movement.

The [alternatives](../bench/independence.mjs) plug into the [existing lifecycle](../bench/continuation.mjs). `control` is the previous `unique` stream. `coupled` adds the two fitted parameters. `carriers` adds tracking of exposed upper harmonics. `combinedMotion` combines the conservative proposal, relative decay, carrier tracking at both kinds of onset and the relative phase test. `phaseReset` adds the uninterrupted-phase test. The other named variants isolate changes and preserve rejected trials.

## Synthetic comparisons

Each count is per rate. Audio was replayed in 64-sample blocks with one simulated work sample per callback, charging causal observation and scheduling. Measured timing is separate. Clean pairs here require both starts within 30 ms, before release and no extra start anywhere in the clip. The release-inclusive comparison also requires both Offs in the interval from 20 ms early to 50 ms late. The original C2 joint metric has its own overlap and pitch rules.

### Unfamiliar attacks

At 48 kHz the original 48-pair challenge yielded **15** clean pairs for the control, **22** for the gain-only correction, **20** for the lag-only correction and **26** for the joint correction. The one-parameter comparisons fit both and then disable one correction. They are ablations, not separately optimized estimators. Both final variants kept 26, including 22 with releases in tolerance, up from 12. No extra starts appeared on the corresponding 24 single parents. On the older 48 plucked pairs, correct attacks with releases improved from 24 to 37. Equal-bandwidth pairs regressed from 45 to 41 under that stricter test.

An additional comparison used [three more seeds](../bench/string-cases.mjs) frozen before running `combinedMotion`, with the [same generator](../bench/separation-challenge.mjs). Each of 72 parents has two partners. The phase-reset change came later and produced the same pair counts.

| Rate | Method | Clean pairs / 144 | With releases | Extras on pairs | Extras on 72 parents |
|---|---|---:|---:|---:|---:|
| 48 kHz | Control | 44 | 37 | 38 | 6 |
| 48 kHz | Combined or reset | 76 | 68 | 28 | 6 |
| 44.1 kHz | Control | 41 | 35 | 41 | 6 |
| 44.1 kHz | Combined or reset | 74 | 66 | 30 | 6 |

Resampling paired parent groups 10,000 times gives +22.2 percentage points at 48 kHz with a 95% interval of +14.6 to +30.6. At 44.1 kHz the change is +22.9 points with an interval of +16.0 to +30.6. Rates reuse the same families. This measures synthetic variation within one generator. It cannot establish a gain on another guitar or session.

### Motion and decay

The [strings bank](../bench/string-cases.mjs) has 210 clips per rate. The simultaneous pairs cross C2 (MIDI 36, 65.41 Hz), G2 (43, 98.00 Hz) and D3 (50, 146.83 Hz), ratios 2 and 3, upper amplitude settings of −6 and −15 dB and both mute orders. The stationary comparisons change one upper parameter at a time. The motion comparisons use brighter upper harmonics. They do not establish equivalent bend tracking in the same-bandwidth case.

For this diagnostic, a followed clip has all starts by 30 ms, zero extras, no open, early or late releases, at least 90% pitch coverage, observed pitch p95 within 50 cents and no swaps. This is an exploratory joint check. Motion error is the mean of per-clip RMS values on observed moving frames. Coverage includes both members.

| 48 kHz condition | Followed control → reset / 24 | Extras | Early / late Off, reset |
|---|---:|---:|---:|
| Matched decay | 22 → 22 | 0 → 0 | 2 / 0 |
| Faster upper decay | 2 → 14 | 0 → 0 | 9 / 0 |
| Upper detuned 11 cents | 15 → 22 | 4 → 0 | 2 / 0 |
| Upper bends 1.5 semitones | 12 → 24 | 22 → 0 | 0 / 0 |
| Bass bends 1.5 semitones | 24 → 24 | 0 → 0 | 0 / 0 |
| Upper vibrato | 18 → 24 | 0 → 0 | 0 / 0 |

For upper bends, coverage rose from 81.0% to 95.4% at 48 kHz while motion error fell from 23.0 to 14.0 cents. Peak stationary-neighbour error was 16.4 cents. The angle-only arm removed all 22 extras, compared with 13 remaining using level alone. At 44.1 kHz, all 24 upper bends also passed, with 95.3% coverage and 12.9 cents mean motion RMS. Both final variants retained all 24 single-string controls without extras at each rate. Uneven fades and detuning can still pull the other pitch by over 75 cents in individual clips.

### Overlapping picks

Counts exclude the bass from the intended picks. Extras include the entire clip. The tail bank uses five alternating upper attacks at 56, 79 or 111 ms spacing and 0, 8 or 20 ms overlap. The additional phase comparison changes only the phases of later picks. Its failure motivated `phaseReset`, so these two rows are development results.

| Upper attacks by 30 ms | Intended | 48 control → reset | 44.1 control → reset | 48 extras control → reset |
|---|---:|---:|---:|---:|
| New tail bank | 135 | 80 → 120 | 80 → 120 | 0 → 0 |
| Previous 4 ms overlap | 45 | 25 → 38 | 26 → 39 | 0 → 0 |
| Previous damped picks | 45 | 31 → 36 | 33 → 38 | 1 → 1 |
| Same initial phases | 60 | 35 → 58 | 35 → 58 | 0 → 0 |
| Different phases | 60 | 35 → 56 | 35 → 55 | 0 → 0 |
| Final audit, same phases | 90 | 50 → 62 | 51 → 61 | 8 → 8 |
| Final audit, different phases | 90 | 48 → 56 | 47 → 57 | 8 → 9 |

On the new tail bank, 100 of 108 adjacent upper transitions had both picks matched at each rate. All 100 delivered Off and On at the same sample in the correct order. The control had no adjacent matched pairs. This metric deliberately exposes missing quiet attacks. On the original damped cases, late Offs increased from two to five at 48 kHz.

The final audit uses other bass notes, intervals, slopes, speeds, seeds and held-note controls. At 48 kHz, across all 288 attacks, timely matches rose from 206 to 226 but extras rose from 25 to 30. Four of the five added starts occurred on low-depth vibrato controls. The 44.1 kHz totals were 206 to 226 and 24 to 27. No further tuning used this audit. A reset trigger needs stronger evidence of re-excitation before it can become a default.

## Overall checks and the guitar recordings

| Strings, 504 attacks | Clean by 30 ms | Miss / extra | On median / p95 ms | Absolute Off p95 ms | Coverage |
|---|---:|---:|---:|---:|---:|
| 48 control | 445 | 59 / 34 | 22.3 / 27.3 | 206 | 88.2% |
| 48 reset | 489 | 4 / 0 | 22.3 / 27.3 | 42 | 93.8% |
| 44.1 control | 441 | 61 / 34 | 23.7 / 28.7 | 208 | 88.0% |
| 44.1 reset | 483 | 8 / 2 | 23.7 / 28.7 | 42 | 93.0% |

The fixed 233-attack comparison preserved the previous 226 and 212 clean deliveries, one and two extras, and 98 and 96 joint hits at 48 and 44.1 kHz respectively. All 224 control event hashes match the previous audit. The six-note dense failure remains. A hanging release appeared at 44.1 kHz. At 48 kHz the reset variant produced 0.36 extras/minute on the fixed set, 9.80 on the unfamiliar challenge and 24.41 on the final audit. Its interference test still had 22 voices open across 48 clips. The optional mains experiment from the last review is separate.

Only the 85 authorized Date A excerpts were inspected. Cue navigation counts exact-key starts from 50 ms before to 120 ms after each approximate cue, without one-to-one matching. These are unreviewed observations. A cue can overlap another, and a clip boundary may cut through a sustain.

| Date A | Starts | Nearby / 132 | N05 / 36 | N07 / 27 | Scrape starts | Open at cuts |
|---|---:|---:|---:|---:|---:|---:|
| Control | 413 | 122 | 35 | 22 | 65 | 24 |
| Combined | 432 | 121 | 35 | 21 | 74 | 22 |
| Reset | 449 | 123 | 35 | 23 | 74 | 23 |

One more nearby cue at the cost of 36 more starts is weak evidence on the actual instrument. Keep the previous setting available. No Date B or tuning-check material was read.

## Verification and next decision

The local `bench-out/motion-final` summary contains 27,336 distinct result rows with 1,746 identical repeated rows. The [driver](../bench/prediction-run.mjs) records hashes, configuration, events and selected observations. The [summary](../bench/prediction-summary.mjs) checks repeatability. The [trace viewer](../bench/motion-view.mjs) renders six synthetic examples from delivered traces with no embedded recording. The [tests](../bench/independence.test.mjs) cover changing futures, variable callback boundaries, stalls, stop and reset, phase-controlled pairs, channel reuse and bends.

Timing used Node 24.24.0 on Windows 10.0.26200, AMD Ryzen 7 Microsoft Surface Edition. Each of two reversed-order runs included 21 clips per rate, six schedules and 208,006 callbacks per method. At 48 kHz/64 samples the worst clip p99 for `phaseReset` was 251 and 294 µs. Its two passes missed 20 and 129 width budgets, and 22 and 133 next boundaries. The worst measured spike was 9.92 ms, peak backlog 624 samples and largest sampled process RSS increase 8.75 MiB. The control missed 46 and 11 widths and peaked at 4.38 ms. Allocating JavaScript and simulated arrivals preclude a real-time claim.

**Continue in Phase 4.** Compare the fitted attack proposal and the harmonic tracker separately on reviewed N03–N07 and scrape intervals. Test whether a short, pitch-local excitation distinguishes true phase resets from vibrato at matched extra-start rates. Preserve the weak fade failures and the audit as regression cases. Bound projection costs before live integration. Freeze settings before an independent session. No plugin, routing, live playback, training or Phase 5 work was performed.
