# Phase 4 · Fresh session for the player

**Completed.** See [Session B notes](22-session-b.md) for actual takes, natural decays and the revised reserve. No further recordings until after the Phase 6 prototype.

The existing guitar takes are all from 21 December 2026. Please use a new performance on a different date. Keep it out of the tracker until the test settings and references are locked. A new edit, louder copy or rerender of date A cannot answer this question.

## What to record

Use the same guitar, clean pickup, controls, input gain and pick as date A where possible. Note any changes. Record the single mixed **mono guitar DI**, ideally 48 kHz and 24-bit PCM, through the instrument input. Leave headroom on the firmest pair. Aim for −12 to −6 dBFS peak. If a take clips, turn down the input and repeat that card. Leave out effects, normalization, fades, warping, gating, amp simulation and the synth. Check the open strings before and after. Keep the originals.

1. Repeat **N01–N07, B01 and Z01** from the [player sheet](05-nst-recordings.md#play-in-order). Three attempts per variation. For B01 keep D3 still while you bend the neighbour. Keep the full idle section and gaps between Z01 noises. Include the tuning checks.
2. Add **R01.wav** below. This short test covers an action missing from the nine original cards. If time is limited, R01 is the most useful first file. The other cards give the quiet note, false start, movement and release controls needed for the full comparison.
3. Save as individual WAVs in `recordings/holdout/` or a private folder outside OneDrive. One continuous clean recording with approximate card boundaries is fine. Keep it unedited. Provide a folder path and any mistakes or gear changes. No manual note timing, MIDI, Live set, plugin output or separate string tracks are required.

## R01 · Re-pick the bass under a ringing upper

Use open string 6 for the bass. Try the four endings below with string 5 fret 5, then with string 4 fret 5. Three attempts at each ending gives 24 short phrases. Leave two seconds between attempts and a few seconds of untouched DI at both ends of the file.

| Part | Play |
| --- | --- |
| Start | Pick open string 6 firmly. Keep it ringing. |
| Add | After about half a second, add the upper string quietly. Let both ring. |
| Repeat the low note | About a third of a second later pick **only the bass again**, leaving the upper ringing. |
| Ending A | Leave both ringing. |
| Ending B | About a quarter of a second after the bass re-pick, mute only the upper. |
| Ending C | At the same point, mute only the bass. |
| Ending D | At the same point, pick the upper again. Keep the bass ringing. |
| Finish | Let the surviving sound ring for about one second, then mute everything. |

Choose just **one ending per phrase**. Timing can be natural. No click is needed. If a neighbour stops by accident or a note buzzes, make a note of the attempt and add another one.

At A4 = 440 Hz the three pitches are C2 (MIDI 36, 65.41 Hz), C3 (48, 130.81 Hz) and G3 (55, 196.00 Hz). The open tuning, low to high, is C2 G2 D3 A3 E4 G4.

## Handoff and intake

The [session sheet](../bench/fixtures/session.txt) is optional for the player. The engineer can fill it from the handoff. Record the date, permission for local benchmarking and anything unusual. The primary folder check expects the first two fields to say `date-B, YYYY-MM-DD` and `holdout`, and local permission to say `yes` if granted.

For the engineer, the following checks are read-only with respect to the audio and leave detector output out of the review. Run from the repository root using a new run name.

```powershell
node bench/fresh.mjs session-B recordings/holdout
```

This checks only explicitly named cards in that folder and creates `bench-out/session-B/audit.json` and `blind.json`. Keep original names and hashes with the engineer. Give each reviewer a separate blank packet and the corresponding takes with matching neutral IDs. The command flags missing cards and rejects obvious clipping, digital silence, unsupported format and recognized duplicates. It cannot establish independence or find every edited copy, misplayed note, hidden overload or level problem. Verify the source history, tuning and room sound as well. For combined files, alternate formats or retakes, preserve the master and document exact ranges and exclusions before preparing the review packet. Never resample to pass the intake check.

## Decision protocol

- Finish date-A review and calibration separately. The existing development cues are navigation aids. Use two independent listeners, resolve ambiguous attacks and releases, and record pitch curves and stable ranges under the [benchmark protocol](02-benchmark.md). Check agreement using `node bench/review.mjs session-B first.json second.json` on the two completed packets. Do not expose predictions to reviewers.
- Freeze selected build, settings, source hashes, thresholds, cost cap, scoring and accepted references **before** replaying fresh audio. Group all derivatives with their physical source. Use primary native-rate, 64-sample, original-offset runs, including both release orders. Pair by performance, keep separate noise and idle denominators, and report misses, early cuts and release tails with attack speed. Do not use the unmodified card duration to dilute an active false-start rate.
- Use the predeclared active ceiling of 1 false start/minute, with sensitivity at 0.5 and 2. Compare within 0.25/min where supported. An insufficient duration or an unmatched operating point leaves the comparison inconclusive. Check compute, held IDs, C2, quiet upper entries, R01, repeated picking, pitch motion, noise and player judgement. Keep the fresh takes out of tuning. Only proceed to playing-context experiments when the [Phase 4 gate](04-roadmap.md#phase-gates) is met.
