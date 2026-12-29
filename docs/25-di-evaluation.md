# DI review and comparison protocol

[Authorization](23-phase6-handoff.md) · [Protocol](02-benchmark.md) · [Source audit](22-session-b.md) · [Work log](24-prototype-worklog.md)

## Provisional reference, 24 December 2026

Use the verified mono PCM24 originals at 48 kHz with their original level, lead-in and file end. One offline review using the DI alone is available. No independent musician adjudication or fresh-session generalization claim is possible. The previous region, montage and pitch-class results remain historical diagnostics. Labels are local hypotheses about sounded notes, especially where several strings overlap. The live engine sees mixed sample values only.

[Review helpers](../bench/phase6_reference.py) and [development cues](../bench/phase6_development.py) reproduce the ignored reference packets. Inspect 16–255 ms spectra, low partials, waveform slope and brightness around each transition. Nominal MIDI numbers locate the intended note. Estimate initial tuning from low partials in a stable post-pick span, falling back to nominal on short or unclear observations. The optional 5 ms contour uses centred interpolated peaks and marks gaps. These use future samples for reference work only.

| Development take | Intended attacks | What the DI supports |
| --- | ---: | --- |
| N01, N02, N06 | 15, 12, 6 | C2 singles, C3/G3 singles, sounding harmonics alternating with open C2. Distinct damping then a fresh C2 around 46 s. The final N06 note is still sounding at the cut. |
| Z01 | 6 | Three short D3 stops and three much longer decays. The last tail is censored. The repeated clicks, scrapes and brushes are non-command intervals by the exercise order. Intent of pitched resonances remains uncertain. |
| P05 | 3 | C3, G3 and E4. Effective damping near 21.51, 43.07 and 61.15 s. Residual low-level sound after damping. The bright edge near 60 s does not create a fourth sustained pitch. |
| P02 | 24 | Two four-pick arpeggios, two four-pick rolls about 138 and 132 ms wide, two near-simultaneous stacks. Stable fundamentals near 131, 197, 330 and 493 Hz support C3/G3/E4/B4 (48/55/64/71). No evidence for three more complete gestures in this source. Preparation near 36.4 and 43.5 s precedes the actual stacks. Finger technique and exact order of the common entries are uncertain. |
| P01 | 95 | 24 slow ascending, one restart, 46 up/down, 24 fastest ascending. The endpoints are near F2 and A5. The middle ascent skips a clear D4. The last ascent includes F♯3 and B♭3. Keep the weak C4 change and the two early D3 boundaries explicit. |
| P03 | 182 | 183 local changes, one slide boundary without a distinct labelled On. Repeated G4 and E♭4 interleave with lower motion and higher D5 and B♭4. The late weak changes are uncertain. Three provisional pitch lanes describe ringing, without assuming physical string identity. |
| P04 | 90 | Three groups of 30 attacks. Count actual chromatic turns, partial legato, rests, and a long final note per group. Keep the extra low sound before the riff, A3 near 22.3 s and final residue as separate observations. |

Each timestamp is on the source sample clock. For isolated attacks retain the earlier DI crossing (original −40 dBFS 1 ms cue, checked against the local rise) and the clear bright pluck, sometimes tens of milliseconds apart. For picking, review local spectral change and refine the bright edge within the labelled interval using second differences. Do not silently move onsets later for faster measured delay. Natural damping, weak tails, inferred transitions and known re-picks have different bounds. A cut is never a successful Off. An unresolved Off on a fully observed note stays unresolved. Treat exact acoustic end, intended release and file end separately.

## Analysis choices before comparison

Use ±50 cents at the initial sounding pitch, one global assignment at 80 ms with the next same-key lower bound, and retain every intended attack in deadline denominators. Count the first wrong start even after a correction. Score 5, 10, 15, 20, 30, 50 and 80 ms, matched median and nearest-rank p95, early and late releases, identity-bound coverage and pitch. Report extra starts inside the union of intended intervals separately from outside activity and noise. Do not pool repeats as new performances. Show timing and pitch tolerance sensitivity. The [original cost and matching requirements](02-benchmark.md#cost-fairness-and-playability) still apply. Unmatched operating points and disputed labels constrain interpretation.

Use identical untrimmed Float32 input on both audio channels to one VST3 at a time. [Capture](../bench/phase6_capture.py) verifies source hashes, plugin, saved state and [host](../native/event-test.cpp). The paced host starts each callback no earlier than collection of its last sample. It logs the requested offset and exclusive block end independently of wake lateness and process duration. Report the block end as a zero-compute lower bound and the next eligible 64-sample boundary after actual processing as the common conservative model. Neither includes Live, driver, converter or synth response. Save operating point, raw events, timings and source references locally. Preserve the installed v0.1 control and the same opaque MIDI Guitar 3 Expressive C2 state, with the saved DAW output and ±48 member setup. Check configuration and trial symptoms on each run. No tuning on the six reserve files.

## Paced development controls

Ran `python -u bench/phase6_capture.py Controls mg3 v01 v01 mg3` sequentially on 24 December. Use unique folder names. `python bench/phase6_report.py ControlsReport Controls/1mg3 Controls/2v01 Controls/3v01 Controls/4mg3` checks captures, repeats and raw configuration and writes per-card results, failure pointers, onset bounds and the aggregate. Hashes are in the local schedules and manifests. Exposure per pass was 14.642 min, 10.523 min active, 658,892 callbacks and 433 intended attacks across nine takes. File boundaries and performance context affect the result. Some low-level preparation notes counted as extras may sound intentional. Repeated clicks, brushes and scrapes on Z01 are deliberately non-command intervals.

| Scheduled first pass | v0.1 Joint | MIDI Guitar 3 |
| --- | ---: | ---: |
| By 5 / 10 / 15 / 20 / 30 / 50 / 80 ms | 5 / 5 / 39 / 118 / 192 / 219 / 237 | 16 / 24 / 28 / 30 / 189 / 318 / 369 |
| Clean by the same deadlines | 5 / 5 / 39 / 114 / 183 / 209 / 226 | 16 / 23 / 27 / 29 / 173 / 286 / 326 |
| Matched median / p95, ms | 20.2 / 60.0 | 29.9 / 63.3 |
| Misses / extras / wrong first | 196 / 207 / 11 | 64 / 900 / 43 |
| Extras/min overall / active | 14.14 / 10.83 | 61.47 / 29.17 |
| Extras inside Z01 noise annotations | 53 | 324 |
| Matched at 50 ms / at 25 cents | 219 / 227 | 318 / 356 |
| Matched early / late / hanging releases | 56 / 43 / 24 | 61 / 43 / 36 |
| Off error median / p95, ms | +12.0 / +343.3 | +8.6 / +462.3 |
| Any pitch present / correct bound ID, % of valid frames | 54.1 / 34.6 | 89.6 / 67.0 |
| Absolute cents on bound frames, median / p95 | 2.7 / 23.4 | 2.3 / 9.3 |
| Open voices at file ends, including censored tails | 5 | 4 |
| By 30 / 80 ms at the earlier block boundary | 194 / 237 | 213 / 370 |

The operating points are far apart. Do not infer an equal-error ranking from these totals. Conditional tuning error omits lost voices. On P05 MIDI Guitar 3 maintained almost continuous pitch presence yet the original matched IDs supplied only 30.3% in tune, with two early releases and 14 additional starts. Joint gave 6.4% on bound IDs. On P03 Joint delivered 24/182 by 80 ms with 29 extras. MIDI Guitar 3 delivered 131 with 78 extras. On P01 the same counts were 83/95 plus 40 and 92/95 plus 170. Use the raw first-start and release evidence alongside the aggregate.

Both controls repeated the scheduled deadline counts. The v0.1 event files were identical on all nine. The MG3 payloads were identical in order, with 117 event rows moving by 128 samples either way. Only Z01 had a shifted note event. MG3 reported 64 samples latency, v0.1 zero. No subtraction. Each MG3 run loaded the same opaque state, returned events with silent plugin audio and declared eight members, ±48 member and ±2 manager via RPN. Released members could retain bend at EOF. No inherited bend on a later start or unexpected in-file reset was detected. A gap around 150 seconds in N01 needs separate examination. No conclusion about licensing follows from event gaps alone.

The N01 gap started at the release of C2 near 149.955 s. The DI was still at about −21 dBFS RMS over second 150. Ran `python bench/phase6_interruption.py Interruption` as an unscored diagnostic with 20 seconds of silence prepended. The plugin kept a C2 through instance time 150 s and cut note 11 at 169.955 s. The event gap followed the material, consistent with tracking loss. No timed interruption was demonstrated. Keep all of the original data in the comparison. There was no substitution or repair.

Process p99 in µs in run order was 169, 133, 132 and 168. Maxima were 3377, 3203, 5892 and 3417. Processing exceeded the block budget 9, 2, 6 and 9 times. Including wake lateness there were 377, 448, 421 and 341 slips. The desktop was shared with offline development jobs. These costs include calls into the host event list during processing. Collection into the subsequent capture log is outside that clock. They cannot certify a live route or the isolated stress gate.

## Six reserved performances

At 02:16:23 UTC, before reference work on these takes, [the audited entry point](../bench/phase6_final.py) froze the plugin, host, relevant source files, saved settings, prior references, comparison definitions and order. Only then did the [DI-only reader](../bench/phase6_seal.py) open the six original files for annotation. Each read checks the recording and frozen inputs, and is journalled. The private cue sheet, plots, spectra and wire traces live under the ignored `bench-out/session-b/paired-p6` folder. No reserve-derived engine change. [Reference procedure](../bench/phase6_reserve_labels.py) and completed packets sealed at 02:28:05 UTC. Lock digest starts `c22b1c3c`, seal `5740b478`. This is a procedural audit with a hash chain on the local machine. It cannot prove blinding to a second reviewer.

| Take | Attacks | DI observations, without plugin output |
| --- | ---: | --- |
| N03, N04 | 12, 12 | Six C2 + C3 and six C2 + G3. Each has three upper-first mutes then three bass-first mutes. “Quiet” labels the intended addition. Its physical level cannot be separated reliably from the low harmonics. Extra weak lifts around 29.3 and 61.2 s on N03, 19.8 s on N04. Final weak low N04 ring reaches EOF. |
| N05 | 36 | Nine pairs at each interval. Three near-simultaneous, three low first and three upper first per interval. Rolled separations are 65.5–188.75 ms. Common attacks share a time with uncertain order. One abrupt upper cut around 96.67 s. The other 17 upper fades are ambiguous. |
| N07 | 28 | Three low notes with four G3 picks each, plus one extra full low attack near 27.87 s. G3 spacing 106.75–158 ms. Each closing line is A3 G3 F3 E3 (57 55 53 52). The second and third harmonics support a sharp final E3, approximately +27 to +33 cents on entry. Glides into F3 have wider timing windows. Low residue survives to file end. |
| B01 | 6 | Open D3 (50, 146.83 Hz) beside B3 (59, 246.94 Hz). Relative to the initial tuned B3, the measured rises are 92, 107, 107 cents. The D3 fundamental is damped before the upper stops, with some weak 294 Hz ringing. |
| R01 | 78 | 24 first bass picks, 24 upper additions, 24 low re-picks 506–869 ms after the upper, six later upper re-picks. Both intervals and all four endings. A quiet G3 contact between halves is a separate observation. Some initial low plucks move before the bright edge by up to 87 ms. |

The 172 intended notes include 32 with uncertainty about attack time, order or intent. Uncertain releases have their own bounds. No intended release in this set was inferred from a file cut. Residual rings reaching an end remain observations. The active time is the union of point intervals. A quiet ring classified as incidental still costs an extra start if the plugin plays it.

**Reading the endpoints.** Use an actual drop in low energy or the upper partials for distinct damping. For N05 inspect a 128 ms Hann spectrum every 5 ms, with a 150 ms average in dB around the fourth C3 or third G3 partial. Where the lower lines are unresolved, the last −45 and −60 dBFS crossings give an early bound and a nominal high-partial endpoint. Allow a late bound as far as group damping. Similarly bound R01 shared decays from the last distinct upper through damping. The exact end of one string cannot be recovered from a single shared peak. On the short N07 repeats use nominal Off 12 ms before the next edge with a range from 38 ms before through 5 ms after. Same-string line changes use a 20 ms nominal separation and broader bounds. These are annotation conventions. Compare release errors with early and late flags, and inspect the uncertain cases.

Only use the upper pitch proxy after the attack was established separately. Require two harmonic estimates to agree in overlap, mask unclear late lines, and use the isolated upper after a clear bass stop. On bends cross-check the second partial with the fundamental. Reject disagreements over 21 cents. A masked point contributes neither a pitch hit nor a pitch error. Keep misses, incorrect starts and incomplete holds visible independently.

**One paired comparison.** Complete each take in a fresh isolated process at native 48 kHz, blocks of 64. Order v0.1, MIDI Guitar 3, P6, P6, MIDI Guitar 3, v0.1. A receipt claims a specific take and repetition before reading it. Resume may skip a claimed attempt but cannot replay it. Complete the audit with `verify`. Use only the first pass of each arm for the paired differences. Keep the repeat for stability. Primary upper-entry and joint counts cover N03–N05 only. The joint condition includes separate channels retained through overlap, bass still within 50 cents, an on-time upper and no same-pitch extra during overlap. It does not require a 30 ms bass entry. Read the bass deadline and upper tuning separately. A late or absent bass can otherwise be hidden. The paired bootstrap resamples three takes with equal weight, so the interval is descriptive and has extremely limited support.
