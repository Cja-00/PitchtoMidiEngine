# Phase 4 · Predicting two strings through decay

**Decision, 21–22 December 2026 UTC.** Keep `riseBank` as the direct experimental control, retain `verifiedStrike` as the earlier reference and take `pairJoint` forward for offline work. The new tracker more often distinguishes an upper re-pick from a mute while the bass keeps ringing. After a bass re-pick it can still lose the upper, trigger a phantom note or hold a note too long. Leave product defaults unchanged.

At 48 kHz, `pairJoint` raised fully correct two-string clips from 62 to 132 of 270, with extras falling from 44 to 31. The stronger bass refit, `pairSelective`, reached 144 with 16 extras here, but added five extras relative to `pairJoint` on rapid picking. When the test swapped synthetic upper notes for excerpts of a real guitar, only 14 of 60 imposed upper re-picks arrived on time with `pairJoint`. The development results support further comparisons before any live use.

[Previous bass analysis](15-phase4-bass.md) · [Benchmark protocol](02-benchmark.md) · [Run commands and viewer](../bench/README.md#phase-4-two-string-decay-and-re-picks) · [Phase gates](04-roadmap.md)

## Where the old decisions failed

On the previous `arrivals` screen, `riseBank` got all 108 intended upper attacks by 30 ms at each rate. At 48 kHz the 11 early and 30 late releases were **all upper notes**. In the 54 cases where the upper was muted first, 30 notes ran late. In the other release order nine upper notes stopped early. Getting the first attack right made a second problem audible.

The [old bass forecast](../bench/bass-prediction.mjs) inferred the string's partial frequencies and damping while it was the only tracked voice. During the overlap it looked for a return to that sound. Over time small errors accumulated. The audible mix could differ from the forecast even after an upper stopped. A second pick could also change the waveform without getting loud enough to pass the attack test.

## What changed

[Two-string analysis](../bench/duet.mjs), [upper harmonic levels](../bench/partial-life.mjs) and the [voice and event decisions](../bench/continuation.mjs) use only the mixed history. The new path activates for a staggered, previously forecast upper over one established lower string. It requires two voices, the original bass ID and at least three semitones of separation. Simultaneous missed entries, unisons and dense chords remain separate problems. The existing detector continues for other situations.

1. **Carry the bass prediction forward.** Extrapolate up to 36 partials from the last accepted pre-entry model with their own phase and gain slopes. Compare live and predicted complex projections at up to eight bass harmonics away from the upper series. Loss of level with stable phase supports a dip. Multiple surviving lines changing phase together suggest a lower re-pick. A lower mute can otherwise leave a negative copy of the bass in the subtracted signal.
2. **Predict the upper string separately.** Every 4 ms, subtract the bass estimate. Measure up to twelve upper partials with a trailing Hann window of 2.25 periods, limited to 11–24 ms. For each usable complex coefficient `z`, estimate the next phase increment and amplitude ratio from observations roughly 8 and 16 ms back. This is a bounded form of `z(t−d)² / z(t−2d)` with a gain clamp of 0.8–1.1 per step and phase adjustment for unequal sample counts. Several agreeing low harmonics can update the upper pitch. The correction is limited to 0.08 semitone per observation.
3. **Ask how unexpected the change is.** Normalize the complex prediction error by the sum of observed and predicted amplitudes. Compare across harmonics with the recent average error 16–32 ms earlier. A change that was already present is weak evidence. Confirm that sufficient energy survives on the next observation before sending a re-pick. A sharp coordinated reduction can support a mute. Level and velocity are derived from audio, independently of the confidence tests.
4. **Cross-check the original mix.** A separate bank follows up to 16 upper harmonics, using about two bass periods, limited to 16–35 ms. Compare the peaks during the first seven observations with an older interval ending 44 ms before the first measurement. Only bands rising above both an absolute floor and 2.35 times the older amplitude qualify. Follow the tracked pitch. Several disappearing bands after a recent steep fall support release even if the subtracted signal is still loud. High background error limits how long the new path can overrule the original tracker.
5. **Keep identities separate.** A confirmed re-pick sends Off, neutral bend, initial bend and On on the same member with a fresh ID. The neighbour keeps its ID and member unless it independently loses support. A confirmed upper mute can retain a silent model for up to 84 ms. A new rise in several partials on two observations can restore a quiet upper during that interval. The old ID stays retired. The implementation discards stale rendered bass samples before the next solo fit.

The bass model has a finite 1.2 s limit measured from its fit anchor. An older extrapolation cannot authorize a new decision after that. The normal tracker then continues. The experimental methods use fixed-size histories and bounded loops. The JavaScript prototype still allocates and has no real-time guarantee. Source times, actual hop samples, confirmation, re-tuning and scheduling are charged at delivery.

## Paired counterfactuals

The new [decay cases](../bench/duet-cases.mjs) begin with the same mono samples within a group. Each group combines one of C2 (36, 65.41 Hz), G2 (43, 98.00 Hz) and D3 (50, 146.83 Hz) with an upper 7, 12 or 19 semitones higher at a generator setting of −9, −15 or −21 dB. Slight pitch offsets, partial stretch, beating, pick position and unequal decay are set by seed. The generator setting scales the upper before its spectral envelope. The rates use the same musical cases.

Each of 27 groups contains ten possible continuations. These include an unchanged ring, a gradual fade, a temporary 72% amplitude dip on either string, a mute of either string, two strengths of overlapping upper re-pick, a stopped upper followed by a 34 ms gap and a lower re-pick. Overlapping picks have 9 ms of overlap. The continuous fade is labelled through the end of its envelope. Some very soft tails may be perceptually ambiguous.

A complete clip has every intended start delivered within 30 ms, no extra starts or open notes and all releases from 20 ms early to 50 ms late. The normal scorer uses one-to-one matching, 50 cents and an 80 ms association window. A late match can still miss the 30 ms deadline. Deterministic comparisons use 64-sample blocks, a simulated one-sample processing charge and the normal output scheduler. Timing measurements are separate.

The following 48 kHz counts are ordered **riseBank / pairJoint / pairRenew**. Each row has 27 clips. The final column counts timely third attacks where a re-pick or restart was intended.

| Action | Complete | Extra starts | Timely third attacks |
|---|---:|---:|---:|
| ring | 12 / 18 / 18 | 1 / 1 / 1 | — |
| fade | 1 / 4 / 4 | 1 / 1 / 1 | — |
| dip | 4 / 8 / 8 | 4 / 4 / 4 | — |
| bassDip | 3 / 17 / 18 | 20 / 5 / 1 | — |
| upperMute | 21 / 22 / 22 | 1 / 1 / 1 | — |
| bassMute | 20 / 22 / 21 | 1 / 1 / 1 | — |
| repick | 1 / 16 / 15 | 1 / 1 / 1 | 1 / 19 / 18 |
| softPick | 0 / 8 / 8 | 3 / 2 / 2 | 0 / 9 / 9 |
| restart | 0 / 14 / 12 | 4 / 1 / 1 | 1 / 21 / 20 |
| bassPick | 0 / 3 / 4 | 8 / 14 / 3 | 0 / 13 / 19 |

A paired bootstrap resampled all ten continuations together, 10,000 draws of 27 root, interval and level groups. The estimated increase in complete clips for `pairJoint` was 25.9 percentage points at each rate. The 95% intervals were 19.6–32.6 points at 48 kHz and 19.3–32.6 at 44.1 kHz. The 48 kHz change in third attacks was +55.6 points (44.4–65.7). These intervals describe variation across these generators. We used the screens in development, including to select settings. The two rates are correlated. There is no fresh performance estimate here.

| Rate and method | Complete / 270 | Third by 30 ms / 108 | Timely with correct release / 648 | Missed starts | Early / late Off | Absolute Off p95 |
|---|---:|---:|---:|---:|---:|---:|
| 48 kHz · riseBank | 62 | 2 | 344 | 114 | 62 / 117 | 414 ms |
| 48 kHz · pairJoint | 132 | 62 | 453 | 54 | 59 / 72 | 311 ms |
| 48 kHz · pairRenew | 130 | 66 | 465 | 52 | 45 / 76 | 250 ms |
| 44.1 kHz · riseBank | 55 | 2 | 323 | 104 | 67 / 127 | 413 ms |
| 44.1 kHz · pairJoint | 125 | 61 | 442 | 43 | 63 / 69 | 293 ms |
| 44.1 kHz · pairRenew | 122 | 63 | 452 | 42 | 50 / 72 | 251 ms |

At 48 kHz, matched median / p95 onset delay changed from 21.2 / 29.5 ms to 20.6 / 29.5 ms with `pairJoint`. At 44.1 kHz the figures were 21.5 / 30.1 ms and 21.2 / 30.1 ms. At 48 kHz observed pitch coverage went from 79.8% to 86.2%, with the mean of clip p95 pitch errors rising from 10.15 to 10.48 cents. No scored swaps or open voices remained on this particular screen. Mistaking a repeated note for a single sustain can produce both a miss and a very late Off.

## Regression screens

Entries are **starts delivered by 30 ms / extra starts**. Attacks is the full intended denominator at each rate. The original [rapid-picking and movement fixtures](../bench/string-cases.mjs) contain matching no-pick controls. All results are measured locally.

| Screen | Attacks | 48 kHz riseBank | pairJoint | pairRenew | pairSelective | 44.1 kHz riseBank | pairJoint | pairRenew | pairSelective |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| decays | 648 | 522 / 44 | 582 / 31 | 586 / 16 | 587 / 16 | 512 / 36 | 571 / 24 | 573 / 9 | 575 / 9 |
| crossings | 225 | 192 / 4 | 220 / 2 | 220 / 2 | 220 / 2 | 192 / 4 | 221 / 4 | 221 / 4 | 221 / 4 |
| gestures | 270 | 246 / 26 | 265 / 23 | 260 / 22 | 265 / 23 | 248 / 24 | 263 / 20 | 258 / 16 | 263 / 20 |
| audit | 288 | 230 / 20 | 279 / 3 | 260 / 11 | 276 / 8 | 230 / 15 | 276 / 3 | 259 / 5 | 274 / 8 |
| arrivals | 264 | 264 / 0 | 264 / 1 | 264 / 1 | 264 / 1 | 264 / 0 | 264 / 1 | 264 / 0 | 264 / 1 |
| factors | 528 | 528 / 0 | 528 / 1 | 528 / 1 | 528 / 1 | 528 / 1 | 528 / 1 | 528 / 1 | 528 / 1 |
| proofs | 207 | 188 / 2 | 188 / 7 | 188 / 5 | 188 / 5 | 189 / 2 | 189 / 6 | 189 / 4 | 189 / 4 |
| sustains | 198 | 185 / 3 | 182 / 3 | 182 / 3 | 182 / 3 | 185 / 4 | 183 / 4 | 183 / 4 | 183 / 4 |
| fixed | 233 | 226 / 0 | 226 / 0 | 226 / 0 | 226 / 0 | 212 / 0 | 212 / 0 | 212 / 0 | 212 / 0 |
| stress | 608 | 604 / 3 | 603 / 3 | 603 / 3 | 603 / 3 | 600 / 2 | 599 / 2 | 599 / 2 | 599 / 2 |
| strings | 504 | 491 / 0 | 492 / 1 | 492 / 1 | 492 / 1 | 485 / 1 | 486 / 2 | 486 / 2 | 486 / 2 |
| transfer | 504 | 432 / 24 | 432 / 24 | 432 / 24 | 432 / 24 | 431 / 27 | 431 / 27 | 431 / 27 | 431 / 27 |
| overlap | 430 | 416 / 7 | 417 / 7 | 417 / 7 | 417 / 7 | 415 / 10 | 415 / 10 | 415 / 10 | 415 / 10 |
| challenge | 120 | 99 / 5 | 99 / 5 | 99 / 5 | 99 / 5 | 99 / 6 | 99 / 6 | 99 / 6 | 99 / 6 |
| interference | 48 | 32 / 19 | 32 / 19 | 32 / 19 | 32 / 19 | 32 / 24 | 32 / 24 | 32 / 24 | 32 / 24 |

- On `crossings`, the first upper still arrived in all 90 cases. Timely **second** attacks went from 12 to 40 of 45 at 48 kHz and 12 to 41 at 44.1 kHz. False starts on the 45 matched unpicked controls changed from three to zero at 48 kHz and remained at two at 44.1 kHz. At 48 kHz the absolute Off p95 dropped from 386 ms to 26 ms. On `gestures` the second attack improved from 30 to 49 of 54 and from 32 to 47. Ten extras remained on the 54 unpicked controls at each rate.
- On `audit` the 48 kHz absolute Off p95 improved from 82 to 27 ms with `pairJoint`. Its mean of per-clip pitch p95 increased from 6.48 to 12.38 cents while coverage rose from 88.9% to 93.4%. Correctly sending a re-pick does not establish accurate pitch tracking through it.
- The fixed C2 with C3 (48, 130.81 Hz) or G3 (55, 196.00 Hz) comparison retained 98/100 and 96/100 joint successes respectively at 48 and 44.1 kHz. Quiet upper recall was preserved on the factor and arrival screens. There was an extra 48 kHz start on each. `proofs` gained five extras at 48 kHz. The stress screen lost a timely attack per rate. On `interference` there were still 17 voices open at 48 kHz and 18 at 44.1 kHz. Simultaneous missed notes and scrape rejection remain unsolved.
- `sustains` includes 18 close-interval groups with single-note, one-semitone and two-semitone continuations plus 12 groups with long rings, late mutes and re-picks around 1.63 s. Of 12 late upper picks at 48 kHz, nine became timely with the previous method and only six with the two principal candidates. A 3 s extrapolation trial lost one more relative to its 1.2 s control. Errors accumulate even when the input is deterministic.

## Why retain several comparisons?

The [settings](../bench/duet.mjs) keep the individual changes available. Highlights below are at 48 kHz.

- `pairOff` halved the 30 late releases in `arrivals`. Holding a note whenever energy remained could prolong an incorrect prediction. `pairPick` delivered 27/45 second picks on `crossings` and produced **61 extras** on `arrivals`. Comparing each error to its recent history in `pairJump` delivered 41/45 with one extra on `arrivals`.
- `pairTrack` protected a persisting lower pitch. `pairResume` retained a silent upper model after a mute. The latter delivered 23/27 return attacks but initially lost many of them again within a few hops. The confidence checks in `pairCare` bridged the first frames of the restarted note. Simply widening the analysis window in `pairWide` cost four timely second picks on `crossings`.
- `pairBands` used an extra test for disappearing harmonics in the original signal. Monitoring fixed frequencies cut moving notes early 25 times on `crossings`. Following the pitch with `pairFollow` brought this to six. Requiring a recent sharp decline in `pairFall` reduced it to two. Subsequent tests also attempted to preserve temporary level dips.
- `pairSign` and `pairUnique` tried to reject the negative copy left by a missed simultaneous upper when muted. `pairSign` reduced extras on `transfer` from 24 to 19 but reduced timely `arrivals` starts from 264 to 259. A different early neighbour veto in `pairNear` removed a repeated false start just before C3 on `ring_36_12_-15` and its siblings. It lost four genuine timely starts in the close-interval comparison against `pairLower`. Keep both vetoes disabled.
- For a fifth, the original exclusion distance of 0.85 bass fundamental spacings could eliminate every low harmonic. `pairFifth` permits 0.39 near the 3:2 ratio and increases the projection span where possible. `pairRenew` also checks for energy in the bass bands after a lower re-pick even though their old phases no longer apply. These changes reduced false starts on `bassPick` from 14 to six to three. Only four of 27 clips were completely correct. The cost on `audit` and `gestures` is why `pairJoint` remains the lead experiment.

## What happens when the bass is picked again?

Looking at individual Off times exposed two different problems. Some upper notes stayed on until the bass was silenced about 150 ms later. Conversely, releasing an upper could immediately cost the lower note because its waveform still contained part of that upper. We tested the following changes in sequence.

- `pairAnchor` keeps the lower energy check of `pairRenew` but restores the original spacing between the bass bins and upper harmonics. This restored 279/288 timely attacks with three extras on `audit` at 48 kHz. Only three of 27 `bassPick` cases were complete.
- `pairRefit` and `pairBridge` estimate a new lower component in each upper band. Estimate the upper just before the bass re-pick, advance its phase and apply a nominal exponential decay of 1.8 per second. Subtract it from the current mixed projections. Predict this remaining component 12 ms forward from two complex observations. A new error opposite the predicted upper, confirmed on two observations across multiple harmonics, suggests a mute. The initial short window gave no additional complete `bassPick` cases over `pairAnchor` or `pairRenew` respectively.
- `pairWindow` uses 3.25 bass periods (25–55 ms) and estimates the pre-pick upper from windows ending 42 and 30 ms before the lower decision. `pairRelay` tests for another upper attack when the size of the new error rises well above its recent history. `pairPivot` also replaces the bass waveform with its latest cycle after an independently evidenced upper mute. That last change took `bassPick` from five complete to fourteen at 48 kHz. These variants allow the wider buffer to affect the original bass attack test. They incurred eight extras on that slice.
- `pairSplit` restores the 26 ms maximum for the lower attack test while keeping the longer refit after detection. Compare with `pairHandoff`, which only refreshes the waveform after a mute. The refit added nine complete `bassPick` cases at 48 kHz. `pairSplit` had the same three extras as `pairRenew`.
- The lost rapid attacks in the comparison between `pairJoint` and `pairRenew` were all on fifths. Close bass bins can contain substantial energy from the upper. `pairSelective` keeps them for deciding a lower re-pick. If the bass level and phase remain consistent, only the more distant bins can veto an upper attack. This recovered 16 of the 19 lost timely attacks at 48 kHz. The extra starts still exceed the `pairJoint` count at both rates.

The new `rebuilds` screen tests each lower re-pick with five different continuations sharing identical history. The roots are C2 (36, 65.41 Hz), F2 (41, 87.31 Hz) and B2 (47, 123.47 Hz), with the same three intervals, −10 or −17 dB and different seeds. Each of 18 groups contains a continuing ring, a mute of either string, a temporary 70% dip of the upper and a further overlapping upper pick. Changes follow the bass re-pick by 95–251 ms. The estimates below come from the development comparisons. Each cell shows **48 / 44.1 kHz**.

| Method | Complete bassPick / 27 | Complete decays / 270 | Complete rebuilds / 90 | Timely rebuilds / 288 | Extra starts on rebuilds | Timely audit / 288 | Audit extras |
|---|---:|---:|---:|---:|---:|---:|---:|
| riseBank | 0 / 0 | 62 / 55 | 0 / 0 | 180 / 175 | 18 / 18 | 230 / 230 | 20 / 15 |
| pairJoint | 3 / 2 | 132 / 125 | 13 / 13 | 220 / 210 | 40 / 36 | 279 / 276 | 3 / 3 |
| pairAnchor | 3 / 2 | 132 / 125 | 16 / 16 | 220 / 210 | 40 / 36 | 279 / 276 | 3 / 3 |
| pairRenew | 4 / 3 | 130 / 122 | 21 / 22 | 240 / 230 | 24 / 15 | 260 / 259 | 11 / 5 |
| pairHandoff | 5 / 4 | 131 / 123 | 23 / 24 | 240 / 230 | 24 / 15 | 260 / 259 | 11 / 5 |
| pairSplit | 14 / 11 | 140 / 130 | 26 / 26 | 241 / 230 | 24 / 16 | 260 / 259 | 11 / 5 |
| pairSelective | 14 / 11 | 144 / 134 | 29 / 27 | 246 / 230 | 19 / 16 | 276 / 274 | 8 / 8 |

The aggregate hides the limiting case. Of the 29 complete `pairSelective` clips at 48 kHz, eight were rings, eleven upper mutes, eight lower mutes, **one temporary dip and one further pick**. Only one of the eighteen final upper attacks was delivered on time at 48 kHz and none at 44.1 kHz. This is a weak result even though the total timely count improved. On `pickHigh_47_19_-10` the same attack succeeded at 48 kHz and failed at 44.1 kHz. Compare `liftHigh_47_19_-10` where the same history leads into a temporary dip and an early cut. Traces also preserve both mute orders and a held control. Keep `pairSelective` for focused comparisons.

The `handoffs.csv` breakdown separates earlier mistakes from later misses. With `pairSelective` at 48 kHz the lower re-pick arrived on time in 13 of 18 groups. In ten groups the initial bass also ended in range, and the replacement bass and original upper both had timely starts and were still active at the last intervention. Eight of these ten original uppers lasted more than 50 ms too long. At 44.1 kHz the corresponding counts were 11, nine and seven. Even when earlier tracking succeeds, the method often treats two upper notes as one sustained note.

## Local recording checks

These are 48 kHz Date A development diagnostics. Files were verified against local hashes. Each replay used a single mixed signal. The detector never sees the isolated signals, schedules or cue positions. Generated traces, IDs and source hashes remain in the ignored output directory. No holdout or live transport was used.

### Synthetic upper over a recorded bass

The [same 90 injections](../bench/bass-injection.mjs) as in the bass study superimpose C3 or G3 at −12, −18 or −24 dB on fifteen N01 excerpts from one source recording. Count a timely injection only if the unmodified control did not already produce the target. Release success requires a timely note and Off within −20 to +50 ms of the imposed end. Open means still active at the end of replay, 180 ms after the imposed end.

| Common gain | Injections | Timely for each | Released riseBank / pairJoint | Open riseBank / pairJoint |
|---|---:|---:|---:|---:|
| −6 dB | 90 | 42 | 38 / 41 | 1 / 0 |
| 0 dB | 90 | 48 | 30 / 46 | 7 / 1 |
| +6 dB | 90 | 50 | 23 / 47 | 23 / 1 |
| +12 dB | 30 | 12 | 5 / 10 | 7 / 2 |

At unity both had a net two other starts above the unmodified controls. The two remaining release errors for `pairJoint` were an open note on N01-02 and a cut 201 ms early on N01-15. At +12 dB only 30 mixes passed headroom checks. Compare the two methods within that row. Several earlier alternatives failed here. `pairTrack` released just 9 of 48 in range at unity and left 37 open. `pairBands` released 46 in range with no open notes but added six other starts.

### Recorded upper over recorded bass

The [second diagnostic](../bench/duet-audio.mjs) draws from all twelve N02 upper excerpts across two source recordings. Each segment starts 200 ms after a provisional cue. The upper starts 560 ms plus 17 samples per excerpt index after the N01 cue, lasts 420 ms and has an imposed 3 ms attack and 6 ms fade. A re-pick replaces it with a different excerpt of the same key after 180 ms with 9 ms of overlap. Levels of −12 and −18 dB compare the first 80 ms of the source segment to the preceding 80 ms of the bass by RMS. Both keys, levels and actions across fifteen bass excerpts yield 120 mixtures with 180 imposed upper attacks. Paired prefixes were checked before each intervention.

| Method | Timely / 180 | Second / 60 | Timely and released / 180 | Open among timely | Net other starts |
|---|---:|---:|---:|---:|---:|
| verifiedStrike | 52 | 16 | 24 | 22 | +21 |
| riseBank | 86 | 12 | 35 | 41 | +18 |
| pairCare | 88 | 14 | 29 | 44 | +20 |
| pairEdge | 88 | 14 | 45 | 16 | +21 |
| pairNear | 92 | 18 | 51 | 21 | +21 |
| pairJoint | 88 | 14 | 40 | 24 | +17 |
| pairRenew | 88 | 14 | 40 | 24 | +17 |

A target is within 50 cents and delivered in the first 30 ms. No matching parent-only attacks occurred in these windows. The release tolerance is the same as above. Open is checked 220 ms after the last endpoint. Net other starts subtract timely matches and starts on parent-only audio from total starts between the first intervention and 80 ms after the last endpoint. Cancellation between errors is possible. The result cannot establish a natural false-trigger rate. Each control shares an underlying performance with its derivatives. These are controlled envelope changes on real audio, with no reviewed pick timings. The upper re-pick gains on synthetic mixtures transferred only weakly.

### C3 and G3 with rapid fifths

The N01 controls above only test intervals of 12 and 19 semitones. For a closer fifth, use the six N02 C3 excerpts as the lower voices and the six N02 G3 excerpts as the upper sources. The same level and envelope recipe now tests −6, −12 and −18 dB. The four actions per group are hold, one re-pick after 180 ms and two runs of four picks spaced 67 or 101 ms apart. Each pick changes the upper source excerpt. The 18 groups give 72 mixtures, 198 imposed attacks, and six additional parent-only controls. No paired parent attack occurred in the scoring windows.

| Method | Timely / 198 | Timely at 67 ms / 72 | Timely at 101 ms / 72 | Timely and released / 198 | Open among timely | Net other starts |
|---|---:|---:|---:|---:|---:|---:|
| riseBank | 103 | 33 | 31 | 46 | 30 | +28 |
| pairJoint | 126 | 42 | 43 | 82 | 10 | +23 |
| pairRenew | 112 | 40 | 34 | 60 | 10 | +28 |
| pairSelective | 126 | 42 | 43 | 82 | 10 | +24 |

The methods each got the same 68 first attacks out of 72. The gain from `riseBank` to `pairJoint` came from re-picks, up from 35 to 58 of 126. Only four of the 78 event streams differed between `pairJoint` and `pairSelective`. A temporary level change or picking noise in a real performance can differ significantly from these imposed envelope changes. The materials reuse the same recordings and supply no new independent players or sessions.

### Unmodified recordings

Across 85 excerpts, `riseBank` and `pairJoint` each started 290 voices, left 17 open and produced 53 starts on scrape material. The nearby-key check fell from 123 to 122 of 132 provisional cues (−50 to +120 ms). This checks navigation only. On N03-B1 both started C3 at sample 105280, roughly 96 ms ahead of the provisional cue at 109895. The control released at 111040, restarted at 111168 and ended at 210432. The new tracker held the first C3 until 236032. Only one independently brighter upper bin supported it.

The event hashes for all 85 unmodified excerpts matched exactly between `pairJoint` and `pairSelective`. So did every delivered event in the 350 gain-study replays and in the 135 recorded-upper replays over N01, including the parent-only controls. The apparent sample counts overstate the number of independent examples. The additional fifth screen above is the only recording study where the refit changed any events.

`pairCautious` hands control back when fewer than two upper bins qualified. It restored the nearby cue count with 291 starts and 17 open voices, leaving the same premature start. The price was 119 complete synthetic decays and 53 timely third attacks at 48 kHz, down from 132 and 62. This example needs adjudication before treating either note history as correct.

## Timing and verification

Two sequential, unpaced runs reversed the order of the three principal methods. Each used 31 clips at each sample rate, including five new overlap cases. Fixed 32, 64, 128 and 256 sample schedules plus two variable schedules produced 272,076 callbacks per method per run. The machine reported AMD Ryzen 7 Microsoft Surface Edition, Windows 10.0.26200 and Node v24.24.0. Values below are **forward / reverse**. These measurements precede the extra bass refit trials and the extraction of their shared harmonic projection loop. Each run retains its exact code hashes.

| Method | Mean µs | Worst clip p99 µs at 48 kHz / 64 | Width misses | Late blocks | Peak ms | Peak queued samples | Sampled RSS increase MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| riseBank | 42.57 / 38.76 | 336.9 / 175.1 | 284 / 40 | 287 / 44 | 9.48 / 2.28 | 391 / 52 | 12.2 / 19.4 |
| pairJoint | 45.91 / 43.69 | 602.2 / 384.6 | 195 / 69 | 199 / 75 | 7.01 / 2.21 | 273 / 62 | 18.3 / 34.5 |
| pairRenew | 44.37 / 45.65 | 421.5 / 458.9 | 62 / 286 | 68 / 285 | 5.09 / 4.95 | 181 / 212 | 21.2 / 21.1 |

Time covers the engine callback only, including runtime pauses. The simulated queue accumulates backlog. Width misses compare the work to the input block duration. Late blocks compare completion including backlog with the following boundary, whose width may differ. Memory is the largest sampled increase over the start of a clip in a shared process. The large order effect and spikes on noise and single notes make rankings unreliable. All three missed deadlines. The deterministic accuracy tables cannot be read as measured live latency. The second pair of runs below measures the two leading methods on the final code, with the same schedules and callback counts. Both still exceeded callback budgets.

| Method | Mean µs | Worst clip p99 µs at 48 kHz / 64 | Width misses | Late blocks | Peak ms | Peak queued samples | Sampled RSS increase MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| pairJoint | 47.80 / 44.76 | 370.5 / 268.5 | 471 / 60 | 476 / 70 | 6.89 / 2.96 | 299 / 68 | 11.4 / 17.8 |
| pairSelective | 45.83 / 48.44 | 264.9 / 358.9 | 83 / 415 | 85 / 421 | 6.32 / 7.62 | 188 / 334 | 18.8 / 11.2 |

[Tests](../bench/duet.test.mjs) cover shared prefixes, different futures, waveform and ID continuity through both re-pick orders, mute and restart, both rates, variable blocks, dry parity, stalls, stop, reset by reconstruction, silence and rejection of non-development sources. The full suite passed 74 tests. After extending the local recording fixture we rechecked the recipe and verified all 213 mixture and parent input hashes for the recorded upper experiments. Across 97 benchmark jobs and 42 configurations the combined index contains 59,241 distinct results with 4,524 matching repeat rows checked separately. These counts include timings and correlated derivatives. They exclude the separate local overlay diagnostics. The original `riseBank` matched all 4,127 shared rows of the earlier comparison including event hashes. This study ran the individual jobs in batches. The [suite driver](../bench/duet-suite.mjs) assembles the commands for a new run. The [summary](../bench/prediction-summary.mjs) checks input identity and exact repeated rows. The [viewer](../bench/motion-view.mjs) renders seven synthetic examples with the timing of true changes, emitted notes, lower prediction error and surviving upper partials.

## Phase decision

Stay in Phase 4. Keep the rapid-picking and noise controls alongside any new long-ring experiment. The dominant unresolved question is whether a change in one string explains the mix better than damping or re-attacking its neighbour. The next comparison should measure the competing continuations over the same short block and penalize unnecessary changes. Start with the weak upper returns and transient dips following a bass pick. Test simultaneous attacks and scrape noise independently. Recheck callback tails before considering any live use.

Progress still needs reviewed labels for played examples, an untouched session after settings freeze, comparable real-time budgets, sustained voice identity and bend accuracy, and physical route and listening checks. No plugin, MIDI routing, model training or default change is part of this study.
