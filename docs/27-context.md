# Phase 5 · should the player change settings mid-phrase?

**Decision on 24 December 2026.** Keep one fixed tracker. The acoustic selector changed state 137 times, recovered no missed attack over the two passes and introduced one extra start. A selector given all the phrase boundaries reduced extras but missed five more attacks. That trade does not justify a mode change while playing. The manual comparison remains a bench experiment.

[Architecture](03-architecture.md#playing-context-is-an-experiment) · [Phase 4](26-fixed-tracker.md) · [Log](24-prototype-worklog.md) · [Roadmap](04-roadmap.md)

## Reproduction

From the repository root, build the native targets and run the following with a fresh local name.

```powershell
.\native\build-p6.ps1 -Test
python bench/phase5_context.py ContextCheck --exe bench-out/p6-native/context-test.exe --study bench-out/p6-native/replay-native.exe
```

The [driver](../bench/phase5_context.py) uses all 394 provisional attacks from the five development P files. Split only at reviewed rests. Keep 90 ms before the first onset, 55 ms after the last upper release bound and 5 ms end fades. Concatenate 14 phrases into one 202.826 s mono stream, then reverse the phrase order, keeping the audio within every phrase forward. This tests reversals and overlapping activity with no reset at a join. The two passes reuse the same notes. Different sample alignment and history can change the result. These are edited development passages, with no intention of generalising an uncertainty estimate to independent takes.

P01 and P04 represent lines, P02 and P05 ringing textures, and P03 an uncertain overlap. No reference note is sent to the engine. The [native harness](../native/context-test.cpp) changes only the admission threshold of the main pitch tracker for a fresh voice. The line endpoint doubles the threshold, the texture endpoint halves it. Leave the auxiliary pair evidence, held-note rules, re-picks, pitch and channel owner unchanged. There is one engine, with 30 ms linear ramps between thresholds. No event streams are mixed.

* Fixed, lead and texture use one setting throughout. The labelled arm takes only the annotated phrase classes and boundaries. This is an offline upper bound on context information for this mapping, without hindsight about which notes it gets right.
* The reaction arm delays each change by 250 ms. This is a simulation, with the first preset already selected. No actual player reaction times were collected.
* The causal arm starts neutral. It uses trailing RMS, the RMS of first differences, and counts of local strikes over 150 and 500 ms. A 500 ms occupancy count gives evidence of sustain. Require strength above 0.75 for 60 ms to enter and below 0.45 for 100 ms to leave, with at least 150 ms residence. A confirmed opposite class can replace a specialist after the minimum residence. Control takes effect no earlier than the next sample. Replacing all detected events with unrelated candidates gave exactly the same switch stream. Changing the future at sample 240137 and using a different block width left earlier switches and events unchanged.

## Measured results

Private run `bench-out/p6/Cross`, 48 kHz at the 64-sample wrapper boundary, no callback cost added. Every pair of counts is **forward / reverse**. Deadline denominators are always 394 per pass. Release bounds, clean starts and event matching use the [development procedure](25-di-evaluation.md).

| Arm | By 30 ms | Clean by 30 ms | By 80 ms | Extras | Early Off | Late Off | Matched median / p95 in ms, forward |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 298 / 292 | 296 / 290 | 371 / 370 | 33 / 27 | 8 / 7 | 28 / 31 | 24.1 / 38.8 |
| Lead | 295 / 289 | 293 / 287 | 369 / 367 | 28 / 24 | 7 / 5 | 27 / 29 | 24.1 / 38.8 |
| Texture | 297 / 291 | 295 / 289 | 370 / 369 | 35 / 30 | 8 / 7 | 28 / 31 | 24.1 / 38.8 |
| Labelled | 296 / 290 | 294 / 288 | 369 / 367 | 28 / 24 | 7 / 5 | 27 / 29 | 24.1 / 38.6 |
| Simulated reaction | 296 / 291 | 294 / 289 | 369 / 367 | 28 / 24 | 7 / 5 | 27 / 29 | 24.1 / 38.6 |
| Causal | 298 / 292 | 296 / 290 | 371 / 370 | 33 / 28 | 8 / 7 | 28 / 31 | 24.1 / 38.8 |

* Within ±250 ms of each reference change, fixed and causal each delivered 7/18 by 30 ms and 14/18 by 80 ms in both orders with three and four extras. Labelled lost one timely attack on the reverse pass. Away from boundaries, fixed delivered 291 and 285 of 376 by 30 ms with 30 and 23 extras. Causal added an extra in the reverse remainder. Same-pitch starts during already sounding material numbered four and nine for every arm, including late entries. No extra met the tighter duplicate definition within the 80 ms assignment window.
* There were 64 and 73 acoustic changes, 18.9 and 21.6 per minute. The selected state differed from the reference 52.9% and 52.2% of the time, including 31.6% and 31.1% at the opposite endpoint. Median time until first agreement per section was 132 and 127 ms. The slowest section took 38.65 s on the first pass. This includes the ambiguous class. A fast line can persist over a ringing bass. Energy and strike density alone are poor selectors here.
* Around actual causal changes there were 55 and 62 matched voice crossings, with the corresponding fixed voice surviving 40 ms beyond the switch. None was cut in those 40 ms. Maximum deviation from the fixed trajectory in those windows was zero. No member conflict or observed swaps. The causal results have one late P01-024 still open at the shortened reverse EOF, also present for every other arm. A separate one-second zero extension of fixed kept the exact common prefix and produced the Off 133.3 ms after nominal release, about 23 ms beyond the cut. It stays an unobserved release in the original run.
* On 48 two-note synthetic bend cases the stress arm made 144 forced changes during motion. It preserved all 288 crossings, all 96 timely entries, exact raw IDs, members and bends and zero extras. In the repeated bend audit (`CensorCheck`) the median and p95 of per-moving-note RMS error were 17.95 and 22.02 cents. The largest 5 ms pitch step around a forced switch was 11.72 cents, identical under fixed operation. On unedited P05, 285 commands made 284 changes, with all 284 crossings and all events unchanged.
* For 152,120 unpaced blocks per pass, mean times were 69.1 and 66.5 µs fixed against 70.3 and 82.2 µs causal. Observed overruns were 0 and 2 fixed against 2 and 6 causal. These were concurrent exploratory runs with variable machine load. They cannot resolve overhead reliably. Use the packaged plugin tests for performance.

After the long-pair correction in [26](26-fixed-tracker.md), `FinalContext` reproduced all 16 uncompressed `Cross` event streams exactly, including IDs and bends. The precondition for testing more aggressive switching was not met. Keep the fixed setting and proceed with the [authorised prototype](23-phase6-handoff.md). Fresh transitions, independent review, real reaction times and player-valued benefit remain unverified.
