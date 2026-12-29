# Session B · intake and handoff, 24 December 2026

[Persistent Phase 6 prompt](23-phase6-handoff.md) · [Original recording plan](21-fresh-session.md)

The player has completed the recording request. **No more recordings before a built Phase 6 prototype.** All N cards were allowed to decay naturally. Label actual sound and intended mutes. The earlier scripted durations are obsolete for this session. Phase 4 validation remains open. Proceed through prototype development with explicit evidence gaps.

## Local inventory

All 17 WAVs in `recordings/dev/SessionB` have distinct corresponding originals in `~/Music/UR22mkII Guitar Project/Recordings Project/Samples/Recorded`. Total duration 1,755.413 seconds. The exports are stereo 44.1 kHz 16-bit, with channels differing by at most two counts. Each matched a unique mono 48 kHz 24-bit take by duration and waveform correlation ≥0.993 at shared sample times. No full-scale samples on the originals. N01 and N05 peak close to full scale. This cannot rule out analog distortion.

The private directory `bench-out/session-b/` contains byte-verified copies under `mono/`, SHA-256 hashes and source mapping in `audit.json` and `inventory.csv`, a blank review packet in `blind.json`, and source-sample navigation in `map.json`. Originals and exports were left untouched. No completed blind review. The map groups 10 ms RMS frames above −45 dBFS with short gaps and discards isolated bursts under five active frames. These are navigation aids only.

| Role | Cards and observations |
| --- | --- |
| Diagnostics | Both tuning checks have six clear regions. Estimated opening frequencies in Hz, low to high, were 65.37, 97.96, 147.22, 219.73, 329.04, 392.03 before and 65.55, 98.14, 147.22, 220.09, 329.22, 392.21 after. All within about five cents of NST using a one-second Hann spectrum starting 100 ms into each region. |
| Development | N01 has 15 candidate low C attacks across 14 regions. Separate the entries near 33.26 and 46.25 s. N02 has 12 alternating C3/G3 entries. N06 has six harmonic/open attacks with the final tail reaching EOF. Z01 has noise activity from about 4 s. Do not assume 30 s of clean idle or count every start as false. |
| Development | P01 scale, P02 Cmaj7, P03 string skipping, P04 whole-tone riff and P05 sustainer. Preserve all five as regression examples. P02 has six energy regions starting at 4.51, 13.98, 21.79, 29.62, 36.39 and 43.50 s. Reconcile with the nine described gestures before assigning labels. |
| Reserved by file | N03, N04, N05, N07, B01, R01 have 8, 7, 18, 5, 3 and 24 energy regions respectively. No detector runs on these files. Review both release orders and individual attacks. This engineering split supersedes the original full-date holdout plan. It cannot establish generalization to an unseen recording date. |

## Preliminary screens, separate from formal accuracy results

The native Joint replay cut P05 voices after 1.406, 2.802 and 0.592 s. Each of the three acoustic regions lasted 16–20 s. Across 6,484 complete 8 ms windows after removing 250 ms from each end, none fell below 0.002 RMS. At release the engine's own level was 0.0525, 0.0412 and 0.0693. A diagnostic copy of `Engine::Core::follow` logged negative waveform gain estimates at the 16 ms loss timeout on all three. Event traces matched the original. See local `diagnostic.cpp` and `diagnostic.txt`. The first voice started on MIDI 47 and bent towards 48. Investigate pitch acquisition separately.

Raising sensitivity to +6 or +12 dB did little for the holds. Z01 starts rose from 75 to 112 and 171. In provisional noise windows 0–22, 45–68 and 91–118 s, starts rose from 54 to 66 and 94. No gate change recommended on this evidence. Native Relative and Joint gave identical event arrays across all nine development takes at default sensitivity.

The isolated Windows VST3 host sent identical dual-mono samples at 48 kHz with 64-sample blocks. The installed v0.1 plugin reproduced the local Joint build's event files byte-for-byte on all six inputs in an unpaced parity check. MIDI Guitar 3 used the locally captured Expressive C2 patch, DAW MIDI output, MPE ±48. Its unconfigured instance produced no usable events. Preserve `mg3.bin` locally. Use paced replay. No DAW, interface or synth was in the measurement.

| Provisional measure | Joint | MIDI Guitar 3 |
| --- | ---: | ---: |
| Correct by 30 / 50 / 80 ms, 33 isolated excerpts, repeat run | 0 / 15 / 27 | 1 / 13 / 31 |
| Matched median / p95, ms | 48.7 / 71.3 | 50.7 / 77.0 |
| Correct C2 by 80 ms | 13/18 | 17/18 |
| First start in the 80 ms window correct | 27/33 | 25/33 |
| All starts on the 66 s montage, including pre-roll and tails | 38 | 70 |
| P05 coverage within 50 cents, C3 / G3 / E4 interiors | 7.1% / 13.5% / 2.4% | 100% / 100% / 100% |
| P05 starts across the entire file | 3 | 17 |
| P02 time with C, E, G and B sounding together across 36.31 s of regions | 0.03 s | 17.24 s |
| P01 / P03 / P04 total starts | 123 / 53 / 105 | 262 / 209 / 154 |

Each 2 s montage excerpt includes 350 ms approximate lead-in and 10 ms edge fades. N01, N02 and N06 provide 18 C2, nine C3 and six G3 candidates. Measure from the first 1 ms RMS frame above −40 dBFS within ±100 ms of each acoustic cue to the producing block end. Accept the first onset within 50 cents including initial member bend, without credit for later correction. Moving the crossing to −43 or −37 changes 80 ms counts to 26–29 and 30–32. The initial Joint run had severe scheduling backlog. Its repeat had identical events and no over-budget process calls. The MG3 repeat had one over-budget call. Reported plugin latencies were 0 and 64 samples respectively. No subtraction. Some initial runs overlapped. Repeat sequentially before ranking. These are sample-domain availability estimates and provisional labels, not end-to-end latency.

P02 is a pitch-class proxy sampled every 10 ms, insensitive to octave and voicing. P05 interiors lasted 16.84, 19.30 and 15.74 s. Extra starts need review. The exploratory periodicity screen in `lines.json` covers only 277 ten-millisecond centers on P03, too sparse for a performance claim. On P01 at 37–45 s, Joint had the expected pitch alone on 182/407 selected centers versus 352/407 for MG3. Dense, non-periodic and ambiguous frames are underrepresented. No precise attack accuracy can be inferred from these counts.

## Reproduction for the next agent

From the repo root use Python 3.13 with NumPy, Node and the existing Windows toolchain. Intake via `python bench/session_b.py` is already complete and refuses to overwrite the directory. Preserve private results. The original folders are `jointTimed`, `mgTimed`, `jointRepeat`, `mgRepeat`, `liveCheck`, `gate` and `baseline`. Each VST run records the actual input, plugin, host, state and event hashes plus a log per file. Columns in event CSVs are sample at offset, block end, bus, event type, channel, key or controller, velocity or value, note ID, tuning or high byte. Use unique names for new captures.

```powershell
.\native\build.ps1 -Test
python bench/test_session_b.py
python bench/session_b_map.py
python bench/session_b_score.py
python bench/session_b_score.py --groups jointRepeat mgRepeat --solos-only
python bench/session_b_lines.py
# Optional new development runs, one at a time
python bench/session_b_gate.py --name gateNext
python bench/session_b_run.py jointNext joint solos P05 P02 P01 P03 P04
python bench/session_b_run.py mgNext mg3 solos P05 P02 P01 P03 P04
python bench/session_b_score.py --groups jointNext mgNext --gate gateNext
```

The map and line scripts use offline future samples for reference work only. The line script reads the original timed captures. Do not reuse the earlier generic `session-B` output name on Windows. Case-insensitive paths collide.
