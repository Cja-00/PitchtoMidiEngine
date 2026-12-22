# Phase 4 · Simultaneous notes, repeated picking and interference

**Decision on 21 December 2026.** Keep the fitted harmonic model, single-owner re-pick rule and short-cycle phase tracker as the next offline comparison, named `unique`. Keep `protectedEntry` for a less restrictive attack check. Test the mains models separately. Phase 4 stays open. The gains on the original synthetic grid are real for those signals, but they do not establish playability on a mixed guitar DI.

[Previous experiments](11-phase4-prediction.md) · [Benchmark](02-benchmark.md) · [Commands](../bench/README.md#phase-4-simultaneous-notes-and-picking) · [Phase gates](04-roadmap.md)

## What changed on the frozen comparison

The reference is `softCombined` from the [previous study](11-phase4-prediction.md), called `reference` here. All 224 fixed event hashes match the earlier audit. Each rate has 110 active clips covering 168.83 seconds and 233 intended attacks. Silence and the interference-only control are separate. Counts below use a 64-sample replay with one simulated sample of work, including causal observation, block collection and scheduling. A clean timely delivery must occur before the reference release and avoid a wrong start first. Matched times alone exclude misses.

| Rate and method | TP / extra / missed | Clean by 30 ms | Joint / 100 | Extra/min | Median / p95 onset ms | Early / late Off | Absolute Off p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 48 kHz reference | 211 / 12 / 22 | 210 | 82 | 4.26 | 28.00 / 29.33 | 2 / 2 | 29.33 |
| 48 kHz unique | 227 / 1 / 6 | 226 | 98 | 0.36 | 28.00 / 29.33 | 2 / 1 | 26.00 |
| 44.1 kHz reference | 211 / 14 / 22 | 196 | 80 | 4.98 | 27.71 / 30.61 | 6 / 3 | 29.84 |
| 44.1 kHz unique | 227 / 2 / 6 | 212 | 96 | 0.71 | 27.71 / 30.61 | 4 / 0 | 28.55 |

The six missed attacks are the dense chord. The remaining extras are quiet upper-first entries at a 30 ms offset and −18 dB. The joint check requires independent bass and upper voices through their overlap. It covers C2 with C3 or G3. All 16 simultaneous grid cases passed at each rate, up from zero. No voices remained open on active fixed clips. A late Off in the 48 kHz run still crossed the hanging threshold.

| Rate and method | By 5 | 10 | 15 | 20 | 30 | 50 | 80 ms | Observed pitch frames |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 48 reference | 0 | 7 | 7 | 74 | 210 | 211 | 211 | 86.5% |
| 48 unique | 0 | 7 | 7 | 67 | 226 | 227 | 227 | 92.1% |
| 44.1 reference | 0 | 6 | 7 | 58 | 196 | 211 | 211 | 85.5% |
| 44.1 unique | 0 | 6 | 7 | 30 | 212 | 227 | 227 | 91.2% |

**There is a latency cost.** Fewer attacks arrive by 20 ms, particularly at 44.1 kHz. The more permissive `protectedEntry` recovers 74 and 48 deliveries by 20 ms at 48 and 44.1 kHz respectively, with the same 30 ms counts and extras as `unique`. The false-start target of one per minute holds only on this original active comparison.

In 10,000 paired resamples of six fixed families, the equally weighted change in clean 30 ms fraction for `unique` was +1.67 percentage points with a 95% interval of 0 to +5 at both rates. The three joint families gave +6.67 points with an interval of 0 to +20. The same grid drives most gains. These are sensitivity checks over related synthetic families, with too few independent units to estimate generalization.

## 1. Two strings or a change in one string

C2 (MIDI 36, 65.41 Hz) shares partials with C3 (48, 130.81 Hz) and approximately with G3 (55, 196.00 Hz). The old simultaneous estimator excluded near-integer ratios. Delayed cancellation works when a bass-only interval exists. At an exact common attack a single waveform with adjusted partial amplitudes and phases can produce the same samples as a pair. Any decision in that case depends on assumptions about string sounds.

Spectral smoothness and the interaction of coincident partials motivated an independent test. [Klapuri, IEEE Transactions on Speech and Audio Processing, 2003, pp. 809–810](https://labrosa.ee.columbia.edu/~dpwe/papers/Klap03-multif0.pdf#page=8). The following rules, implementations and results are local. No external code, audio, weights or training were used.

[Shared partial comparison](../bench/shared.mjs) examines one completed 128-point cycle on a confirmed first voice. It tries ratios 2 and 3, up to 48 harmonics and below 38% of the decimated rate. It weights magnitudes by harmonic number to the power 0.85. At least three lower partials outside the proposed upper series must support the lower note.

- `chain` needs three consecutive upper partials well above both flanks. The original bright fixtures make this easy because the lower notes run out of partials sooner.
- `envelope` tests local deviations. `variation` compares the spread of log amplitude ratios to neighbouring bins. `joint` combines a peak chain with variable deviations. A gain applied to every second partial can make the third-partial hypothesis look plausible too.
- `fitted` checks whether the **unshared** bins follow a smooth power law before trusting interpolation between them. It also checks for a genuinely extended chain and discounts uniform boosts. It assigns positive excess complex amplitude above the local floor to a new phase table and subtracts that estimate from the lower table. The two notes get different IDs and members at the same decision sample. No past event is rewritten. The exact-ratio pitch initialization and the phase of a shared bin are approximations.

The [expanded set](../bench/overlap-cases.mjs) crosses C2, G2 (43, 98.00 Hz) and D3 (50, 146.83 Hz) with +12 and +19 semitones, four amplitude settings from 0 to −18 dB and both release orders. Each family contains 48 pairs. `brighter` gives the upper a spectral extension, `sameBand` caps both sources at 2.1 kHz, and `plucked` adds pluck-position nulls, stiffness and a 6.5 cent upper offset. The 24 single-string controls include strong even or third partials and missing fundamentals.

**Both notes delivered by 30 ms, no extra start anywhere in the clip, at 48 kHz**

| Method | Brighter / 48 | Equal bandwidth / 48 | Plucked / 48 | Extras on 24 singles |
|---|---:|---:|---:|---:|
| Reference | 0 | 0 | 0 | 0 |
| Chain | 48 | 8 | 35 | 6 |
| Joint | 42 | 44 | 35 | 6 |
| Fitted alone | 48 | 46 | 35 | 0 |
| Unique | 48 | 46 | 37 | 0 |
| Unique with both releases in tolerance | 47 | 45 | 24 | 0 |

Both releases must be observed in the interval from 20 ms early to 50 ms late for the final row. At 44.1 kHz the corresponding attack counts were 48, 44 and 36, falling to 47, 44 and 23 with releases. This broader pair metric does not guarantee continuous pitch accuracy. At 48 kHz, only **2 of 12** plucked −18 dB pairs met the release-inclusive test. In `plucked_36_12_-6_hi`, for example, the continuing bass can keep the upper voice alive after its intended mute.

**Unfamiliar spectra are the limiting test.** The [additional challenge](../bench/separation-challenge.mjs) uses seed 907651, six roots, four timbre families, independent detuning, variable phase, bandwidth, slope and release order. Each of 24 single parents is reused with two upper partners. At 48 kHz, `joint` found 27/48 clean pairs but introduced 14 extra starts on the 24 parents. `fitted` gave 16/48 with zero parent extras. `unique` gave 15/48 and zero parent extras at both rates, with 12/48 and 13/48 including releases. At 48 kHz the 15 successes split into eight smooth, two comb-filtered, two stiff and three restricted-band pairs. This is a development challenge. The source families and rates are correlated.

The separate [stress generator](../bench/prediction-stress.mjs) gave 80/80 full-bass joint hits at 48 kHz and 78/80 with a weakened or removed first partial. The equal-level simultaneous octave failed in both release orders when the bass fundamental was weak or absent. `beat-36` also gained an unwanted attack at 48 kHz. A second nearby component on a single string remains a counterexample.

## 2. Repeated picking

Disabling the 32 ms echo block outright produced **82 extras** on the 48 kHz fixed set. Looking for residual rotation alone often re-attacked the bass. Restoring the previous template could amplify that failure. The [articulation tests](../bench/articulation.mjs) instead require a distinct lower voice, a sufficiently strong residual with changed waveform, at least 42 ms since the previous birth and renewed high-frequency energy. The energy check uses a second difference measured over whole periods of the lowest voice. A fixed 12 ms span was more sensitive to ringing re-picks but introduced extra attacks on unfamiliar sustained pairs.

The [stream](../bench/continuation.mjs) requires successive hops to identify the same replacement. A different active voice already at the target pitch blocks it. Release and tuning reset precede member reuse. This trades away some possible same-key unisons and does not provide a general unison tracker.

| Upper attacks only | Intended | 48 reference by 30 / extras | 48 unique by 30 / extras | 44.1 reference by 30 / extras | 44.1 unique by 30 / extras |
|---|---:|---:|---:|---:|---:|
| Earlier repeat stress | 40 | 21 / 2 | 39 / 0 | 22 / 1 | 37 / 1 |
| Damped 12 ms before next pick | 45 | 18 / 5 | 31 / 1 | 19 / 4 | 33 / 0 |
| Ringing 4 ms into next pick | 45 | 20 / 0 | 25 / 0 | 20 / 0 | 26 / 0 |

Extras count the entire clip. Bass attacks are excluded from the timely numerator. The new clips use MIDI 48, 55 and 64 (E4, 329.63 Hz) at 60, 85 and 125 ms spacings with alternating strength. On the 48 kHz damped set, absolute Off p95 improved from 263 to 46 ms. On ringing picks it stayed at 270 ms and late releases rose from four to six. At 85 ms spacing on C3, all five damped picks matched but only three ringing picks did. The listener would hear missing articulations even with a good aggregate start rate.

## 3. Noise, pitch movement and releases

A 12 ms periodicity check on every entry lost many timely bass attacks. A strongly differentiated version fell to 102/233 clean attacks at 48 kHz. `unique` keeps the original low-note comparison, requires more harmonic support for sparse sub-C2 candidates, checks low partials for residual low voices and applies the longer check from MIDI 50 up. `protectedEntry` relaxes that check on new pitches more than three semitones from every active voice. It reduced extras on the 18 detuned pairs from six to two at 48 kHz, but let more scrapes through on Date A.

A separate phase-tracker change applies the existing fundamental lock for periods shorter than 12 decimated samples. On the range sweep, a bend from MIDI 95 (B6, 1975.53 Hz) to 97 (C♯7, 2217.46 Hz) generated two extra attacks without it and zero with it. Motion RMS error fell from 125.1 to 33.9 cents at 48 kHz and 137.4 to 35.5 at 44.1 kHz. Range coverage was 92.9% and 92.5% after the change. On the 48 kHz moving-neighbour and vibrato clips, motion error stayed at 28.9 and 26.5 cents with 98% coverage and no swaps. The 20 gain/register cases had zero extras.

The pure 50/60 Hz interference fixture stopped triggering. However, on ten notes with noise added, `unique` still left two voices open at 48 kHz and three at 44.1 kHz. A separate model projects the last two mains periods onto sinusoidal components and verifies reconstruction twice before releasing to background. `lineRelease` only changes that release. `shield` also guards weak sub-C2 proposals against the estimated background. `threeLine` permits a third component while still requiring the first two. These checks never filter the dry signal. They can mistake an actual quiet note for background.

The [harder interference set](../bench/line-cases.mjs) crosses C2 and D3, two guitar levels, 50 and 60 Hz, two different phases for the components, a 0.35 Hz frequency offset, late onset, early drop, extra harmonic and stronger hum. There are 48 intended attacks per rate.

| Method | Matched / 48 | By 30 ms | Extras at 48 / 44.1 | Open at 48 / 44.1 |
|---|---:|---:|---:|---:|
| Reference | 38 | 38 | 65 / 72 | 26 / 26 |
| Unique | 35 | 32 | 45 / 46 | 23 / 24 |
| Release only | 35 | 32 | 45 / 46 | 4 / 4 |
| Shield | 35 | 32 | 26 / 30 | 4 / 4 |
| Three components | 34 | 31 | 22 / 26 | 0 / 0 |

All 14 misses for `threeLine` were at the quieter setting. Four releases were early at each rate. At 48 kHz the absolute Off p95 was 465 ms. Zero open voices at the clip boundary does not imply useful releases. Keep the stronger noise model experimental. Its stored background level persists until the input becomes quiet or a new line is established. Stop and reset must still explicitly release voices.

## What the recordings say

Only the 85 authorized, hash-verified development excerpts from Date A were replayed. No holdout, tuning-check audio or per-string reference was used. Counts below locate **unreviewed** cues with an exact-key start from 50 ms before to 120 ms after the cue. The windows are approximate, may overlap and do not impose one-to-one matching. These counts are unsuitable for accuracy, latency or release claims.

| Date A diagnostic | Reference | Unique | Protected entry |
|---|---:|---:|---:|
| Starts in all excerpts | 474 | 413 | 439 |
| Nearby cues / 132 | 119 | 122 | 123 |
| N05 nearby / 36 | 31 | 35 | 35 |
| N07 nearby / 27 | 24 | 22 | 23 |
| Scrape / clicks / brush starts | 92 / 45 / 15 | 65 / 32 / 15 | 85 / 34 / 15 |
| Idle 30 seconds | 0 | 0 | 0 |

N05 improved from 13 to 17 of 18 excerpts with both cues nearby, with 59 starts in both runs. In N06-05, allowing ambiguous replacement produced 15 starts. Enforcing exclusive ownership reduced that to four. The two mains variants gave identical events to `unique` on Date A. There were still 24 voices open across excerpt boundaries with `unique`. Audio cuts can interrupt sustains, so listen and label before judging them. No routing, synth response or live playing was tested.

## Reproduction and decision limits

The [suite](../bench/separation-suite.mjs) uses Node 24.24.0 with built-ins, Windows 10.0.26200 and an AMD Ryzen 7 Microsoft Surface Edition in this run. [Replay driver](../bench/prediction-run.mjs) manifests include source and PCM hashes, labels and settings. The [summary](../bench/prediction-summary.mjs) rejects mismatched inputs and deterministic repeats. The local `bench-out/separation-final` report combines 33,031 distinct result rows including timing passes. All 4,649 repeated deterministic rows matched exactly. Parameter searches used development cases throughout. Multiple variants at the same settings do not constitute a matched-cost, matched-false-start validation.

The expanded cost screen uses 11 inputs per rate across six schedules. Across two order-reversed passes of 141,268 callbacks each, `unique` missed the current width 27 and 11 times and the next boundary 27 and 12 times. Worst 48 kHz/64-sample clip p99 was 168 and 174 µs, maximum across all schedules was 2.78 ms, peak queue backlog 97 samples and maximum sampled process RSS increase 10.5 MiB. The reference missed 54 and 13 widths and peaked at 4.09 ms. A separate pass with `threeLine` had 15 width misses, 15 next-boundary misses, 255 µs worst 48 kHz/64 p99 and a 2.87 ms maximum. These are noisy, allocating JavaScript measurements with simulated arrivals. They do not certify real-time safety.

The 48 kHz extra-start rate for `unique` rose from 0.36/min on the fixed set to 1.53 on stress, 9.88 on expanded active overlap cases and 18.38 on the randomized challenge. No single configuration satisfies the Phase 4 gate.

1. Retain the simpler reference and the fitted split as separate comparisons. Prioritize independent evidence of a second decay or pitch trajectory for coincident partials. Require single-string controls and both mute orders for every change.
2. Test falling-level new attacks separately from damping. Preserve N06-05, the N07 misses, `picks_48_85_1`, `beat-36` and `line_strong_60_36_0.018` as failure cases. Use the local compressed event and observation traces with their source identifiers and recipes.
3. Review Date A attacks and mutes independently, freeze settings, then test on fresh Date B at comparable false-trigger and compute budgets. Keep the [Live 11 and Surge XT route](06-live11-surge.md) separate. No mode switching, model training, plugin or Phase 5 work was started.
