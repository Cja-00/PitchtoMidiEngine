# Phase 2 · NST development session through B01

21 December 2026 · Local inspection only · [Verification record](07-phase2-status.md) · [Recording sheet](05-nst-recordings.md)

**Keep the usable takes.** The present evidence gives no reason for a blanket retake. It does give us a specific benchmark requirement. Pair each octave example with the same bass alone and vary the relative timing within a cycle. A genuine upper attack can coincide with a decrease at the shared frequency, even when the total level rises.

## What was checked

- Verified the before-tuning file, nine current sources and 42 excerpt hashes against the session sheet. All excerpt sample ranges were exact copies of the decoded source samples. The files are 48 kHz mono PCM24. The input path included sample-rate conversion, so native 48 kHz capture remains unverified.
- **Avoid playing the full N02 and N03 masters.** Both contain clipped disturbances outside the selections. N02 has 281 full-scale samples and N03 has 3,405. The audit uses N02 through 65 s with the separate G3 replacement, and only the six N03 excerpts for replay. No selected excerpt hit full scale. Keep the originals unchanged.
- Replayed 45 inputs under six block schedules, rotating DI Pass, Mute and switching. Checked input sample hashes, dry output, observation, availability and delivery across 1,817,791 simulated callbacks and 756 scripted markers. All 270 replays passed. This tests clock handling and sample preservation. No estimate of detector or host latency follows.
- Checked 600 seeded, small attack groups against exhaustive assignment and 400 seeded block and stall schedules against an independent timing calculation at 44.1 and 48 kHz combined. The stress suite uses generated inputs and runs without the session files.

## Measured observations

C2 is MIDI 36 at 65.41 Hz. Its second harmonic coincides with C3 (48, 130.81 Hz). Its third at 196.22 Hz is near G3 (55, 196.00 Hz). We measured Hann-windowed magnitudes at fixed multiples of C2. Each measurement includes all contributions at that frequency.

For each of 15 N01 attacks, 250 ms windows started 0.1, 0.4, 0.8 and 1.2 s after the cue. The octave component exceeded the fundamental by **0.78 to 12.97 dB in all 60 windows**. A strong octave alone is weak evidence for a second note on this guitar.

For played pairs we compared 250 ms windows ending 100 ms before and starting 100 ms after the upper cue. We also crossed three widths (100, 250, 400 ms) with three cue shifts (−20, 0, +20 ms).

| Played entry | Shared frequency change | Total RMS change | Shared change over nine settings |
|---|---:|---:|---:|
| N03-B2, C3 | −4.21 dB | +2.15 dB | −4.77 to −3.93 dB |
| N03-B3, C3 | −6.98 dB | +1.27 dB | −8.43 to −5.37 dB |

Four of six C3 entries decreased at the nominal settings, three across all nine. At the same lag as N03-B3 the nominal change on 12 isolated N01 controls excluding tone sweeps was −2.59 to −0.70 dB. Those are different performances. For G3, five of six nominal changes increased, but the same band on isolated bass could fluctuate substantially. Decay, beating, tuning, weak components and rough cue placement complicate interpretation.

## Controlled comparisons

Two provisional trios of 1.3 s crops exercised the [M01 grid](02-benchmark.md) in memory. The first used N01-06 with N02-03 and N02-02. The second used N01-11 with N02-09 and N02-12R. All 160 combinations passed gain, offset, release-order and peak checks. The maximum peak was −3.50 dBFS. No derivative WAVs were retained. Source isolation still requires review.

At exactly +500 ms, all 16 distinct entry conditions increased the shared component relative to the identical bass alone. Holding gain fixed, we moved the entry by 0 through 15/16 of one nominal upper period in 16 steps, rounded to samples. The same 50–300 ms interval relative to each entry was measured against the corresponding bass samples. **100 of 256 comparisons decreased.** For N01-11 plus N02-09 at −6 dB the change ranged from −6.84 to +3.83 dB. Interference can produce this effect. The cause of any individual played example remains open.

Total RMS also fell in 71 of 256 comparisons over the initial 30 ms. Delaying that window by 15 or 30 ms gave 39 or 33 decreases, with 26 common to all three. These counts depend on alignment. In the 27 isolated candidates, moving the first 100 ms calibration window by ±15 ms gave a maximum spread of 2.82 dB.

**Decision for later comparisons.** Retain the standard timing grid and add matched timing variations as a separate stress set. Test any required rise in total level or shared harmonic energy against these counterexamples. Keep derivatives with their parents. These are repeated measurements on two groups from one date. They give no population miss rate or independent validation.

## Review before scoring

The local review CSV contains 126 intended cues. Onset and release review columns are blank. Use zero-based source frames for annotations and the excerpt column for navigation. Keep uncertainties and censored releases explicit.

- Check N01-15 and N03-A3 for missing final releases. Verify the two damping orders in N04. Resolve simultaneous and rolled N05 attacks separately.
- Check the transition between N06-03 and N06-04 for residual sound. Confirm each N07 burst and the A3–G3–F3–E3 closing line.
- Keep B01 attempts 01, 02 and 04. Exclude 03. Mark the smaller bend as played and check for an independent held D3. Do not force the nominal whole tone.
- The player authorized local benchmark scoring of the supplied recordings through B01. The authorization is recorded in the private session sheet. Independent label review remains outstanding.
- The [subsequent card audit](09-phase2-review.md) includes Z01. The post-session tuning check was recorded separately. Keep the separate date B sealed. Live 11 and Surge XT receiver and audio captures remain outstanding.

[Reproduce the local audit](../bench/README.md#inspect-the-first-nst-session). No recordings, review sheets or local manifests belong in Git.
