# 30 · Phase 6 verification on Windows

[Play and roll back](28-phase6-prototype.md) · [Work log](24-prototype-worklog.md) · [Comparison rules](02-benchmark.md) · [Earlier route](18-v0.1-evidence.md)

**24 December 2026, private prototype.** The measurements below separate core evidence, plugin delivery, host work and the synth. A timing bound in one section cannot stand in for the others. No blind listening or human playing is claimed.

## Build and controls

* `native/build-p6.ps1` sets `PME_PHASE6=ON` in a separate CMake build. Version 0.2.0, product PitchtoMidiEngine P6, class words `1376AAEB 26DE4979 9BE45240 E4D9572E`, state `504d4502`. Default Ensemble, optional Joint. The legacy target remains 0.1.0, class `533F163D DEEA4F17 A23FC378 EC2DF28F`, state `504d4501`. The installed v0.1 comparison module remained at SHA-256 `088934658475dc3d71db580f6d269e1d64a53933f90f615de1b7379b18caff5d`. The legacy build passed its own host test.
* `native/package-p6.ps1` passed both P6 CTest targets, reran the boundary host on the unpacked bundle and passed pluginval 2.0.0-beta3 strictness 10, seed `0x504d45`, headless, at the two rates and four block sizes. Tested the allocation check. Pluginval skipped the larger-than-prepared test for this format. The separate host exercised the Win32 editor and the extended setup probe. The [documented dependencies and hashes](18-v0.1-evidence.md) remain local. The plugin uses the existing VST3 interfaces and linked compiler runtime. No new third-party instrument, model or preset is bundled. The archive allowlist is one x64 module and four source-toolchain notices. Two independent build directories reproduced both [checksums](28-phase6-prototype.md#rebuild-locally). The stage install matched and a second attempt refused to overwrite the first.
* [Host checks](../native/host-test.cpp) include mono and stereo, dry equality at every sample, capture wrap and overflow, hidden editor actions and delivery. The [separate controls host](../native/phase6-test.cpp) covered all parameter values saved and restored in a new instance, corrupt and old state rejection, sample offset automation, zero-length flush, malformed queues, full-rate dry changes, in-place buffers, NaN and infinity, silence flags and bypass. At 44.1 and 48 kHz it interrupted two active members at offsets 0/1/64/127 on encoding, tracker or bypass change. Stop, seek in either direction, suspend/reactivate, state restore, simultaneous Panic and Test, missing bus and partial event-list refusal all released both voices after the sink accepted events again. No stale On on restart.
* Parameter delivery and event emission are bounded. Six lanes accept at most one ordered point per parameter per sample. Invalid order ends that lane for the block. Controls use lock-free atomics. A fixed 64-message pending batch carries an edge decision to the next callback. The detector works on mono or the average of two inputs before gain switching. Dry Pass preserves each channel. Mute and plugin bypass move the dry level at a 5 ms slew. The host's own bypass or a closed bus may prevent all callbacks. No plugin can force an Off through that condition. Rejected notes force cleanup, rejected bends are counted, so loss of pitch messages can leave audible straight or stale pitch. Inspect the counter and the receiver.
* The engine and rolling capture allocate their working space before processing. There is no inference worker, file read, disk write or mutex in the audio path. The pre-switch capture retains the most recent eight seconds and 32,768 event records, tracks overflow, and freezes before editor-side file writing. Trace files and host timing buffers in these tests are separate. The validator exercises a subset of possible inputs. Source review is separate from observed allocation checks.

## Long holds, noise, gain and range

[hold-test.cpp](../native/hold-test.cpp) injects scalar test signals directly. A 5 ms grid starts 100 ms after each attack. Bind to the first correct ID, check the sounding pitch within ±50 cents and keep actual mutes. Source time excludes a destination block, OS and synth. Each rate has the following trials.

| Bank | 48 kHz | 44.1 kHz | Test |
| --- | ---: | ---: | --- |
| Constant, drift, changing colour, swell, combined | 15/15 | 15/15 | 300 s each on C2, G3 and E4, then mute and re-entry |
| Independent partial phase drift | 4/4 | 4/4 | 300 s each, C2, C3, G3 and E4 |
| Two independent sounding IDs | 16/16 | 16/16 | 300 s overlap, C2+C3 and C2+G3, two mute orders, four signal conditions |
| Noise or 1 ms bursts | 2/2 | 2/2 | 5 s, no starts, successful subsequent attack |
| Range and upward motion | 24/24 | 24/24 | Six opens and keys 84, 89, 91, 93, 95 and 96. Stationary and three semitones up then back |
| Separate level × sensitivity | 21/36 | 21/36 | Keys 36, 64 and 91, four input gains and three thresholds |

The solo banks each had one correct attack, one release and successful re-entry per case. All 2,279,240 steady solo grid points retained the correct ID and pitch. Across the first bank the worst case p95 absolute error was 9.63/9.69 cents at 48/44.1 kHz, with maximum release delays 24.0/28.0 ms. The independent phase bank had worst p95 6.12/6.15 cents. The upper test of C7 (96, 2093.00 Hz) rising to E♭7 (99, 2489.02 Hz) gave p95 14.48/14.58 cents. Bend continuation above the admission limit does not establish reliable fresh attacks at 99.

In the pair bank the upper entered 250 ms after C2. The gain coefficients were 0.073 and 0.019. One note was muted after the overlap and the other about 333 ms later. All 3,842,464 steady grid points retained both intended identities where sounding. Four low-note points at 48 kHz and six at 44.1 kHz exceeded 50 cents, all ten on dispersed C2+G3. Bass delays after mute were +24.0 to +38.0 ms. Upper delays were +24.0 to +46.0 ms. The [initial choice cut four cases](26-fixed-tracker.md#late-cuts-on-long-octave-pairs). These are long finite deterministic runs, with no age-triggered maximum duration in the algorithm. They do not prove indefinite real-string sustain.

At −12 dB only the 0.032 gain coefficient worked. At 0 dB, 0.032 and 0.008 worked. At +12 dB all four including 0.003 and 0.001 worked. This pattern repeated at all three pitches and both rates. The coefficients scale a multiharmonic fixture and are not dBFS readings. The quiet failures were missed entries. More sensitivity costs real noise triggers on the [recorded sweep](26-fixed-tracker.md#contradictions-worth-retaining).

## Schedules and prefixes

`node native/phase6-grid.mjs p6-grid` tested the exact x64 module on a two-voice moving upper and five alternative continuations. At each rate vary the onset after cold start and after at least a second of preroll. Use fixed widths 32, 64, 128, 256 with starts at 0, 1, half and last sample of a block. Also test a cycle of 32/128/64/256/48/96/192 and a reshuffle each cycle with seed `0x504d4506`, at and one sample either side of every boundary. Include the partial final block.

* 146 cases per rate, three renders apiece. All 876 plugin renders had the same ordered events for corresponding inputs in Mute, Pass and a toggled in-place run with diagnostic capture. Exact equality includes IDs and bends across these plugin variants. Repeated inputs across schedules agreed. Compared against the direct engine at inclusive observation + 1 sample with IDs relabelled by first appearance. No prefix difference through the final shared input sample, no invalid member use, swaps, unclosed voices or loss of the trailing block.
* At the end-of-input-block clock, 321/328 and 301/328 were timely by 30 ms at 48 and 44.1 kHz. All 656 attacks matched at 80 ms without extras, early or late releases. Fixed 256 delivered 27/32 and 21/32 by 30 ms. The other fixed sizes each delivered all 32 per rate by 30 ms. The repeated variable cycle gave 98/100 and 94/100, reshuffled gave 100/100 and 90/100. Worst per-case p95 pitch error was 29.89 cents or less. Repeated offsets are robustness checks on shared fixtures.

## Direct Surge XT 1.3.4 receiver

The [receiver host](../native/receiver.cpp) loads the installed VST3 at SHA-256 `49794ad99d899a869b97416024283d74baf2c517bac15db0fde511bc99624e20`. No interface, MIDI port or Live scheduling. It uses Surge's own VST3 MIDI mapping, one RPN controller per block and one parameter queue per mapped controller. No preset write. The scripted test at 44.1 and 48 kHz and 32/64/128/256 samples compared 12 stable spectral peaks per render under four conditions.

| Route | Within ±5 cents and above −65 dB | Largest absolute error |
| --- | ---: | ---: |
| Channel bends, spaced RPN | 96/96 | 0.30 cents or less |
| Drop bends | 64/96 | 200.1 cents |
| Note expression | 64/96 | 200.1 cents |
| Group setup in one block | 56/96 | 203.3 cents |

At 48 kHz / 128, the simultaneous bend plateau measured 246.90 and 369.95 Hz, then 246.90 and 440.00 Hz on reuse. The three Ons and Offs, 126 bends and 47 CCs all mapped. Surge advertised zero tuning types on channel 2. Every route decayed to less than 0.0001 peak by the tail window. Keep channel bends. A plateau result cannot rule out a transient bend glitch.

[Recorded-input test](../bench/phase6_surge.py) sends the setup prefix alone, cancels the script via a seek, passes the unmodified DI or a 44.1 kHz offline derivative through P6, and pads two seconds of silence for cleanup. Conversion uses a centred 97-tap Hann-windowed sinc at 147/160 with 147 fractional phases. A tested impulse moved 0.0125 samples relative to its ideal fractional position. This offline preparation is outside the detector and the primary comparison. Checked the exact event stream at the receiver against direct replay, member mapping, RPN, returned sound and final silence.

* 22 renders, 965 On/Off pairs, no mapping loss. P05 and P02 ran at all eight combinations, P01/P03/P04 at 64 samples at both rates. The latter three have sound/activity and cleanup checks only. P04 produced 100 starts at 48 kHz and 101 on the derived signal. A sample-rate change can change detection.
* P05 passed 416/416 stationary checks from 600 ms into each hold, with a maximum measured discrepancy of 1.02 cents against the sender. P02 passed 192/192 checks 400 ms after each last chord attack, maximum 2.00 cents. Two late C3 starts on original P02 still count against attack accuracy. Overlapping harmonics can reinforce a spectral line, so a peak alone cannot identify a voice. Sender status is required too.
* First crossing of −65 dBFS followed the first delivered note by 0.48–4.35 ms across these renders. Last crossing followed the last Off by 24.65–26.79 ms. The last 250 ms were quiet. These are startup-patch observations once events arrive in a direct synth. No inference of round-trip playing delay.

## Whole-file dry and event parity

[Parity test](../bench/phase6_parity.py) at 48 kHz used all 42,169,088 source frames from nine development files. The engine reference stamps decisions at inclusive observation + 1. Compare the requested VST3 offset, ordered On, Off and bend values, channels, non-bend IDs and velocities. Reject tuning or control messages outside the chosen encoding.

* `WholeHost` exercised the P6 wrapper in Ensemble and Joint on both deterministic variable schedules. The in-place branch toggled the dry level and operated the capture ring. The other branch checked Pass. The 361,747 and 361,756 unpaced calls per tracker returned exactly the reference events. No overrun in this individual unpaced run. It does not clear the paced budget.
* `PacedParity` compared the same reference to the two complete paced passes of installed v0.1 and two of the validated P6 module. All 168,307 Joint events and all 80,764 Ensemble events per pass agreed exactly on the common fields. Each pair of passes was byte-identical within each plugin. The P6 passes had 7 and 2 over-budget process calls, 450 and 462 slips including host wake-up across 658,892 callbacks apiece. These are desktop timing misses. The host has no physical device from which to observe a dropout.
* In the earlier unpaced observer smoke run at 48 kHz, all nine schedule/trace/capture combinations produced 360 Ons, 360 Offs and 32,596 bends with the same wire checksum across 120 s. Elapsed loop time ranged from 3.89 to 4.37 s. These are throughput observations only.

## Live 11 Intro, internal MIDI and post-Surge audio

The [isolated templates](../native/p6_live.py) preserve the v0.1 track layout and the original Surge XT VST3 device. The player Set keeps input 2 with no recorder armed. [Paired test copies](../native/p6_recorders.py) have no interface input. They tap the DI device's MIDI on track 3 with No Output and the synth's Post Mixer on track 4 with monitoring Off. The Master reads −inf. Live saves that fader endpoint as 0.0003162277571. Original Set and previous probe hashes were checked separately. Saved only the new diagnostic copies.

Live initially reported audio disabled. At test time its Audio Preferences showed the existing FlexASIO at 48 kHz and 480 samples, input 30.0 ms, output 44.7 ms, compensation 0.00 ms. Live's reported **74.7 ms I/O** is already longer than the 30 ms attack target. The following paths start inside Live. Neither the interface nor the player's physical input is included. No change to the driver, audio permissions or system volume for these tests.

* **Probe.** The editor showed version 0.2.0, 48 kHz, Ensemble, +0 dB, 16 ms, Mute and Channel bends. Test MPE sent 179, rejected 0 and finished with empty tiles. The [saved arrangement reader](../bench/phase6_live_midi.py) used the active arrangement clips, excluding duplicate take lanes. Keys 60, 64, 69 arrived at relative 0, 200 and 1,200 ms with lengths 1,800, 1,000 and 800 ms. Each velocity was 96. Signed 14-bit pitch values on the lower went 0 → −171 → 0. The upper went 0 → +341 and the reused voice stayed at 0.
* **Sound.** The [waveform check](../bench/phase6_live_sound.py) measured 12/12 target peaks within ±5 cents and above −65 dBFS. Worst absolute error 0.196 cents. At 1.1 s the two peaks were 246.91 and 369.95 Hz. At 1.3 s they were 246.91 and 440.00 Hz. Stereo PCM24 maximum 0.370, no rail, above-threshold span 2,025.7 ms, final 250 ms zero. This tests the configured route and its member ranges.
* **Short concurrent stress check.** While Live processed recorded DI, a separate instance processed the deterministic six-voice load at 48 kHz / 64. No shared callback or audio driver. Over 90 s after 30 s warm-up, 67,500 calls took 55.3 / 252.7 / 383.4 / 981.8 µs at median / p95 / p99 / maximum, 6.00% duty. Zero process overruns, 24 overdue when charging wake-up, up to 2.71 ms late. Seven more wake-up slips during warm-up. Peak working set increase 5.21 MiB. No observed growth of committed private memory after warm-up. Output checksum `cae6176b5d19f86d`. This is host contention evidence, with no measure of a missed audio deadline inside Live.

### Recorded DI inside Live

The test ran continuously from 1.1.1 with no input from the interface and no tracking resets between clips. At 120 bpm the start times in seconds were 2 for P05, 70 for P02, 126 for P01, 178 for P03 and 232 for P04. No warping, transposition or clip fades. The final sender read **26,666 sent, zero rejected**, with all six channel tiles empty. Live recorded 400 notes on the MIDI tap and 13,434,880 stereo PCM24 frames after Surge. Peak 0.813 without clipping. The final 250 ms of every region were zero.

| Source | Recorded Ons | Matched by 30 / 50 / 80 ms | Extras | Early / late Off | Bound in tune | Envelope r |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P05 | 3 | 1 / 1 / 3 | 0 | 0 / 0 | 99.7% | .9944 |
| P02 | 23 | 8 / 18 / 20 | 3 | 1 / 0 | 76.9% | .9962 |
| P01 | 101 | 86 / 90 / 91 | 10 | 3 / 4 | 87.5% | .9829 |
| P03 | 172 | 136 / 165 / 165 | 7 | 5 / 16 | 85.1% | .9978 |
| P04 | 101 | 83 / 89 / 89 | 12 | 1 / 14 | 91.1% | .9912 |

**Different clock here.** The counts use the [reconstructed sender](../bench/phase6_live_replay.py) at the exact offsets in the saved MIDI, rounded to the nearest sample. This is a requested event clock inside Live. Use the separate [scheduled results](29-paired-results.md) for the one-plugin comparison. Envelope r is correlation of non-overlapping 5 ms log RMS windows with the isolated 48 kHz / 64 synth render, excluding 500 ms at each end, without alignment adjustment. The earliest sound differed by −0.52 to +5.69 ms. Similar envelopes cannot establish the voicing.

**Reconciliation.** Running the same five files separately from reset had given 401 starts. Only 385 of those paired at the same key within 40 ms of the 400 recorded starts. All 400 Live Ons fell 32 samples into a 96-sample analysis interval and 396 Offs fell at residue 128 modulo 192. Replayed the full same-level 279 s arrangement unpaced with the same x64 VST3 at 128 samples per callback. A zero prefix yielded 27,253 events and 401 starts. Prepending **64** silent samples put the analysis clock at the observed phase. Subtracted only that known prefix from the output timeline. All **400/400** keys, initial bend words, velocities, On and Off sample positions and the 26,666-event total matched. A 256-sample prefix reproduced the same event stream. No correction of delivery times based on annotation.

The absolute origin of the running engine inside Live is inferred. This identifies an equivalent clock and the cause of the discrepancy. It does not recover the DAW's actual block sequence. Live stored 24,514 per-note pitch points against 25,466 initial and subsequent values in the reconstructed sender. No claim of point-for-point equivalence of the entire pitch stream, physical string identity or MIDI clip playback. The recorded pitch points are keyed by Live note ID. P6 emits note velocity and member bends, with no pressure automation.

**A clear broken chord.** At 21.851 s into P02, the third gesture started C3 but dropped it 100 ms later, about 6.24 s before the annotated mute. A spurious C2 began at 21.897 s and continued to 28.519 s. There was no G3 or E4 On. B4 was present. At the 400 ms check after the last intended entry the 131.26, 196.89 and 328.15 Hz peaks were harmonics 2, 3 and 5 of the low pitch. They passed the spectral tolerance despite the missing voices. Thus all 24 target peak checks passed across six chords while **only five** had the intended four voices by that late check. Only three met the stricter 80 ms group rule in this run. The same input at zero prefix had all four members on the third gesture. Keep this failure as a regression example. The 52 P05 pitch checks also passed, corroborated there by three uninterrupted recorded notes. P05 signed Off errors relative to the point labels were +56.7, +84.7 and +53.7 ms.

**Recall and interruption.** Reopened the saved probe in Live. The editor restored the settings with no sounding tiles. After saving the view again, the probe notes, times, velocities and independent pitch changes still passed. Live had removed a redundant initial zero point from each of two pitch lanes. In the separate DI Check, Live's Surge meter showed output during the first P05 hold, dropped to silence on Stop and sounded again on restart. A second mid-hold stop returned the meter to silence again. This last observation concerns the meters only. The plugin boundary test separately verifies actual release messages. No physical input, speaker recording, listening verdict or measurement of interface dropouts. Live was closed with the test material preserved.

## Explaining the broken Cmaj7

An [offline instrumented replay](../bench/phase6_roll.py) used the unmodified P02 development source at the three tested alignments, mode 13 and a 128-sample wrapper. Require exact agreement of the complete On, Off and bend stream with the uninstrumented plugin before using the diagnostic explanations. All 7,396 events at zero prefix and 7,193 at each other prefix matched, including non-bend IDs, requested offsets and velocities. The table gives requested seconds from P02 file start after removing only the known leading silence. The reason names are recorded inside [the voice owner](../native/poly.hpp).

| Event | Original placement | Plus 64 or 256 silent samples |
| --- | --- | --- |
| First C3 | 21.8520 period estimate | 21.8507 period estimate |
| Next On | 21.8960 G3, partial fit | 21.8967 C2, waveform pair |
| Next change | 21.9400 E4, partial fit | 21.9507 C3 Off, damping |
| B4 | 21.9920 partial fit | 21.9947 partial fit |

The partial fit at zero prefix correctly added G3. With the 64-sample prefix the waveform model inferred a new low C while C3 was sounding. When C3 was dropped its estimated level was 0.0660 and the mix level was 0.2034, both far above the nominal 0.002 opening threshold. The “damping” reason is a model decision, not an observed string mute. These data locate the initial wrong decision before routing. They give no evidence that the sensitivity knob can repair this failure. The additional [alignment screen](../bench/phase6_alignment.py) checks how often it is reproduced. All of these are diagnostics on the same development file. No tuning after the freeze.

Open `bench-out/p6-chord/index.html` to compare the synchronized 21.720–28.800 s excerpts. [The builder](../bench/phase6_chord.py) checks the original files, the exact direct and recorded note sets and the four near-target spectral peaks before cropping. It applies a single gain to all three, with the same 3 ms crop fades. This is an **identified** failure example. Complete blind ratings first.

## Listening material

[Offline renderer](../native/phase6-listen.cpp) and [preparation](../bench/phase6_listen.py) use only the already scheduled first passes of the five P performances. The tests cover multi-F0 events through an actual external synth plugin on this computer, without an audio device. No new detector replay for the listener pack. No changes to the saved presets or the original projects. Private output in `bench-out/p6-hearing`.

* A separate fresh Surge XT instance per whole file, device and sound. Eight members with ±48 on 2–9 and ±2 on the manager. Replace startup controllers with the same 59 spaced setup CCs on all three arms. Retain every scheduled On, Off, pitch bend and mapped pressure event at its recorded time. All 27,672 MG3 pressure messages per sound mapped. The project devices send no pressure. This comparison includes any response of the synth to that difference. An open event at the cut has no fabricated Off.
* The short envelope uses the startup sound. In the pad condition the host sets only scene A amplitude attack and release, checking the receiver's parameter names and reported times of 114.6 and 353.6 ms. The deliveries matched in both renders of every performance and device. On P6's three P05 notes the final crossing above −65 dBFS occurred 24.9–26.8 ms after Off on the short sound and 300.6–303.3 ms on the pad. The raw startup synth renders differed across fresh instances. The hidden repeat is a byte-for-byte copy of one render.
* Six passages, each once per envelope, alternating which envelope comes first. Randomization seeds 402624 and 402979. Each tracker appears twice at each letter position per envelope. The duplicated tracker changes between envelopes on every passage. Cut at the same source samples for every arm. Use one gain for each tracker and envelope over the whole pack, matching the 75th percentile of 40 ms RMS above −50 dBFS to 0.030265. One gain for DI. Peak at most 0.24001 before PCM16 quantization. No intra-clip gain correction, sample shifts or dynamic compression. This matches a level proxy. Equal perceived loudness remains unverified.
* `node bench/phase6-check-listen.mjs` checked 12 trials, 60 whole WAV files, exact repeats and labels, per-track gain ceiling, exclusive playback logic, navigation and anonymous note capture. No autoplay, network requests or automatic rating storage. These are structural and signal checks. Human ratings, listening repeatability and playability are outstanding.

## Static storage and stack

`python native/p6_storage.py StackStudy` asked the pinned Release compiler for record layouts and per-function stack usage in a separate output directory. The plugin and engine x64 COFF object bytes matched their CMake originals after excluding only the four-byte COFF timestamp. [Reproduction](../native/p6_storage.py).

The plugin object is 2,848,584 bytes, including the 2,846,792-byte optional capture and 1,288-byte pending batch. The separate engine core is 2,033,072 bytes, including the 502,408-byte multi-F0 voice model. Together these two objects use **4.66 MiB** before allocator, code, stack, GUI and host costs. The six-lane automation reader occupies 200 bytes. None of the 124 plugin and 66 engine functions had a dynamic-size frame in the compiler report. The process and block frames were 152 and 664 bytes. The core push was 1,496 bytes, multi-F0 step 504 and cluster resolution 1,848. The largest single engine frame was 9,576 bytes in the legacy simultaneous-chord code. These are individual static sizes. Dynamic peak stack use through nested calls, runtime functions, operating system and host is not measured. Compare with the separate incremental resident process test.

## Sensitivity to attack placement

The [alignment screen](../bench/phase6_alignment.py) moved each whole development take by leading silence only. Same x64 DLL, default Ensemble and DI Pass, unpaced isolated host, 48 kHz, fixed 128-sample blocks. Remove exactly the prefix and use requested VST3 offsets. This separates analysis placement from OS scheduling. The primary comparison in [29](29-paired-results.md) charges block availability. No change to its scores, settings or references.

For P02 and P05 the prefix covered **every integer from 0 to 383 samples**, or one full 8 ms interval. For P01, P03 and P04 it stepped by eight samples across that interval. These 912 shifts come from **five** performances. Frequencies over positions cannot predict the chance of failure on a new take. Values are minimum / median / maximum counts across placements, using the frozen matching window. Each column varies independently.

| Take | Attacks | Positions | By 30 ms | By 50 ms | By 80 ms | Extras | Merged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P01 | 95 | 48 | 83 / 85 / 87 | 87 / 89 / 90 | 88 / 90 / 91 | 8 / 10 / 14 | 0 / 1 / 3 |
| P02 | 24 | 384 | 4 / 7 / 9 | 16 / 20 / 20 | 18 / 22 / 22 | 2 / 2 / 5 | 0 / 0 / 0 |
| P03 | 182 | 48 | 125 / 132 / 139 | 162 / 167 / 172 | 162 / 167 / 172 | 4 / 7 / 13 | 6 / 8 / 12 |
| P04 | 90 | 48 | 79 / 81 / 84 | 87 / 90 / 90 | 87 / 90 / 90 | 7 / 11 / 15 | 0 / 0 / 0 |
| P05 | 3 | 384 | 1 / 1 / 1 | 1 / 2 / 2 | 3 / 3 / 3 | 0 / 0 / 0 | 0 / 0 / 0 |

**Sustainer.** All 1,152 note placements had just one correct sounding ID within 50 cents of the reference initial pitch from 100 ms after the attack through 20 ms before the earliest labelled end. Requested On times in file order were +70.94 to +77.98, +45.85 to +51.83 and +12.46 to +14.52 ms. Off errors relative to the point estimates were +53.79 to +57.77, +84.17 to +88.15 and +53.50 to +57.48 ms. Reliable holding coexists with attack and damping delay.

**Cmaj7.** The strict 80 ms test passed on 384 / 0 / 324 / 0 / 358 / 356 positions in performance order. A separate check 400 ms after each group's last attack requires four sounding pitches, each within 50 cents of 48, 55, 64 and 71, without an extra. It ignores onset deadlines and earlier IDs. Counts then were 384 / 384 / 324 / 384 / 257 / 384. Just 197 positions had all six late voicings right.

* On roll 1 the 60 failures at 400 ms left C2 and B4. Prefixes 58–71 and 75 modulo 96 reproduce it. Two members matched at onset. Use position 64 against 0 for [the first wrong decision](#explaining-the-broken-cmaj7).
* On stack 1, 14 positions left C3 alone and 12 left silence at that checkpoint. A further **101** passed the strict group test at 80 ms but pulled B4 down to MIDI 69.7227 by 400 ms, about 128 cents below key 71. The B4 Off followed 1.141–1.142 s after the intended attack, even though its lower end estimate is 2.700 s. See positions 96 and 122 for a neighbouring failure and control.
* As a cross-check at +400 ms on stack 1, the original mixed DI peaked at 492.5 Hz near B4. The peak was about 36 dB above the bin nearest the delivered pitch. Used a centered 200 ms Hann window, 96,000-point transform, strongest bin at 450–515 Hz. This offline inspection supports the label. It cannot identify an isolated string.

The same three test positions on P05 and P02 reproduced the short screen exactly, including full compressed event files and scores. All 912 retained event and diagnostic log hashes checked against the records in `bench-out/p6/AlignFull`. Keep sample placement as a separate test from varying host block boundaries with a fixed waveform start.

## What changes on another computer

The Live driver and the isolated comparison have separate clocks. The replay host read identical mono samples from a file. No hardware buffer, ADC, DAC or FlexASIO setting entered the replay. A different interface gain, filtering, pickup response, sample rate or attack placement changes what reaches the detector. A faster CPU by itself has no new pitch evidence. The single synchronous plugin instance runs on the host audio thread. Extra cores may help the rest of the project. Driver behaviour, competing work and time available on that thread matter for small buffers.

**Measured on this laptop.** Checked Note On sequence numbers before and after scheduling on the nine development takes, including unmatched starts. Counted how many missed the first full 64-sample boundary strictly after the input block end. On the first passes there were **zero** out of 448 P6, 444 Joint and 1,269 MG3 starts. On repeat just one P6 start was a block later, on P03, delivered after 37.5 ms. The other two devices repeated with none. An occasional late callback on silence or a bend can still matter. This check is specific to note starts. In the first pass a faster CPU with the same scheduling rule would have recovered none of the 19 P6 attacks lost from the 30 ms count between block end and scheduled delivery.

**Derived scheduling effect.** `python -B bench/phase6_buffer.py` uses [saved development reports](../bench/phase6_buffer.py). Keep all requested offsets, initial pitches and associations with sender rows. For each width collect the full block containing the requested sample, then allow positive processing time short enough to reach the next output boundary. Run the original one-to-one onset matcher afresh at each width, scoring over all 433 intended attacks. The requested and 64-sample checks reproduce all seven original deadlines on every file for the two transparent trackers. Each cell below counts correct notes by 30 / 50 / 80 ms. The other widths are estimates under that rule, without additional latency for the interface, Live or synth. No extrapolation to opaque MG3 timing at other widths.

| 48 kHz block | One interval | P6 Ensemble | v0.1 Joint |
| --- | ---: | ---: | ---: |
| 32 | 0.667 ms | 297 / 386 / 412 | 193 / 219 / 237 |
| 64 | 1.333 ms | 278 / 384 / 412 | 192 / 219 / 237 |
| 128 | 2.667 ms | 243 / 382 / 412 | 188 / 217 / 236 |
| 256 | 5.333 ms | 156 / 367 / 410 | 169 / 212 / 235 |

On these recordings P6 has many attacks near the 30 ms line. The change in that count can be large for a small difference in time. Using 32 instead of 64 moves each delivery by at most 64 samples in this model. This does not establish a perceptual threshold. The [alignment failures](#sensitivity-to-attack-placement) persist as a separate problem.

**Recheck on the target computer.** With the same private Windows build and fixtures available, a single-width run of `python bench/phase6_cost.py p6-target-64 --rates 48000 --widths 64` takes about 15½ minutes. Use a fresh name for another width and check the fixture, module and host hashes before comparing. Verify event totals and checksum first, then compare actual processing times, late callbacks and peak memory. This run needs no audio interface, real DI files or vendor state. For physical response follow the [player check](28-phase6-prototype.md#moving-to-the-intended-faster-rig) under normal session load. No performance on the future computer has been measured.

## Paced timing at the player pause

**24 December 2026, 07:35 UTC.** Nine of 36 dedicated conditions completed. The player requested a pause for a restart and play test. The common three-plugin load has not started. The completed note comparison is separate. This is a partial timing result for the Surface laptop, Windows 11 build 26200, AMD Ryzen 7 Microsoft Surface Edition, 16 logical processors on AC. The [isolated host](../native/callback-test.cpp) repeated the same [30 s test signal](../native/phase6-load.mjs) after a 30 s warm-up for three 300 s periods per condition. No audio device. One plugin at a time on a shared desktop. The host logged each call in memory and saved the data after processing. Capture means the plugin's separate rolling recorder. Each rate and width also had a third pass with capture off and no per-call log.

| Rate / samples | Capture | Steady calls | Median / p95 / p99 / peak µs | p99 of period | Process over | Late incl. wake | Worst late ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 48 kHz / 64 | Off | 675,000 | 60.2 / 253.9 / 398.5 / 697.0 | 29.89% | 0 | 250 | 2.78 |
| 48 kHz / 64 | On | 675,000 | 60.3 / 253.0 / 397.2 / 778.2 | 29.79% | 0 | 293 | 2.79 |
| 44.1 kHz / 64 | Off | 620,157 | 63.4 / 244.2 / 377.0 / 1325.7 | 25.98% | 0 | 283 | 2.97 |
| 44.1 kHz / 64 | On | 620,157 | 64.0 / 241.9 / 374.6 / 1797.5 | 25.81% | 1 | 244 | 2.82 |
| 48 kHz / 32 | Off | 1,350,000 | 2.9 / 149.3 / 242.6 / 642.3 | 36.39% | 0 | 10,178 | 4.43 |
| 48 kHz / 32 | On | 1,350,000 | 2.9 / 152.3 / 244.6 / 783.9 | 36.69% | 6 | 10,650 | 4.80 |

Across 5,290,314 logged steady calls, seven process overruns and 21,898 late including wake. The 176,344 warm-up calls added one and 765 respectively. No deadline violations on shortened final blocks during the steady periods. The longest consecutive series including wake was eight calls at 32 samples, three at 64. Every steady p99 was under half a period. **The zero-miss criterion failed.** The timing host cannot count physical dropouts. The six measured overruns at 32 were isolated and occurred with capture active. Single runs cannot establish a cause.

The three passes without per-call logs averaged 82.36, 81.92 and 31.68 µs in table order by setting. Corresponding ordinary logged means were 81.51, 83.05 and 31.39 µs. The host thread including polling, verification and pacing used 9.91–20.99% of one logical core over the measured periods. Peak resident increase above the prepared host was 5.21–7.94 MiB. After warm-up, private bytes rose at most 64 KiB and ended unchanged in all nine runs. Queue peak was 12 events out of 1,024. All runs returned 2,790 matched On/Off pairs, at most six simultaneous voices and identical wire checksums within rate. 48 kHz gave 252,619 bends and `c38073cb199ecb7d`, 44.1 kHz gave 234,361 bends and `20fc87ff19bfb14e`. [Checkpoint and analysis commands](24-prototype-worklog.md).
