# Fixed baseline comparison and exploratory note decisions

**Decision.** Reject all four operating points for live use. No tested threshold reached even two false starts per active minute. Improving the evidence needed to start a note has higher priority than adding playing modes. A separate signal for new excitation needs to distinguish an actual string attack from a changing partial or a click. Preserve quiet octave examples when testing it.

[Handoff and outstanding checks](09-phase2-review.md) · [Reproduction](../bench/README.md#fixed-baselines-and-exploratory-trials) · [Protocol](02-benchmark.md)

**Verification.** Two complete fixed runs produced byte-identical uncompressed result tables including the event hashes for all 19,040 rows. SHA-256 was `8eac83e9dd6b2d3cb595133596bf4adcc5bd39df839282ab5ac6d7c20c335e33`. The second run included the optional admission hook with no intervention enabled. All 32 automated tests passed. The 20 detailed synthetic bundles cover the four methods on isolated C2, the octave, a moving neighbour, a quiet fifth and repeats. The local comparison chart uses active clips only. Callback measurements are load-dependent and excluded from that digest.

## What was compared

The fixed sweep used Node 24.24.0 on Windows, one JavaScript thread, 64-sample replay blocks at 44.1 and 48 kHz. The simulation charges block collection, one sample of work and rounding to the next available block boundary. It isolates algorithmic decisions. Measured callback costs are reported separately. There is no synth, host compensation or audio-output measurement in the algorithmic results.

- Per rate, 14 unambiguous controls, 80 controlled two-note mixtures and 18 stress clips give 112 inputs and 233 attacks. Fourteen includes silence and hum/click noise. The active table uses the full 110 clips containing notes, 2.814 minutes. Two deliberately identical waveforms with conflicting labels are excluded at each rate.
- The grid uses three **synthetic** stems, two upper pitches, five offsets, four level ratios and both release orders. It follows the M01 gain and fade recipe. The 18 additional clips cover a six-note chord, four repeat picks over bass and 16 phase offsets. All derivatives remain grouped. The 100 two-note pairs comprise four S01, 80 grid and 16 phase cases. The four repeat-pick encounters are reported separately from that denominator. Use `pairHits/pairN` for this table. The general `joint` field includes the repeats.
- M is a decimated YIN-style periodicity control with a 33-tap low-pass filter, 4:1 decimation and one active note. The longest tested lag reaches below C2. The high anchors and deliberate low outliers expose its range limitations.
- A, B and C use trailing Hann windows of 8, 16 and 32 ms, a 2 ms hop, interpolated FFT peaks, up to 32 peaks per view below 9 kHz, divisors 1–12, semitone votes and a 16-group shortlist. Harmonics refine the candidate frequency. A uses weighted projection on each template independently. B greedily subtracts 90% of each fitted column from a nonnegative residual for up to six selections. C uses four nonnegative coordinate sweeps with a sparsity penalty and optional held-amplitude prior. These are original research controls. The implementations, constants and trial bands are in [evidence.mjs](../bench/evidence.mjs).
- Compare a frozen list without feedback and a run where held notes get shortlist priority. Feedback cannot create missing proposals. At most six active voices, nearest continuation, two observations for birth, 20 ms loss grace, no stealing. Pitch moves relative to the original key on members 2–7 with ±48 semitone range. Velocity compresses fitted amplitude separately from support. A same-key repick without sufficient loss is a known weakness. No input label, stem, cue or tuning-check result reaches the engine.
- Support thresholds were 0.06, 0.09, 0.12, 0.16, 0.20, 0.25, 0.30, 0.38, 0.46, 0.55, 0.65 and 0.80. The illustrative 0.25 point was fixed before the full sweep. Smoke tests on a few synthetic clips informed pitch refinement and single-voice enforcement before freezing. The threshold scales vary by method. No false-start-matched ranking is possible here.

## Phase 3 measurements

At 48 kHz with feedback, 0.25 support. The four deadlines count correct deliveries over all 233 attacks. Clean starts by 30 ms also require no stray earlier attack in that matching window. Delays cover matched notes only. False starts include late, duplicate and wrong-first guesses.

| Control | TP / FP / FN | By 10 / 20 / 30 / 50 ms | Clean 30 | Matched median / p95 ms | Pairs / 100 | FP/min |
|---|---|---|---:|---|---:|---:|
| No output | 0 / 0 / 233 | 0 / 0 / 0 / 0 | 0 | — | 0 | 0 |
| M mono | 128 / 308 / 105 | 7 / 29 / 127 / 128 | 49 | 21.3 / 24.0 | 0 | 109.5 |
| A direct | 141 / 1583 / 92 | 11 / 48 / 60 / 135 | 24 | 33.3 / 46.0 | 2 | 562.6 |
| B greedy | 180 / 1936 / 53 | 9 / 39 / 156 / 177 | 31 | 29.3 / 37.3 | 16 | 688.0 |
| C joint | 177 / 1279 / 56 | 8 / 30 / 158 / 173 | 38 | 29.3 / 37.3 | 8 | 454.5 |

**Where the errors occur.** Within 30 ms all 233 target pitches appeared at least once in each polyphonic shortlist. This is a permissive ±50 cent observation over many guesses. A, B and C reached support for 226, 180 and 176 attacks respectively. The conversion to clean starts was poor. On S01-alone, C emits MIDI 80 around 16 ms after the C2 excitation and reaches MIDI 36 only around 37 ms after it. On the same clip M initially sends MIDI 37 and receives no attack credit for later bending. Increasing the proposal cap alone has little justification.

- In the 80-cell grid A, B and C succeeded on 2, 12 and 6 pairs. The split by first-muted voice was 1/1, 6/6 and 3/3. At −18 dB all failed every pair. With held feedback disabled C achieved ten successes across the full 100 pairs versus eight with feedback. A and B had the same aggregate counts at this point.
- Early Off counts for M/A/B/C were 23/36/41/79. A also had 36 late releases including 32 over the hanging threshold. All four ended with zero open voices on the active synthetic set. On S02-bend, B and C both covered 98.2% of intended note frames, with about 25.6 cents moving RMS error and 14.65 cents maximum neighbour error. Extras remain chargeable even when these matched curves look good.
- At 44.1 kHz, timely totals were 126/65/87/80, with 0/0/8/18 pair successes. The drop from 158 to 80 for C shows strong sensitivity near the deadline. Do not pool the rates as independent performances. At 0.80 C reached its minimum 18.48 active FP/min at 48 kHz, while delivering only 28 timely attacks and zero pair successes. Every other non-silent setting missed the ceiling too.
- Matched clip differences and 10,000 seeded resamples (seed 514) use equal-weight synthetic families within each rate. For C minus A at 48 kHz, mean timely fraction difference was +0.293 with a descriptive 95% interval of +0.111 to +0.490 across seven active families. Mean extras per clip over nine families differed by −2.15 with interval −23.03 to +19.91. These are stress variations on generated signals. They provide no player-population confidence interval or fresh-session validation.

## Cost screen

A separate run used callback wall duration rounded up to source samples, queue carry and simulated arrivals. It covered silence, S01 upper-first octave release, S02 bend and a dense chord for all six block schedules at both rates. There were 52,350 callbacks per method excluding additional observer runs. The counts below are missed current-width budgets, including backlog. The report also records misses against the next variable boundary.

| Method | 48 kHz, 64 samples worst clip p99 / max µs | Misses there | Misses all schedules | Largest sampled RSS increase MiB |
|---|---:|---:|---:|---:|
| M | 190 / 629 | 0 | 34 | 8.9 |
| A | 511 / 1144 | 0 | 193 | 3.9 |
| B | 541 / 1588 | 1 | 41 | 32.5 |
| C | 617 / 4078 | 4 | 25 | 31.4 |

The half-block target at 48 kHz/64 is 667 µs. A passing p99 there coexisted with spikes. RSS differences include harness and runtime behaviour. They cannot certify a private-memory ceiling. Timed trials include the tracker and event construction. They exclude the scoring and evidence cache. The JavaScript research path allocates inside processing and is unsuitable for a production audio thread. No method qualified for paced finalist testing under DAW load. No inference about audio dropouts in Live follows.

## Phase 4 exploratory changes

Each comparison changes one rule from the fixed setting, with the original policy retained as a control. For C on the 48 kHz active set, four observations instead of two cut extras from 1,279 to 322 but timely starts from 158 to 45. A 10 ms release grace raised extras to 2,232. Neither is a sensible default.

Two more tests change only new-note admission. The harmonic check requires three distinct long-view partial indices within 30 cents, including adjacent indices, each at least 2.5% of the frame norm. The rise check requires positive magnitude change above 30% of current weighted partial magnitude compared with the same neighbourhood 32 ms earlier. A rejected tentative voice can qualify on a later hop. All 672 corresponding base event hashes matched the original polyphonic streams.

| C at 48 kHz | FP | By 30 | Clean by 30 | Pairs / 100 | Early Off | TP at 25 cents / 50 ms separately |
|---|---:|---:|---:|---:|---:|---|
| Original | 1279 | 158 | 38 | 8 | 79 | 172 / 173 |
| Three harmonics | 592 | 161 | 85 | 13 | 63 | 179 / 177 |
| Spectral rise | 537 | 158 | 49 | 8 | 75 | 168 / 173 |

The harmonic check also improved clean starts from 40 to 66 at 44.1 kHz. It can suppress legitimate sparse spectra. The timing and extra-start rates remain far outside requirements. These exploratory points have no matched-cost or holdout claim.

## What happened on the guitar

All 85 selected excerpts ran through each fixed method. These are descriptive checks. No true onset, release, bend or accuracy score is available on the player takes. All methods emitted zero starts on 30 s of idle. On 15 N01 isolated C2 excerpts M/A/B/C emitted 81/789/882/517 starts respectively. A quiet input test alone would have missed the failure.

On a fixed subset of 54 excerpts we replayed both admission variants and verified the base event hashes. For C, the three-harmonic rule reduced muted-click starts from 318 to 242 and scrape starts from 210 to 121. Across six N03 clips it reduced all starts from 258 to 89. However, exact-key starts within −50 to +120 ms of the twelve rough cues fell from six to three cues covered. This loose navigation check neither resolves note identity nor proves recall loss. Keep N03 and the noisy negatives together for adjudication.

**Next engineering decision.** Keep the original controls and the three-harmonic intervention as a diagnostic. Test whether the held voice alone explains a changing set of partials before granting a new voice. Require comparisons against quiet and phase-shifted positives, a measured onset budget, explicit re-pick evidence and independent labels. With no viable fixed setting and no fresh date, a context switch would mix unqualified methods. Phases 5–7 remain deferred.
