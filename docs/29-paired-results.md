# 29 · Delivery, holds and false starts

[Play P6](28-phase6-prototype.md) · [DI references](25-di-evaluation.md) · [Tracker decision](26-fixed-tracker.md) · [Plugin and route checks](30-phase6-verification.md)

## How to read the numbers

Use the first pass from each plugin for the estimates. Repeats test stability on the *same* 24 December Session B material. Development includes nine whole performances with 433 intended starts. The same-session reserve includes six different whole performances with 172 intended starts. The performances within each file are related. Keep the two sets separate.

* The reference is a [single DI review](25-di-evaluation.md). There is no independent listening panel or fresh date. The reference uses a pitch contour where supported. Gaps in the annotation are masked. Deadline rates include misses. The player did not assign velocity targets. Report sender velocities as data, with no accuracy claim about the player's intent.
* Each pass used one Windows x64 VST3 in a fresh isolated host for each untrimmed file. The same mono PCM24 original supplied both input channels at 48 kHz, with 64-sample callbacks and the original level. No lookahead credit, alignment adjustment, synth or device. Windows 11 build 26200, AMD Ryzen 7 Microsoft Surface Edition, 16 logical processors, Python 3.13.7 with NumPy 2.3.3. A shared desktop ran offline work during parts of the development captures.
* **P6** means the tested 0.2.0 Ensemble, +0 dB, 16 ms, Pass and channel bends. **Joint** is installed v0.1.0 at its default. **MG3** is installed MIDI Guitar 3 with the saved Expressive C2 patch, DAW MIDI and MPE. The state is private. Receiver interpretation uses ±48 semitones on members. [Pinned versions and order](../bench/phase6_final.py) are in the local audit.
* Charge through the next eligible 64-sample boundary at or after measured process completion. Each input callback starts at or after collection of its last sample. A separate lower bound uses the delivering input block end alone. The plugin's requested sample offset is a third clock for the two transparent senders. None measures round-trip playing latency.
* The [one-to-one scorer](../bench/phase6_score.py) requires the initial sounding pitch within 50 cents and an onset within the early reference bound through +80 ms. A later correction is a separate delivery. A clean match has no earlier unmatched start in that window. The 5–80 ms curves also require delivery before the upper release bound. Report matched delays with negatives floored to zero. An extra is any unmatched delivered On, including late entries. The active rate counts only extras while an intended note sounds, divided by the union of those intervals.
* **Presence** asks whether any channel has the right pitch on the 5 ms grid. **Bound in tune** requires the voice matched to the original attack to supply that pitch. A new On cannot fill a hole in the original ID. The opaque plugin may lack explicit note IDs, so pitch and lifetime use the same member from its original On until its Off. Conditional cents error excludes missing frames.
* Signed Off error uses the point label. Early and late counts apply margins of 20 and 50 ms outside the corresponding uncertainty bounds. Hanging means over 200 ms beyond the upper bound or a missing Off on an observed ending. File cuts stay censored. A ring or a late Off can survive to the file cut without proving the synth would stay stuck.
* [Analysis](../bench/phase6_report.py) stores paired deltas by take and resamples take means 10,000 times with seed 846612. Intervals are descriptive. None justifies a population or tail-latency claim.

## Calibration and comparability

At the input block clock the nine development operating points for P6 spanned 1.90–3.23 extras per active minute. Joint, Selective and offline Relative each spanned 10.83–19.01 on the same material. No P6 point was within 0.25/min of a legacy point. Only P6 at −12 dB was under 2/min. None met the primary 1/min ceiling or 0.5/min. [Sweep and trade-off](26-fixed-tracker.md#contradictions-worth-retaining). The sealed run keeps +0 dB. The MG3 patch represents one saved operating point. Exploratory tracker development involved many more choices than a balanced 12-setting search. The comparison describes these specific devices and settings. The matched-error and matched-compute gate remains inconclusive.

## Nine development takes

**Measured on 14.642 minutes, 10.523 active, 433 intended attacks and 156,369 usable 5 ms pitch checks.** The practical gain on these takes was keeping a voice through a long hold and finding more of the fast string skips. The costs include slower low notes and some very late releases. The three P01/P03/P04 files contribute 367 of the 433 attacks. A pooled deadline fraction gives them much more weight than three isolated sustainer notes.

| First pass, scheduled | P6 Ensemble | v0.1 Joint | MIDI Guitar 3 |
| --- | ---: | ---: | ---: |
| Correct by 5 / 10 / 15 / 20 / 30 / 50 / 80 ms | 1 / 1 / 31 / 61 / 278 / 384 / 412 | 5 / 5 / 39 / 118 / 192 / 219 / 237 | 16 / 24 / 28 / 30 / 189 / 318 / 369 |
| Clean by the same deadlines | 1 / 1 / 31 / 61 / 277 / 379 / 407 | 5 / 5 / 39 / 114 / 183 / 209 / 226 | 16 / 23 / 27 / 29 / 173 / 286 / 326 |
| By 30 ms, pooled / mean of nine percentages | 64.2% / 32.5% | 44.3% / 29.0% | 43.6% / 27.8% |
| Matched median / p95 delay, ms | 26.0 / 58.0 | 20.2 / 60.0 | 29.9 / 63.3 |
| Matches / misses / extras | 412 / 21 / 36 | 237 / 196 / 207 | 369 / 64 / 900 |
| Precision / recall / F1, % | 92.0 / 95.2 / 93.5 | 53.4 / 54.7 / 54.0 | 29.1 / 85.2 / 43.4 |
| Preceded by an extra / merged misses | 5 / 10 | 11 / 45 | 43 / 46 |
| Extras with octave / third harmonic / same-key relation | 6 / 1 / 5 | 43 / 0 / 29 | 21 / 4 / 159 |
| Extras per overall minute | 2.46 | 14.14 | 61.47 |
| Active extras / per active minute | 22 / 2.09 | 114 / 10.83 | 307 / 29.17 |
| Idle extras / per idle minute | 7 / 1.92 | 40 / 10.99 | 269 / 73.89 |
| Z01 noise extras / per noise minute | 7 / 14.63 | 53 / 110.80 | 324 / 677.35 |
| Presence / bound / bound in tune, % | 98.2 / 94.0 / 93.9 | 54.1 / 35.8 / 34.6 | 89.6 / 67.0 / 67.0 |
| Absolute pitch error on bound points, median / p95 cents | 1.71 / 9.92 | 2.70 / 23.43 | 2.29 / 9.29 |
| Matched velocity median / p95, number at 127 | 74 / 109, 5 | 80 / 118, 6 | 127 / 127, 341 |
| Early / late / hanging Off flags | 11 / 38 / 22 | 56 / 43 / 24 | 61 / 43 / 36 |
| Signed Off error, n, median / p95 ms | 410, +45.2 / +336.4 | 236, +12.0 / +343.3 | 367, +8.6 / +462.3 |
| All open voices at file cuts | 1 | 5 | 4 |

The tag counts overlap. An octave relation can be a wrong low subharmonic or a wrong high start. A duplicate or late entry can also share a pitch. The idle exposure was 3.641 minutes and the noise exposure only 28.70 seconds. Real pickup noise and finger motion are costly even when the detector correctly hears pitched energy. No matched-pair pitch crossings flagged as swaps. These diagnostics cannot track a physical string through ambiguous unisons.

**Sensitivity to scoring.** Reading each onset at its earlier then later bound while retaining the original associations gives 121–365 P6 starts by 30 ms, 165–227 Joint and 46–264 MG3. The point labels give 278, 192 and 189. Limiting the evaluation to 412 clear labels gives 275, 190 and 186. Reassigning at 50 ms with ±50 cents gives 384, 219 and 318. Reassigning at 80 ms with ±25 cents gives 404, 227 and 356. Ambiguity and the chosen deadline can change rankings.

**Sensitivity to clocks.** For P6 the 30 ms count fell from 307 at the requested offset to 297 at block end and 278 after measured completion. Joint went 195 → 194 → 192. MG3 went 213 at block end to 189 after completion, with 370 and 369 by 80 ms. Its reported latency was 64 samples and was not subtracted. The [development control audit](25-di-evaluation.md#paced-development-controls) includes the interruption test. All six passes delivered the same scheduled deadline counts as their respective repeats. The [host checks](30-phase6-verification.md#whole-file-dry-and-event-parity) compare the transparent streams byte for byte.

| Paired P6 difference, mean [descriptive 95% interval] | Against Joint | Against MG3 |
| --- | ---: | ---: |
| By 30 ms, percentage points | +3.5 [−4.5, +15.7] | +4.7 [−3.0, +15.2] |
| Clean by 30 ms, points | +4.9 [−2.2, +17.1] | +7.4 [−0.9, +17.9] |
| By 80 ms, points | +24.4 [+10.3, +41.4] | +9.0 [+0.7, +20.6] |
| Bound in tune, points | +54.7 [+37.5, +71.3] | +27.8 [+17.9, +40.7] |
| Active extras/min, equal-take | −14.24 [−22.67, −6.24] | −42.92 [−73.60, −14.60] |

### Individual performances

Each result is **30 ms / 80 ms / extras**, in counts. The last two columns subtract the other tracker's 30 ms fraction from P6, in percentage points. Use the raw counts to see how small the isolated samples are.

| Take | Intended | P6 | Joint | MG3 | Δ Joint | Δ MG3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P05 | 3 | 1 / 3 / 0 | 1 / 2 / 1 | 1 / 3 / 14 | 0 | 0 |
| P02 | 24 | 6 / 22 / 2 | 9 / 13 / 22 | 8 / 21 / 18 | −12.5 | −8.3 |
| P01 | 95 | 85 / 89 / 11 | 80 / 83 / 40 | 75 / 92 / 170 | +5.3 | +10.5 |
| P03 | 182 | 110 / 170 / 4 | 23 / 24 / 29 | 34 / 131 / 78 | +47.8 | +41.8 |
| P04 | 90 | 76 / 90 / 10 | 78 / 82 / 23 | 70 / 88 / 66 | −2.2 | +6.7 |
| N01 | 15 | 0 / 14 / 1 | 1 / 11 / 17 | 0 / 13 / 34 | −6.7 | 0 |
| N02 | 12 | 0 / 12 / 0 | 0 / 12 / 2 | 1 / 12 / 15 | 0 | −8.3 |
| N06 | 6 | 0 / 6 / 0 | 0 / 4 / 4 | 0 / 3 / 19 | 0 | 0 |
| Z01 | 6 | 0 / 6 / 8 | 0 / 6 / 69 | 0 / 6 / 486 | 0 | 0 |

### Different kinds of release

Each cell gives **measured Offs, early / late flags, signed median / p95 ms**. Missing attacks cannot earn release credit. Spans lacking a clear decay end have wider bounds. Inferred drops in overlapping runs are less certain than isolated damped notes. The two file cuts, N06 and Z01, have no signed release score. Each tracker cut one matched note early on those two files.

| Reference kind | Intended | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: | ---: |
| Mute or damped | 34 | 32, 0 / 6, +72 / +339 | 24, 16 / 3, −2040 / +165 | 31, 8 / 4, +21 / +303 |
| Natural, fade or unclear decay | 40 | 39, 2 / 9, +117 / +1243 | 30, 24 / 3, −4171 / +144 | 33, 8 / 8, +85 / +1862 |
| Re-pick | 129 | 119, 3 / 6, +28 / +334 | 21, 1 / 13, +323 / +996 | 82, 8 / 26, +35 / +1263 |
| Transition, slide or energy drop | 228 | 220, 5 / 17, +48 / +215 | 161, 14 / 24, +14 / +273 | 221, 36 / 5, +3 / +41 |

P6 substantially reduced premature cuts on natural tails. It can retain notes too long. An entered P03-181 lasted 3.49 s beyond its provisional endpoint, P03-025 3.33 s and P03-073 2.97 s. Check the overlap and playing style before interpreting the numerical Off error as a physical mute. P03 and P04 account for 17 of the 22 P6 hanging flags. Keep the distinction between a late musical release and a lost transport Off.

### P05 · Sustainer and damping

P6 produced exactly three voices, each on one member from attack through the observed mute. The 26 excluded 5 ms checks all precede delivery. Once entered, all 10,570 remaining reference points on those IDs were within 50 cents. Count from the early DI rise for comparison. The second time in the table measures from the later bright pluck, a separate diagnostic.

| Note | Scheduled / since bright pluck, ms | Correct on original ID / assessed | Absolute median / p95 cents | End fifth minus first fifth, cents | Off after mute, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| C3 (48) | 73.0 / 24.3 | 3,434 / 3,449 | 0.79 / 4.50 | −2.93 | 56.7 |
| G3 (55) | 49.0 / 23.5 | 3,930 / 3,938 | 0.36 / 3.53 | −2.76 | 88.7 |
| E4 (64) | 15.3 / 15.3 | 3,206 / 3,209 | 0.64 / 8.55 | −4.78 | 57.7 |

The Off errors are audible candidates, particularly G3. Passing the generous release flag threshold does not establish a prompt musical stop. Joint missed the C3 entry and ended G3 and E4 over 15 seconds early. MG3 had 99.76% pitch presence and 30.26% on the initial matches. The first two matched attacks lasted just long enough for two and one pitch checks. Later entries at 4.308 and 23.401 s supplied long C3 and G3 holds. Some of its 14 extras were already audible candidates during preparation. A listener can judge whether this is a significant break. The [long controls](30-phase6-verification.md) and [tracker ablations](26-fixed-tracker.md) test the separate roles of level and tracking.

### P02 · Six distinguishable four-note entries

The two rolls span 138 and 132 ms between bright attacks, 177 and 193 ms from first DI rise. All six settled voicings have C3, G3, E4 and B4. The two near-simultaneous entries span 5 and 7 ms by point labels. The recording does not establish nine complete voicings. Do not invent another three misses or assume which fingers struck the strings.

| In performance order | P6 matches / 4 | Joint | MG3 | P6 delay in key order 48, 55, 64, 71, ms |
| --- | ---: | ---: | ---: | --- |
| Arpeggio 1 | 4 | 3 | 4 | 64.7, 21.9, 36.7, 30.4 |
| Arpeggio 2 | 3 | 4 | 4 | late 104.0, 22.7, 35.7, 30.9 |
| Roll 1 | 4 | 2 | 4 | 64.7, 29.4, 37.2, 27.9 |
| Roll 2 | 3 | 3 | 4 | late 86.7, 21.9, 33.9, 29.7 |
| Stack 1 | 4 | 0 | 2 | 43.7, 38.7, 50.7, 50.7 |
| Stack 2 | 4 | 1 | 3 | 34.7, 33.7, 37.7, 44.7 |

Each late C3 counts as a miss and an extra. Both arrived within 26 ms of the brighter pluck. The P6 correct pitch was present on **any** channel on 99.38% of the grid, on **the initial matched ID** on 90.63%. Joint reached 18.42% / 15.91%, MG3 84.90% / 69.12%. Require each entry by its own deadline, exactly the correct IDs in tune after the final attack and no extra start from the first entry through that check. At 30, 50 and 80 ms after the final attack P6 passed 0, 1 and 4 of 6 groups. Joint and MG3 each passed zero at all three. In particular, four separate MG3 onset matches on an arpeggio need not form a lasting chord.

**Host exception.** These are isolated starts with the original file boundaries. [The Live replay](30-phase6-verification.md) lost most of roll 1. Listen to the private comparison at `bench-out/p6-chord/index.html` after any blind ratings. It compares the same gesture in the DI, the isolated route and the recorded Live output. Use the recorded note list to check for the spurious C2. Its harmonics can sound at the expected frequencies even when the intended chord is absent. In a [development diagnostic](30-phase6-verification.md#sensitivity-to-attack-placement) the same mistake occurred at 60 of 384 sample placements. On stack 1, another 101 placements passed at 80 ms and bent the high B far below pitch by 400 ms. These are repeated placements of one take, outside the paired score.

### P01, P03, P04 · Fast passages and gaps

Each cell shows **30 ms / 80 ms / extras inside the passage**. Passage bounds extend from the first lower attack bound to the final upper release bound. The numbers exclude extras between passages. Use the whole-file table above for all extras, including preparation. The data come from [the passage analyser](../bench/phase6_passages.py).

| Passage | Intended | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: | ---: |
| P01 slower ascent | 24 | 23 / 24 / 1 | 21 / 21 / 11 | 19 / 24 / 55 |
| P01 restart | 1 | 1 / 1 / 0 | 1 / 1 / 0 | 1 / 1 / 2 |
| P01 up and down | 46 | 40 / 42 / 7 | 37 / 40 / 8 | 34 / 43 / 59 |
| P01 fastest ascent | 24 | 21 / 22 / 3 | 21 / 21 / 5 | 21 / 24 / 24 |
| P03 first skips | 95 | 76 / 93 / 0 | 9 / 10 / 19 | 25 / 75 / 35 |
| P03 second skips | 87 | 34 / 77 / 4 | 14 / 14 / 10 | 9 / 56 / 17 |
| P04 first riff | 30 | 27 / 30 / 1 | 27 / 28 / 3 | 26 / 29 / 18 |
| P04 second riff | 30 | 26 / 30 / 5 | 27 / 27 / 9 | 22 / 30 / 15 |
| P04 third riff | 30 | 23 / 30 / 3 | 24 / 27 / 7 | 22 / 29 / 24 |

**Scale.** On the fastest 24-note run the median spacing is 206 ms, minimum 114 ms. P6, Joint and MG3 had 21, 21 and 20 clean attacks by 30 ms. Matched median / p95 delays were 22.6 / 28.5, 17.8 / 23.0 and 25.7 / 32.5 ms. P6 missed G2 at 38.44 s and played the high G5 roughly 24 ms early, with no distinct new start in the window. Two long-release flags remain on that run. In the middle section a start at 23.148 s was about two thirds of a semitone flat for B2, followed by the correct pitch outside the deadline. A correct eventual pitch can cost both a miss and two extras.

**String skips.** Median spacing was 162 then 159 ms. On P03 the 80 ms counts by provisional pitch lane were P6 47/49 lower, 83/90 inner, 40/43 top. Joint gave 1, 22, 1 and MG3 48, 65, 18. P6 merged eight entries, including six E♭4s in the second run. Joint merged 39 and MG3 46. P6 substituted E3 for F3 at 26.24 s. Three other extras had octave relationships near 28.12, 28.29 and 30.99 s. Of consecutive, unambiguously ordered pairs with both notes matched, none reversed for any arm. There were only 157 testable pairs for P6, one for Joint and 97 for MG3. Ordering a small surviving subset says little about the skipped notes.

**Interference.** The [lifetime check](../bench/phase6_follow.py) found 358 pairs of an incoming note and an earlier note on another P03 lane expected to ring at least another 30 ms. One attack can have two neighbours. Only 331 earlier matched P6 voices were still sounding just before the incoming note, 330 survived through +30 ms and 210 also had the incoming attack delivered on another member by +30 ms. Joint gave 27 / 25 / 1, MG3 223 / 223 / 43. This is a lifetime test. Unwanted overlapping tails can also score well. Use the pitch, gap and early/late checks alongside it.

**Repeated riff.** All 30 corresponding positions have the same nominal pitches in three performances. P6, Joint and MG3 delivered all three at 30, 24 and 28 positions by 80 ms. The counts for three clean entries by 30 ms were 20, 22 and 12. Median / p95 spread across all three matched times was 5.3 / 17.8, 3.3 / 11.9 and 5.7 / 34.1 ms. P6 had one wrong first start in each repetition. Its ten extras include a low preparation at 6.184 s and an A3 around 22.34 s. Zero had the same or duplicate pitch tag, compared with three for Joint and four for MG3. A different-pitch intrusion can be just as disruptive.

**Space between notes.** Of 52 provisional positive within-riff gaps, median 37.25 ms, P6 had no all-channel silence in 33. Joint had none in 19, MG3 in 10. In the eight gaps of at least 60 ms, median longest silence inside the gap was only 12.2 ms for P6, 27.0 for Joint and 26.7 for MG3. These are intervals between sender notes. The receiver envelope can fill more of the rest. A missed entry may artificially enlarge it. Exact release labels are less certain in legato parts of this riff.

P6 left 2.716 and 2.421 s of complete sender silence inside the two longer 2.835 and 2.760 s breaks. Short articulation gaps are the greater problem here.

### Low controls, dynamics and handling noise

* **N01.** P6 kept 99.88% pitch presence on C2 alone and 91.94% on its original matches. No added octave or fifth. The sole extra is its fourth C2 at 46.312 s, 91 ms from the first rise, held another 15.06 s. None of the 15 delivered by 30 ms. Among the 14 matches median / p95 was 62.8 / 78.0 ms. Distinguish this slow start from a failure to follow a quiet tail.
* **N02 and N06.** P6 matched all 12 C3/G3 singles, then all six alternating harmonics and open C2 attacks without extras. No 30 ms successes on either file. On N06 the five observed release errors range from +97 to +233 ms. The last C2 remained open at EOF. N06 cannot confirm the release of that note.
* **Dynamics.** Compare first 100 ms RMS from the DI transient with the matched velocity for each pitch within its file. On N01, Spearman correlations were +0.90 (14 matches), +0.76 (11) and +0.52 (13) in P6, Joint, MG3 order. On matched pairs separated by at least 3 dB the inversion / tie / pair counts were 2 / 0 / 58, 5 / 0 / 38 and 2 / 32 / 50. On N02 there were seven such C3 pairs and five G3 pairs. P6 and Joint had no inversion or tie. MG3 had four inversions and six ties. The levels, tails and pick positions vary. These correlated observations are a dynamics proxy only.
* **Z01.** P6 found all six D3 attacks. The three short mutes ended 47, 72 and 113 ms late. Two long tails cut out 0.94 and 3.72 s before the provisional fade ends. The last D3 ended 3.04 s before the file cut, an early failure with no known acoustic Off. Of eight extras, seven were in labelled noise. One near 65.16 s sounded for 668 ms and two were simultaneous near 105.85 s. Muting dry audio cannot prevent these synth attacks.

### Performance cost on the development DI

At 48 kHz with 64 frames the nominal callback period is 1,333.3 µs. The clock host records elapsed time around `process()`, including giving events to the host. The final column counts process time alone over one period, then the larger count that includes late wake-up. Each row has 658,892 calls. These are the full file passes on a shared desktop. The [dedicated load check](30-phase6-verification.md) uses a different workload.

| Actual run | Process time, median / p95 / p99 / max, µs | Duty | Wake p99 / max, µs | Over / including wake |
| --- | ---: | ---: | ---: | ---: |
| MG3 first | 27.5 / 128.4 / 168.9 / 3376.6 | 4.10% | 336 / 4090 | 9 / 377 |
| Joint first | 33.1 / 105.4 / 132.9 / 3203.3 | 2.97% | 408 / 5170 | 2 / 448 |
| Joint repeat | 33.5 / 104.7 / 132.0 / 5892.4 | 2.95% | 416 / 7550 | 6 / 421 |
| MG3 repeat | 28.0 / 129.0 / 168.2 / 3416.9 | 3.64% | 432 / 4091 | 9 / 341 |
| P6 first | 72.2 / 219.5 / 268.3 / 4105.1 | 6.06% | 367 / 6278 | 7 / 450 |
| P6 repeat | 72.2 / 224.8 / 270.1 / 4266.8 | 6.13% | 368 / 4942 | 2 / 462 |

P6 used roughly twice the `process()` time of Joint by total duty. The fewer starts did not make it cheaper. The host does not observe separate worker time inside an opaque plugin. All three had at least one observed process overrun.

## Same-session reserve

**All 36 planned host captures completed and verified.** Each device ran each of the six files twice in the [sealed order](25-di-evaluation.md#six-reserved-performances). First passes cover 11.940 minutes, 8.473 active, 3.467 idle, 172 intended attacks and 124,619 valid pitch checks. No separate Z01 noise exercise here. The [audit](../bench/phase6_final.py) kept the existing references, settings, labels and binaries unchanged. Files and the final receipt are under `bench-out/session-b/paired-p6`. No attempts were retried. These six performances must now be treated as seen.

P6 had fewer extra attacks than either alternative at these operating points. Joint was faster by 30 ms on this material. MG3 reached more notes by 80 ms and held more of the original matched pitches. The P6 results for isolated sustained notes and string skipping did **not** carry over to independent releases and bass re-picks. R01 alone accounts for 55 of its 73 extras and 30 of its 50 misses. Keep the fixed prototype for a play trial. There is no general winner.

| First pass, scheduled | P6 Ensemble | v0.1 Joint | MIDI Guitar 3 |
| --- | ---: | ---: | ---: |
| Correct by 5 / 10 / 15 / 20 / 30 / 50 / 80 ms | 6 / 7 / 12 / 18 / 61 / 92 / 122 | 6 / 7 / 12 / 20 / 65 / 83 / 115 | 3 / 6 / 6 / 7 / 53 / 101 / 144 |
| Clean by the same deadlines | 6 / 7 / 11 / 17 / 60 / 90 / 120 | 6 / 7 / 11 / 19 / 62 / 80 / 112 | 1 / 3 / 3 / 4 / 48 / 94 / 127 |
| By 30 ms, pooled / mean of six percentages | 35.5% / 35.4% | 37.8% / 40.7% | 30.8% / 28.1% |
| Matched median / p95 delay, ms | 30.3 / 71.0 | 26.5 / 69.0 | 33.7 / 71.3 |
| Matches / misses / extras | 122 / 50 / 73 | 115 / 57 / 149 | 144 / 28 / 258 |
| Precision / recall / F1, % | 62.6 / 70.9 / 66.5 | 43.6 / 66.9 / 52.8 | 35.8 / 83.7 / 50.2 |
| Preceded by an extra / merged misses | 2 / 30 | 3 / 31 | 17 / 17 |
| Extras with octave / third harmonic / same-key relation | 32 / 22 / 48 | 57 / 22 / 97 | 27 / 3 / 27 |
| Extras per overall minute | 6.11 | 12.48 | 21.61 |
| Active extras / per active minute | 70 / 8.26 | 132 / 15.58 | 90 / 10.62 |
| Idle extras / per idle minute | 3 / 0.87 | 17 / 4.90 | 168 / 48.46 |
| Presence / bound / bound in tune, % | 81.2 / 57.2 / 57.1 | 85.2 / 52.0 / 51.7 | 77.7 / 62.2 / 62.2 |
| Absolute pitch error on bound points, median / p95 cents | 1.88 / 8.62 | 2.28 / 11.73 | 2.56 / 8.81 |
| Matched velocity median / p95, number at 127 | 92 / 127, 10 | 94 / 127, 15 | 127 / 127, 135 |
| Early / late / hanging Off flags | 33 / 27 / 23 | 39 / 26 / 24 | 39 / 40 / 38 |
| Signed Off error, n, median / p95 ms | 121, +36.0 / +4543 | 115, +2.7 / +4669 | 144, +46.8 / +5638 |
| All open voices at file cuts | 1 | 2 | 4 |

Unmatched attacks and gaps are excluded from pitch-error percentiles. The few-cent figures can coexist with missing voices for many seconds. A tag such as “third harmonic” describes a relation and cannot establish a mistaken harmonic when an independently played G3 is also present. No pitch-swap run or reversed adjacent matched pair was found. Only 80, 71 and 119 adjacent pairs were matched and unambiguously ordered.

| Take | Intended | P6 30 / 80 / extras | Joint | MG3 | Δ30 vs Joint, points | Δ30 vs MG3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| N03, C2+C3 | 12 | 3 / 9 / 7 | 4 / 10 / 10 | 3 / 12 / 17 | −8.3 | 0 |
| N04, C2+G3 | 12 | 4 / 9 / 5 | 4 / 9 / 8 | 5 / 11 / 17 | 0 | −8.3 |
| N05, attack order | 36 | 7 / 26 / 2 | 10 / 24 / 18 | 1 / 33 / 97 | −8.3 | +16.7 |
| N07, rapid repeats | 28 | 19 / 24 / 2 | 19 / 24 / 9 | 12 / 19 / 36 | 0 | +25.0 |
| B01, bends | 6 | 2 / 6 / 2 | 3 / 6 / 8 | 1 / 6 / 18 | −16.7 | +16.7 |
| R01, bass re-picks | 78 | 26 / 48 / 55 | 25 / 42 / 96 | 31 / 63 / 73 | +1.3 | −6.4 |

| Paired P6 difference, equal-take mean [descriptive 95% interval] | Against Joint | Against MG3 |
| --- | ---: | ---: |
| By 30 ms, percentage points | −5.3 [−11.1, −0.8] | +7.3 [−2.6, +17.0] |
| Clean by 30 ms, points | −3.4 [−9.5, +1.6] | +9.6 [−2.8, +24.1] |
| By 80 ms, points | +0.8 [−3.2, +4.8] | −10.4 [−20.8, +2.5] |
| Bound in tune, points | +11.7 [+2.9, +23.7] | +2.3 [−13.4, +19.4] |
| Active extras/min | −7.22 [−11.96, −2.94] | −5.07 [−15.18, +1.66] |
| Joint success, N03–N05 only, points | −9.3 [−16.7, 0] | 0 [0, 0] |

The zero interval reflects identical success counts per take across just three files. It is not evidence of equivalence. The signs of the bound-pitch difference with MG3 differ when pooled by time versus averaged by file. The long R01 holds favour MG3. Timing is sensitive too. Scoring the early then late onset bounds with the same assignments gives 37–97, 38–90 and 7–99 by 30 ms. The 140 clearer attacks give 56, 59 and 47. Narrowing pitch tolerance to 25 cents gives 118, 113 and 135 by 80 ms. Reassigning within 50 ms gives 92, 83 and 101.

**Delivery clock.** Requested → block end → next eligible scheduled boundary moved P6 from 67 → 66 → 61 at 30 ms and 124 → 123 → 122 at 80 ms. Joint went 68 → 67 → 65 and 119 → 117 → 115. MG3 went 58 → 53 and 145 → 144 from block end to scheduled delivery. The seven scheduled counts were identical on repeat for every device.

### Octaves, fifths and attack order

The primary set consists of N03, N04 and N05. It has 30 distinct upper entries over, with or just before C2. A **joint** success requires the original paired voices on distinct members through the intended overlap, bass pitch always within ±50 cents of its initial label after entry, no new same-pitch intrusion in the overlap and an upper attack by the deadline. The bass has to match within 80 ms but can arrive later than the upper deadline. The rule checks continuous upper **lifetime**. The upper pitch grid is scored separately because tails can be ambiguous. The count for both attacks due by 30 ms is stricter. Group checks at a single checkpoint have their own definition.

| Out of 30, unless indicated | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: |
| Upper by 5 / 10 / 15 / 20 / 30 / 50 / 80 ms | 2 / 2 / 3 / 3 / 11 / 20 / 21 | 2 / 2 / 3 / 3 / 16 / 20 / 20 | 0 / 0 / 0 / 0 / 9 / 26 / 29 |
| Clean upper by the same deadlines | 2 / 2 / 3 / 3 / 11 / 20 / 21 | 2 / 2 / 3 / 3 / 15 / 19 / 19 | 0 / 0 / 0 / 0 / 9 / 26 / 29 |
| Joint successes at those deadlines | 0 / 0 / 0 / 0 / 3 / 4 / 4 | 0 / 0 / 0 / 0 / 6 / 7 / 7 | 0 / 0 / 0 / 0 / 3 / 10 / 12 |
| Clean joint at 30 / 50 / 80 ms | 3 / 4 / 4 | 5 / 6 / 6 | 3 / 10 / 12 |
| C2 by 30 / 80 ms / stable for overlap | 3 / 23 / 20 | 2 / 23 / 20 | 0 / 27 / 18 |
| Joint, requiring **both** starts by 30 ms | 0 | 1 | 0 |
| Both matched / exact group at 30 / 50 / 80 ms | 14 / 0 / 5 / 10 | 15 / 2 / 4 / 11 | 26 / 0 / 2 / 11 |
| Absolute attack spacing error among both matched, median / p95 ms | 20.1 / 62.9 | 31.6 / 66.9 | 23.5 / 38.2 |
| Upper in tune on original match, % | 45.8 | 39.5 | 84.3 |
| Upper early / late / hanging flags | 7 / 2 / 3 | 6 / 3 / 3 | 4 / 9 / 9 |

The rows below show **upper by 30 ms / upper by 80 ms / stable C2 / joint by 30 ms**. Rows after N05 regroup the same performances. “Quiet” is the instructed dynamic. In a single mixed DI, shared harmonics preclude measuring the exact level of each string.

| Slice | n | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: | ---: |
| N03, quiet octave | 6 | 3 / 3 / 4 / 0 | 4 / 4 / 4 / 1 | 3 / 6 / 2 / 0 |
| N04, quiet fifth above octave | 6 | 4 / 4 / 5 / 3 | 4 / 4 / 5 / 3 | 5 / 6 / 5 / 3 |
| N05, pairs | 18 | 4 / 14 / 11 / 0 | 8 / 12 / 11 / 2 | 1 / 17 / 11 / 0 |
| All C3s | 15 | 4 / 11 / 7 / 0 | 8 / 10 / 6 / 1 | 3 / 14 / 8 / 0 |
| All G3s | 15 | 7 / 10 / 13 / 3 | 8 / 10 / 14 / 5 | 6 / 15 / 10 / 3 |
| Bass leads | 18 | 10 / 12 / 12 / 3 | 11 / 11 / 12 / 4 | 8 / 18 / 9 / 3 |
| Together | 6 | 0 / 3 / 4 / 0 | 0 / 3 / 5 / 0 | 0 / 5 / 4 / 0 |
| Upper leads | 6 | 1 / 6 / 4 / 0 | 5 / 6 / 3 / 2 | 1 / 6 / 5 / 0 |

All P6 joint successes were on N04. Its C2-only control and isolated harmonics looked good on N01 and N06. They are insufficient evidence that it separates a real octave. On N03 two upper starts were within the early uncertainty interval, 3.2 and 2.6 ms before the central label. The first stayed on **7.53 s too long**, the second cut off **1.47 s early**. When the upper led on N05, P6 found all six uppers by 50 ms but five cut early and three subsequent bass entries were late or missing at 30 ms. No tracker delivered a simultaneous N05 upper by 30 ms. N05 has 17 uncertain upper fade times. Wide late bounds limit what zero late flags means.

**First mute while the other rings.** For N03 and N04 there are three of each order per interval. Require an actual Off of the muted ID inside its permitted range, with the other matched ID still active from just before that mute through 100 ms later. In order N03 upper first / bass first, N04 upper first / bass first, P6 passed 0 / 0 / 1 / 1, Joint 0 / 0 / 1 / 2, MG3 0 / 1 / 1 / 2. These very small cells include cases where the earlier matching itself failed.

**Unresolved voice.** On N04-012 the last intended G3 began at 79.564 s and P6 voice 30 on member 7 spoke at 79.587 s. The C2 ended 19 ms after its mute. G3 had no Off by 90.677 s, 5.177 s beyond its nominal fade and 3.877 s beyond its late bound. Its last bend update was still near G3. Low residual ringing reached the cut. This is a hanging, unresolved detector release. A later stop would be a separate transport test. Joint cut that G3 4 s early and MG3 ended it 1.93 s late. No extension, silence injection or second evaluation on the reserve.

### Re-picks in opposite directions

Each cell gives **30 ms / 80 ms / merged misses**. The two roles have very different results. The N07 counts include a fourth isolated C2 in addition to the bass under each of three runs. R01 contains one low re-pick in each of 24 pairs and six additional upper strikes.

| Role | Intended | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: | ---: |
| N07 C2 attacks | 4 | 0 / 4 / 0 | 0 / 4 / 0 | 0 / 4 / 0 |
| N07 four G3 picks × three | 12 | 10 / 10 / 2 | 10 / 10 / 2 | 1 / 3 / 9 |
| N07 closing lines | 12 | 9 / 10 / 1 | 9 / 10 / 1 | 11 / 12 / 0 |
| R01 first C2 | 24 | 0 / 17 / 1 | 0 / 14 / 0 | 2 / 17 / 0 |
| R01 first upper | 24 | 20 / 20 / 4 | 20 / 20 / 4 | 21 / 24 / 0 |
| R01 second C2 | 24 | 1 / 5 / 19 | 0 / 3 / 20 | 6 / 20 / 4 |
| R01 second upper | 6 | 5 / 6 / 0 | 5 / 5 / 1 | 2 / 2 / 4 |

**N07.** Both P6 and Joint found 4, 2 and 4 G3s in the three groups. In the middle group the second G3 lasted 2.39 s beyond its expected re-pick. Both missed the next two attacks. The seven matched adjacent re-picks had Off and On at the same delivered sample. MG3 found the first in each group, with none of the subsequent nine. The original C2 was present through +30 ms around all 12 upper attacks for P6 and Joint and eight for MG3. Requiring the full paired rule throughout each overlap gives 9, 9 and 1 joint successes. For the 12 attacks within 250 ms of marked transitions, P6 and Joint reached all 12 by 30 ms, MG3 reached seven. On P6 the closing F3 and E3 in the last line were lost. Its extras were a short G3 at 19.775 s and another G3 at 31.680 s.

**R01.** P6 reached three low re-picks under C3 and two under G3 by 80 ms. Joint reached two and one. MG3 reached 11 and nine. The long-held first C2 often continued through a new bass pick. A vivid case is R01-075, 8.90 s past the re-pick for P6. All seven initial lows with a particularly long lead from contact to pluck missed the P6 and Joint windows. Even the disappearing upper cannot explain all the misses. The P6 first upper spoke within 30 ms in 20 groups, but 16 of these cut early. Its ID was still sounding immediately before 14 low re-picks and 30 ms after only seven. Joint gave 15 and eight. MG3 gave 24 and 20. Requiring that ID to survive and a separate timely low On succeeded 1, 0 and 3 times in 24. The original IDs supplied correct bass / upper pitch on 30.2% / 41.4% of eligible P6 points, 20.1% / 45.8% Joint and 62.2% / 61.8% MG3.

P6 had 43 same-pitch and 29 octave-related tags among its 55 R01 extras. Some are late entries or extra articulations while a prior reference is still present. The [neighbour audit](../bench/phase6_follow.py) also checked the first deliberate mute in the 12 upper-first and bass-first mute exercises combined. A timely release and the other ID continuing 100 ms both held in 0/12, 1/12 and 3/12. These estimates depend on the original association. Replacement notes cannot restore a lost ID.

### B01 · What moved and what stopped

The three measured B3 rises were roughly one semitone. The still D3 is itself changing in the DI. A deviation of a still note from its first tuned pitch is an upper bound on possible bleed. Each sequence below follows the three performances in order.

| B01, 3 repetitions | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: |
| Moving ID in tune, % of labelled duration | 100.0 / 99.7 / 94.5 | 47.1 / 56.0 / 45.0 | 99.8 / 99.7 / 100.0 |
| Moving ID RMS error while bound, cents | 4.3 / 8.0 / 8.6 | 39.3 / 4.5 / 16.6 | 2.9 / 2.6 / 3.3 |
| Error at reference peak, cents | −2.1 / +0.6 / +1.3 | +4.9 / +2.3 / +4.3 | +0.8 / +0.6 / +0.8 |
| Lag to half excursion, ms | +40 / +40 / +35 | −15 / +25 / −10 | +15 / +30 / +20 |
| Return bias over last valid fifth, cents | +1.3 / +11.6 / +12.1 | no bound ID | −0.9 / +0.2 / +0.4 |
| Still D3 ID in tune, % | 30.3 / 99.2 / 29.0 | 30.3 / 30.7 / 29.1 | 99.5 / 34.9 / 98.8 |
| Maximum absolute D3 excursion while bound, cents | 34.4 / 9.4 / 28.6 | 34.4 / 11.2 / 28.6 | 17.8 / 11.8 / 28.6 |
| D3 signed release error, ms | −3306 / +3266 / −2336 | −3306 / −3346 / −2336 | +51 / −3142 / +41 |
| B3 signed release error, ms | +95 / +169 / −491 | −2601 / −3039 / −2891 | +67 / +22 / +33 |

All three trackers matched six starts. P6 had two extras near 31.9 s, one about MIDI 40 and a second near B3. Joint added eight and MG3 18. Early crossings of half height do not imply negative processing time. The initial estimates and bend shape influence the crossing. Despite accurate receiver bends in the [calibration probe](30-phase6-verification.md#live-11-intro-internal-midi-and-post-surge-audio), **independent tracking through the entire real gesture remains unreliable**. Two of the three P6 D3s vanished early, and the surviving one lasted over three seconds too long. A return bias based on only part of the last fifth can be optimistic.

### Observed release errors

Each cell gives **signed errors available, early / late flags, median / p95 ms**. The first two columns of numbers use different denominators when an Off is missing. The N04 open note has a hanging flag and no signed error. The 39 anticipated re-pick endings are counted on the preceding voice. A new On at the second attack is a separate requirement.

| Kind | Intended | P6 | Joint | MG3 |
| --- | ---: | ---: | ---: | ---: |
| Mute or damped | 89 | 58, 17 / 13, +51 / +3266 | 56, 22 / 12, +13 / +6955 | 79, 21 / 27, +60 / +5373 |
| Fade or unclear natural decay | 35 | 25, 11 / 1, −1999 / +4495 | 23, 12 / 0, −2259 / +4669 | 30, 6 / 3, +161 / +4444 |
| Re-pick | 39 | 30, 5 / 12, +24 / +7384 | 27, 5 / 11, +24 / +4441 | 26, 9 / 10, +32 / +6519 |
| Transition | 9 | 8, 0 / 1, +42 / +3039 | 9, 0 / 3, +9 / +3057 | 9, 3 / 0, −22 / +5 |

Avoid interpreting the whole-set signed median as a typical delay for any one playing technique. A device can cut the first member early, trigger an extra and still produce an almost continuous pitch. Conversely, a long uninterrupted ID can obscure a deliberate second pick.

### Repeats, MG3 route audit and cost

The [sealed comparison](25-di-evaluation.md#six-reserved-performances) finished 04:32:38 UTC. The comparison report hash starts `fcaddf2d`, completion receipt `035c31e0`. Each pass had 537,284 callbacks. A 64-frame block takes 1,333.3 µs. The separate common load addresses schedule and observer effects. Performance work ran on a shared Windows desktop. The clock host does not include an interface, DAW or sounding synth.

| Order | Process median / p95 / p99 / max, µs | Duty | Wake p99 / max, µs | Over / including wake |
| --- | ---: | ---: | ---: | ---: |
| 1 Joint | 34.2 / 116.8 / 156.1 / 6481.2 | 3.26% | 396 / 7546 | 17 / 530 |
| 2 MG3 | 25.9 / 127.3 / 146.2 / 3359.4 | 4.11% | 340 / 4244 | 6 / 312 |
| 3 P6 | 76.5 / 233.8 / 286.0 / 3457.3 | 6.45% | 383 / 4049 | 1 / 234 |
| 4 P6 | 76.9 / 233.0 / 285.4 / 5683.7 | 6.44% | 383 / 9096 | 1 / 219 |
| 5 MG3 | 25.4 / 126.1 / 135.1 / 3266.9 | 4.04% | 351 / 4319 | 6 / 225 |
| 6 Joint | 36.5 / 118.6 / 151.7 / 7572.0 | 3.36% | 383 / 9361 | 1 / 274 |

P6 repeated 70,682 raw messages exactly. Joint repeated 165,210 exactly. The two MG3 passes had 163,497 and 163,492 messages with **identical note messages including requested times**. Across the five files other than R01, 80 controller rows shifted by 128 samples either way. R01 had three fewer bends and two fewer pressure rows on repeat. Same start counts and deadlines do not prove identical expression.

Every MG3 file loaded the pinned state, announced eight members with ±48 and a ±2 manager, produced events with silent plugin audio and reported latency 64. No mid-file controller reset, orphan Off, member collision or inherited pitch at a later On was observed. Across six files, 17 member endings retained bend without subsequent use. MG3 had four unresolved extras at file cuts, Joint two. In P6 the one unresolved Off belonged to an intended note.

Three MG3 event gaps exceeded 2 s during intended material. C2 on N03-003 had no events from 25.207 to 28.430 s. C2 on N05-029 had a gap at 190.849–201.536 s and N05-035 at 240.007–245.748 s. On the first two the original low voice had already ended after about 0.1 s. The third low missed its window. The gaps followed other note releases and did not recur at a common instance time. The earlier [development silence-prefix trial](25-di-evaluation.md#paced-development-controls) is the separate interruption control. There is no positive proof of a timed trial mute here. No score was removed or repaired and no reserved audio was replayed to investigate these symptoms.

### Inspecting the evidence locally

Open `bench-out/p6-review/index.html` for a linked take, note and deadline view. For each first pass the [builder](../bench/phase6_view.py) reconciles notes, labels, extras and all seven deadlines against the recorded report. The [interaction test](../bench/phase6-check-view.mjs) exercised 17 views, 605 intended notes and 1,623 extra starts across the three devices and two sets. Treat development and reserve separately. Raw data are private.

* Development is in `bench-out/p6/BuiltReport`, with passage details in `bench-out/p6/Detail`. The comparable sealed report is in `bench-out/session-b/paired-p6/comparison-0/report`. Each `report.json` records operating points, all deadlines, per-take differences, sensitivity and repeat diagnostics. The `*-scheduled` folders retain per-entry deliveries, releases and masking. The `failures.json` indexes point back to the checked audio, event and clock hashes, sample spans, labels and first observed symptom.
* `bench-out/p6/FollowFinal/report.json` contains the additional original-ID, mute-order and rest checks. These are descriptive follow-ups to the fixed primary analysis. The [Windows verification](30-phase6-verification.md) separates sender, Live and receiver behaviour. No listening score or perceived latency is inferred from the analysis.
