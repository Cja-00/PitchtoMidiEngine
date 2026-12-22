# Phase 4 · Detecting a new pick on a moving string

**Decision, 21 December 2026 UTC.** Carry `verifiedStrike` into the next offline comparison. Keep `phaseReset` as the reference and `quick` as its faster implementation. Keep the new detector optional. It caught more second picks during synthetic pitch movement and suppressed many extra starts. On the harder timbres it seldom found the first upper note, and long release errors remain audible risks. Phase 4 is still open.

[Previous motion trials](13-phase4-motion.md) · [Benchmark](02-benchmark.md) · [Reproduction and trace viewer](../bench/README.md#phase-4-attack-confirmation) · [Phase gates](04-roadmap.md)

## What changed

A new pick can be quieter than the ringing string and can occur partway through a bend. On a representative octave over C2, a second pick at 344 ms caused a large local change in the existing upper harmonics. The residual pitch search alone could not reliably supply the new attack during that motion. A mute caused a similar change when the harmonics disappeared. These observations led to three separate checks in the [attack experiment](../bench/excitation.mjs).

1. **Starting another note.** For an otherwise confirmed periodic candidate against an audible background, measure up to nine harmonic magnitudes in an 8–16 ms Hann window. Compare with the mean of matching windows 28 and 48 ms earlier. Ordinarily two bins must grow by a factor of 1.6. One can suffice with sparse content, substantial positive growth or very low period error. A quiet background or a large overall level rise bypasses this check. The existing independent-pair proposal remains separate. A strict two-bin preference delayed quiet fifths, while accepting any very periodic candidate admitted more false starts.
2. **Re-picking an owned note.** In up to six supported upper harmonics, take four trailing complex projections 8 ms apart. For each consecutive triple, measure how far the middle projection squared lies from the product of its neighbours. With steady frequency and exponential decay the ideal complex sinusoid has constant successive ratios. A reset can break that relation. Use the larger normalized error across the two triples in each bin. Require evidence of both a complex change and a level change. Also accept three strong returning harmonics after a gap. Requiring good measurements on both sides of a silent gap cost nine timely damped picks at 48 kHz in the first trial.
3. **Following a moving string.** Once two voices are present and the later, higher voice has independently exposed harmonics, inspect those harmonics every 4 ms when eligible. Use 6 ms between projections, require multiple changing bands and a departure above that voice's recent average. There must be at least 44 ms since the last attack. Recheck that enough partials still sound at the next inspection. This costs another 4 ms on this path. Preserve the fitted trajectory and channel, send Off, reset, re-tune, then issue a fresh On with a new ID. The [lifecycle](../bench/continuation.mjs) charges the final observation and never moves delivery back to the first suspicion.

For projections `a, b, c`, the normalized error is `|ac − b²| / (|ac| + |b|² + ε)`. The additional level test uses `||ac| − |b|²|` in the numerator. Phase alone is vulnerable to accelerations. Level alone can mistake a modulation for a pick. The measurements and thresholds are local DSP experiments. There is no training, external code, score, source channel or future context in detection.

## Paired movement test

The [gesture generator](../bench/string-cases.mjs) pairs a sustain with the same sound up to the second pick. The pitch path continues across that pick, including when it starts between frets. It crosses C2 (MIDI 36, 65.41 Hz), G2 (43, 98.00 Hz) and D3 (50, 146.83 Hz), intervals of 7, 12 and 19 semitones, 91 and 147 ms spacings, vibrato, glide and level modulation. Tails overlap by 12 ms. The shorter spacing repeats the initial phases and the longer one changes them, so spacing and phase cannot be attributed separately.

Each rate has **54 paired trials** and 270 intended attacks. The same 27 sustained controls recur at both spacings. Counts below keep each negative with its partner. A clean pair requires all five attacks across the two clips within 30 ms and before their ends, with zero extras. It does not check release or pitch continuity. All deterministic trials use a 64-sample callback and one simulated work sample. Timed runs are separate.

| Rate and method | Second picks by 30 ms / 54 | Extras on holds | Extras on picks | Clean pairs / 54 |
|---|---:|---:|---:|---:|
| 48 kHz · phaseReset | 17 | 34 | 38 | 10 |
| 48 kHz · guardedStrike | 17 | 12 | 16 | 14 |
| 48 kHz · relativeStrike | 31 | 12 | 16 | 26 |
| 48 kHz · verifiedStrike | 30 | 12 | 16 | 25 |
| 44.1 kHz · phaseReset | 16 | 46 | 36 | 8 |
| 44.1 kHz · guardedStrike | 16 | 12 | 14 | 13 |
| 44.1 kHz · relativeStrike | 33 | 12 | 14 | 24 |
| 44.1 kHz · verifiedStrike | 32 | 12 | 14 | 24 |

At 48 kHz the 13 additional timely second picks came from vibrato (2 → 9 of 18) and glides (2 → 8 of 18). Level modulation stayed at 13 of 18. At 44.1 kHz the corresponding outcomes were 2 → 9, 0 → 8 and 14 → 15. The new approach still missed more than half of the picks during glides.

- **Why compare with recent motion?** Probing for an absolute change recovered 22 more timely attacks than the guarded version at 48 kHz but added 68 extras. All 68 arose on fifths. A longer window recovered four attacks and added one extra. Comparing the current score to the string's own smoothed score recovered 14 with no net increase in extras.
- **Why wait once more?** At 48 kHz, suspending the extra check gave two false C3 starts in the fixed set when the octave stopped before the bass. In `grid_48_150_0_upper` the mute at 750 ms triggered a decision at roughly 756 ms. Energy remained in the older part of the window. Confirmation removed both errors at both rates. This gave up one timely second pick per rate in the movement set. The overlap bank lost three timely attacks at 48 kHz and two at 44.1 kHz.
- **Uncertainty.** The [summary](../bench/prediction-summary.mjs) resamples nine bass/interval families 10,000 times with movements, spacings and partners kept together. The second-pick improvement against `phaseReset` was +24.1 percentage points at 48 kHz (95% percentile interval +14.8 to +33.3) and +29.6 at 44.1 kHz (+20.4 to +38.9). These are development comparisons on a small generator. The two rates reuse the same musical material.

## When the first note is missing

A second synthetic bank, `crossings`, changes the bass notes, intervals, phases, pick positions, timbre, speeds and movement direction. It includes stretched harmonic frequencies, faster decay of upper partials and 9 ms tails. It was first run after choosing the relative-motion rule. The mute confirmation and smoothing experiments followed, so this bank is also development evidence.

| Rate and method | All timely / 225 | Timely second picks / 45 | Extra starts | Clean pairs / 45 |
|---|---:|---:|---:|---:|
| 48 kHz · phaseReset | 107 | 3 | 27 | 0 |
| 48 kHz · verifiedStrike | 110 | 6 | 5 | 4 |
| 44.1 kHz · phaseReset | 101 | 1 | 37 | 0 |
| 44.1 kHz · verifiedStrike | 103 | 3 | 6 | 2 |

Both methods delivered just 14 of 90 initial upper attacks by 30 ms at 48 kHz. A re-pick check needs an existing voice to follow. The 15-family interval for improvement on second picks spans zero at both rates. Multiple synthesis parameters changed together, so this cannot isolate the cause.

In `glidePick_37_112_12` the residual often suggested the right octave but its repetition error exceeded 0.14. A second search with binomial smoothing and no pre-emphasis increased timely starts from 110 to 120 at 48 kHz while extras rose from 5 to 19. Relaxing the error limit to 0.26 gave 122 timely starts and 30 extras. Smoothing throughout the detector hurt the fixed 44.1 kHz comparison. Keep all three approaches experimental.

## Regression comparisons

Numbers are timely attacks over **all** intended attacks and total extra starts, before any correction. Intended counts apply separately to each rate. The older audit now informs development. The fixed grid still includes the six-note failure. Fixed C2 pair success stayed at 98 and 96 respectively, and there were no extra starts on that bank with confirmation.

| Synthetic bank | Intended | 48 kHz baseline → confirmed, timely | 48 kHz extras | 44.1 kHz baseline → confirmed, timely | 44.1 kHz extras |
|---|---:|---:|---:|---:|---:|
| Fixed | 233 | 226 → 226 | 1 → 0 | 212 → 212 | 2 → 0 |
| Stress | 608 | 603 → 604 | 11 → 5 | 597 → 600 | 8 → 4 |
| Unfamiliar pairs and parents | 120 | 99 → 99 | 8 → 5 | 99 → 99 | 7 → 5 |
| Strings | 504 | 489 → 491 | 0 → 0 | 483 → 485 | 2 → 1 |
| Overlap | 430 | 408 → 416 | 26 → 7 | 409 → 415 | 30 → 9 |
| Transfer | 504 | 431 → 432 | 34 → 13 | 429 → 431 | 36 → 15 |
| Earlier audit | 288 | 226 → 225 | 30 → 22 | 226 → 227 | 27 → 21 |
| Paired movement | 270 | 233 → 246 | 72 → 28 | 232 → 248 | 82 → 26 |
| Harder timbres | 225 | 107 → 110 | 27 → 5 | 101 → 103 | 37 → 6 |
| Interference | 48 | 32 → 32 | 46 → 19 | 32 → 32 | 47 → 24 |

On the 48 kHz ringing overlap cases, timely upper picks rose from 38 to **45 of 45**, with all 36 adjacent transitions delivering Off then On at the same sample. The 135-pick tail bank rose from 120 to 122. Damped picks improved by one to 37 of 45, but late releases increased from five to seven. The earlier audit lost a timely pick with changed phases. The transfer set also had three more late releases. Results vary across note and timbre families.

| Confirmed at 48 kHz | Missed | Matched On median / p95 ms | Early / late Off | Absolute Off p95 ms | Pitch coverage | Mean clip pitch p95, cents |
|---|---:|---:|---:|---:|---:|---:|
| Fixed | 6 | 28.0 / 29.3 | 2 / 1 | 26 | 92.1% | 2.4 |
| Strings | 2 | 22.3 / 27.3 | 13 / 2 | 42 | 93.9% | 12.7 |
| Overlap | 13 | 22.3 / 29.0 | 1 / 12 | 41 | 91.2% | 3.5 |
| Paired movement | 22 | 21.0 / 29.0 | 13 / 19 | 413 | 87.6% | 13.0 |
| Harder timbres | 115 | 23.0 / 28.3 | 2 / 2 | 28 | 62.6% | 12.8 |

Missing notes contribute no matched timing. Only observed pitch contributes to pitch error. No swaps were scored on these rows. On the movement bank, more covered frames came with an increase in mean clip pitch p95 from 9.8 to 13.0 cents. At 44.1 kHz the confirmed detector missed 21 movement attacks, with 21.6 / 28.8 ms matched timing, 410 ms absolute Off p95 and 88.2% coverage. Bad releases can span most of a clip. In the interference bank 17 and 18 voices remained open at the two rates. At 48 kHz mean clip pitch p95 there rose from 6.7 to 28.5 cents. The reduction in extras does not settle that trade-off.

The carrier re-pick currently estimates velocity from tracked level and gain independently of the decision score. Ringing energy can bias that estimate. This experiment does not validate attack dynamics or perceived loudness.

## Date A observations

Only the [authorized development excerpts](../bench/cards.mjs) were replayed, after checking source and excerpt hashes. The blank review fields preclude accuracy or latency claims. A navigation hit means at least one exact-key start from 50 ms before to 120 ms after an approximate cue. Windows can overlap. An open voice at an excerpt boundary can be a cut sustain.

| Method | Starts | Nearby / 132 | N06 / 6 | N07 / 27 | B01 starts | Scrape / click / brush starts | Open at cuts |
|---|---:|---:|---:|---:|---:|---:|---:|
| Phase reset | 449 | 123 | 6 | 23 | 23 | 74 / 32 / 15 | 23 |
| Guarded | 283 | 122 | 5 | 23 | 13 | 53 / 20 / 10 | 16 |
| Immediate | 288 | 124 | 5 | 25 | 13 | 53 / 20 / 10 | 16 |
| Confirmed | 288 | 123 | 5 | 24 | 13 | 53 / 20 / 10 | 16 |

The confirmed version had the same count of nearby cues with 161 fewer starts. Scrapes remain a serious problem, with 53 starts in 19.2 s. The 30 s idle section stayed quiet. All six B01 cues still had nearby starts, as did 35 of 36 N05 cues. Two changes deserve independent listening after blind annotation.

- **N06-05**, excerpt frame 44,973. The baseline emitted C2, B2 and C3 in succession. Confirmation left C2 and B2. Suppressing the last note removed the only nearby C3 (MIDI 48, 130.81 Hz).
- **N07-03**, excerpt frame 127,656. Confirmation supplied a nearby G3 (55, 196.00 Hz). Immediate triggering also approached the cue at 136,296, which the confirmed version did not cover.

Keep these traces separate from the [blind review files](../bench/README.md#complete-development-card-audit). No tuning-check, Date B, host playback or route testing was involved.

## Work and deadlines

The original CPU profile of the 144-clip audit pointed first to the [period search](../bench/continuation.mjs). The new implementation accumulates four lags together in the original sample order. Delayed prediction renders only the span needed for the voice and loss checks. The [harmonic tracker](../bench/independence.mjs) prepares a window bank per supported rate and reuses scratch storage without an observer. The attack projections use bounded recent history and at most two four-window triples per bin. The optional probe checks at most one voice per inspection. The JavaScript stream still allocates and executes on a managed runtime.

On separate Node CPU profiles, samples attributed directly to the period search fell from 1,698 to 1,007. The combined counts for the continuation, independence and excitation modules went from 2,667 to 1,682. The counts depend on sampling and process scheduling. Fixture generation runs in the same process.

Windows 10.0.26200, AMD Ryzen 7 Microsoft Surface Edition, Node 24.24.0. Each pass replays 21 clips per rate at both rates and six schedules, including fixed 32–256 samples and two variable orders. Each method gets 208,006 callbacks per pass. The second pass reverses method order. Mean time pools measured callback wall times. P99 is the largest per-clip p99 at 48 kHz and 64 samples. All other columns cover all schedules and clips.

| Method · pass | Mean µs | P99 µs | Max ms | Width misses | Late boundaries | Peak backlog, samples | Largest sampled RSS gain, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Phase reset · 1 | 51.22 | 252 | 28.54 | 114 | 121 | 1195 | 11.94 |
| Phase reset · 2 | 48.75 | 229 | 2.33 | 27 | 29 | 56 | 9.56 |
| Quick · 1 | 32.16 | 217 | 3.81 | 25 | 28 | 120 | 4.95 |
| Quick · 2 | 32.28 | 226 | 15.81 | 36 | 36 | 634 | 9.26 |
| Confirmed · 1 | 32.67 | 483 | 4.30 | 42 | 44 | 143 | 8.73 |
| Confirmed · 2 | 34.39 | 417 | 3.39 | 107 | 108 | 144 | 12.22 |

The confirmed method used about a third less time on average. It had a worse 48 kHz/64 worst-clip p99 in both passes and missed more width budgets in the reverse pass. The largest confirmed spikes occurred on `S01-48-upper`. These are measured callbacks with simulated arrivals. RSS is sampled at process level. No real-time or host latency claim follows.

A [focused replay](../bench/attack-timing.mjs) ran that two-second 48 kHz clip 13 times in a separate process for each method and width, with a fresh detector every time. At 64 samples the confirmed p99 was 814 µs on first use, then a median of 85 µs across the next 12 runs. The baseline went from 695 to 122 µs. Even after the first run, the confirmed method missed 4 of 18,000 widths at 64 samples and 39 of 36,000 at 32. First use matters, but warming up alone cannot solve the spikes. This diagnostic includes extra clock tracing and cannot attribute the cause to a particular runtime mechanism.

## Verification and follow-up

- The [suite](../bench/strike-suite.mjs) runs the main comparisons, optional alternatives, local development excerpts by request and reversed timing passes. The [tests](../bench/excitation.test.mjs) check equal prefixes, pitch continuity in the generated references, re-picks during glides, mute rejection, timing, member reuse, changing futures, overload, discontinuity, dry switching, silence and repeatability. All 59 repository tests passed.
- The ignored local `bench-out/strike-final` summary contains 34,083 distinct rows, including timing, and 8,963 identical non-timing repeats from overlapping comparisons. All 3,011 deterministic `quick` event hashes matched `phaseReset`, including bends and delivery times. Per-run manifests carry source, configuration and input hashes. The [viewer](../bench/motion-view.mjs) renders six 48 kHz synthetic examples without the recordings. Run the documented suite to regenerate the main comparisons. The exploratory run count also includes overlapping reruns and profiling passes.
- **Next Phase 4 experiment.** Hold the new attack logic fixed. Change lower-string stiffness, upper-string stiffness and pick position one at a time, each with the same bass-only negative and known second-string entry. Record whether failure occurs before the pitch proposal, at the independence gate or during tracking. Test frequency-dependent decay and phase advance in the lower prediction if the bass residual is responsible. Keep the fifth, mute, interference, fade and dense failures in the regression set.
- **Before any default change**, require reviewed development labels, a fresh session evaluated only after settings are frozen, and comparable false-trigger, release and deadline budgets. The current result does not meet the Phase 4 exit criteria. No Phase 5 work or plugin implementation was started.
