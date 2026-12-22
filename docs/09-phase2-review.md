# Phase 2 review and Phase 3 controls

The host-independent harness is ready for development experiments. **Phase 2 remains open for independent annotations, a sealed second date and physical transport.** The player authorized a Phase 3 start while those are pending. Neither a plugin nor a detector selection follows from this review.

## Evidence at the handoff

- Reran the [scripted controls](07-phase2-status.md) twice. The 168 replays per run gave the same deterministic SHA-256 as the original. All 16 sender preflights prepared 179 messages each and sent zero. Rerunning the WinMM inventory showed Microsoft GS Wavetable Synth and Steinberg UR22mkII -1 outputs, and Steinberg UR22mkII -1 input. No isolated return path was identified. A hardware input/output name pair is insufficient to establish loopback. This is a pre-send blocker. Next verify the [dedicated direct receiver and Live paths](06-live11-surge.md) with audio and event capture. Leave VST3 unverified.
- The nine development cards now cover 85 excerpts from 12 parents, 662.890 s in total. All selected source hashes, excerpt hashes and PCM ranges passed. Six schedules per excerpt gave 510 scripted replays and 2,410,560 simulated callbacks. The review sheet contains 132 provisional attack cues and ten additional noise/idle rows. N05 uses the final take, B01 omits 03, N02 uses 12R. The separate open-string checks are outside this audit.
- Z01 contributes a continuous 30 s idle segment, three groups of five gestures, and six intended D3 attacks (MIDI 50, 146.83 Hz). The group 2 scrape and decay come from the replacement recording. Exclude the partial decay. Keep fades censored where the file ends before the sound does. **Do not monitor the uncut N02, N03 or Z01 masters.** They contain clipped interruptions. The selected excerpts have no full-scale samples.
- Use two independent, output-blind listeners and [adjudication](02-benchmark.md#annotation-guide) before scoring note timing. No permission to distribute recordings or train models is inferred. Use synthetic stems for scored mixture tests until isolation and labels are verified. Keep every date A derivative on development. No holdout was read.

## Predeclared development experiment

Use the same two rates, fixed 64-sample primary clock, two consecutive qualifying observations and 20 ms release grace. Compare silence, M (periodicity), A (direct), B (greedy) and C (joint). Require common A/B/C proposals for attribution, then allow held feedback. No note labels, paths, future samples or sample-specific gains enter the engine.

Use synthetic S01/S02 and a separate synthetic two-note grid. Keep rates and derivatives paired. Include controls with changed phase. Primary joint endpoint is a timely upper at 30 ms with intact bass, charge unmatched starts and report all-target coverage. Inspect misses before and after candidate selection, both release orders, pitch motion and callbacks. Apply the [cost and FP ceilings](02-benchmark.md#cost-fairness-and-playability) before any selection. Diagnostic runs on development DI must keep unreviewed cues separate from scores.

The first pass is a conditional engineering comparison. No unconditional ranking, acceptance of a later-phase change, live adaptation or wrapper work without the missing evidence.
