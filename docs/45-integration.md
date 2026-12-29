# Guitar tracker handoff · Clarity and Focus

**Port Clarity 0.5.0 first. Keep corrected Focus 0.6.0 as a challenger.** Preserve the receiving project's current engine, saved sessions and input gain. Compare observable events on the same DI before combining algorithms. The [integration guide](../integration/README.md) has the build, C++ example, event fields, timing rules and replay commands.

## Which code to use

| Version | Verified selection | How it fits |
| --- | --- | --- |
| [0.5.0 Clarity](../integration/0.5.0.json) | `v05-candidate` | Reference player. Its selectable control is Articulate 0.4. |
| [0.6.0 Focus](../integration/0.6.0.json) | `v06-fix` | Candidate for comparison. Its selectable control is Clarity 0.5. |
| Earlier 0.6.0 experiment | `v06-focus` | Superseded. A drifting C2 + G3 could lose G3 around 6.79 s in the five-minute regression. Do not select by the version number alone. |

The [exporter](../integration/export.py) composes the common [engine](../native/engine.cpp) and [multi-voice code](../native/poly.hpp) with the [Rapid](../native/v03/stage.py), [Articulate](../native/v04/stage.py) and [Clarity](../native/v05/stage.py) changes. For Focus it also applies [the experimental layer](../native/v06/stage.py) and [the final linked-voice correction](../native/v06c/stage.py). Read the resulting flat source to see the executable decision order. A single folder of new headers omits earlier layers, state changes and the connection to the actual player.

## Measurements that guide a port

Each row below compares like clocks within a study. These are **historical development results**. The nine performances came from one session. The edited mixtures reuse their sources and do not count as fresh guitar takes. Numbers separated by arrows read from the earlier tracker to the candidate.

| Question and exposure | Observed result | Integration consequence |
| --- | --- | --- |
| [Articulate → Clarity](39-v0.5-validation.md), three fast takes, 367 attacks, 48 kHz / 64 frames | 356 → 365 by 30 ms. Extras 12 → 7. Merged repeats 4 → 0. | Keep attack evidence separate from the release tail. Count wrong starts as soon as they sound. |
| [Clarity → Focus](43-v0.6-verification.md#the-original-performances), nine original takes, 433 attacks, ideal 64-frame clock | Identical On lists at original alignment. Both 384 clean by 30 ms, 431 by 80 ms, two misses and 11 extras. Nine early and 22 late ends each. Matched median / p95 15.5 / 42.7 ms. | Use the same onset offsets and ID history. Focus changed some releases while retaining the attack list. |
| [Clarity → Focus on altered C2](43-v0.6-verification.md#bass-alone), 480 conditions | Extra starts **of a different pitch while C2 was sounding** fell from 12 to 1. | Attribute shared harmonics to an existing note when supported. Also test the positive upper-string cases. This count excludes other classes of error. |
| [Real upper notes over C2](43-v0.6-verification.md#keeping-a-real-second-string), edited mixtures | At −15 dB, G3 starts by 80 ms fell from 130 to 110 of 192. Across all four upper conditions, complete pairs rose from 113 to 180 of 768. | Evaluate each level and mute order. A pooled improvement can hide the loss of the softest fifth. |
| [First note over a chord](43-v0.6-verification.md#getting-into-a-run-from-a-chord), 192 edits | First clean by 30 ms improved 22 → 82. Extras stayed at 109. Entire cases correct rose 27 → 49. | Test chord prediction separately. A better first pick can coexist with missing later notes or a cut neighbour. |
| [Paced fast passages](43-v0.6-verification.md#measured-timing-on-the-laptop), 367 attacks | Both 365 clean by 30 ms at 64 frames and 214 at 480 frames. Both 366 by 80 ms. | Keep buffer size fixed. At 48 kHz these blocks span 1.33 and 10 ms. Separate driver, detector, scheduler and synth delay. |
| [Installed Surge XT](43-v0.6-verification.md#installed-plugin-with-the-two-actual-receiver-states), 134 labelled rests at 48 kHz / 128 | At least 10 ms quiet in 93 rests for Clarity and 99 for Focus. Focus with a longer synth release reached 66. | A patch change can outweigh the tracker change. Compare identical receiver states and keep the MIDI record. |

**Compute and player risk.** On the nine-file 48 kHz / 64-frame workload, the archived Clarity and Focus runs each had four process overruns in 658,892 callbacks. Process p99 / maximum were 239.2 / 3,140.3 µs and 251.9 / 2,544.9 µs. Late completions including wake delay were 304 and 396. Core object sizes were 2,126,744 and 2,139,456 bytes. These are separate runs and object sizes exclude the host. See [native controls](43-v0.6-verification.md#native-routes-and-storage) and [timing](43-v0.6-verification.md#measured-timing-on-the-laptop). The installed Focus receiver test passed all 912 stable-pitch checks, but the Live 11 launch reported an unavailable interface. Live monitoring, actual round-trip delay and the player's electrical C2 sustainer still need a player test.

### External control

[The installed Clarity and MIDI Guitar 3.0.84 comparison](41-v0.5-vs-midi-guitar.md) used 433 attacks in 878.52 seconds, 48 kHz / 64 frames, first scheduled pass, Expressive C2, MPE ±48. Clarity delivered 382 clean by 30 ms and 431 raw by 80 ms with 11 extras. MIDI Guitar 3 delivered 173 clean by 30 ms and 369 raw by 80 ms with 900 extras. **The levels matter.** With identical −24 dB attenuation the clean 30 ms counts reversed to 65 and 184. The separate 384 figure above uses a different clock or run. These settings, exposure and compute budgets do not support a product ranking.

Only the host, scoring code and summaries are in Git. A new external comparison needs a separately installed plug-in, an independently documented state and input calibration. Check the lowest note, output mode, velocity saturation and any demo interruption before scoring. Preserve setup failures separately. Do not infer internal decision times from advertised plug-in latency.

## What to transfer

1. **Use a fixed reference first.** The [playing-context study](27-context.md) and [fixed tracker](26-fixed-tracker.md) document the trade-offs. The player path keeps one setting through a fast line over a ringing chord. A manual setting change clears voices. Context labels and isolated stems have no place in detection.
2. **Preserve a note's identity.** A low C2 (36, 65.41 Hz) cycle lasts about 15.29 ms. Its second and third partials can resemble a genuine C3 (48, 130.81 Hz) or G3 (55, 196.00 Hz). [Clarity](../native/v05/clarity.hpp) combines [period and pick changes](../native/v05/picking.hpp), [lower-string evidence](../native/v05/bass-pair.hpp) and [phase tracking](../native/v05/ringing.hpp). [Cancellation](../native/v05/isolated.hpp) checks an existing voice. It cannot create one. Never reject every octave or fifth.
3. **Separate new energy from an old chord.** Evaluate [prediction](../native/v06/innovation.hpp) independently of [ownership](../native/v06/ownership.hpp) and [residual attacks](../native/v06/residual.hpp). Make sure a returning note gets a fresh ID and every unaffected string retains its own bend. Check [re-picks](../native/v06/restrike.hpp), [upper cycles](../native/v06/upper-cycle.hpp) and release order separately. In the corrected player, a loss of shared partials cannot close a voice still linked to a joint waveform fit.
4. **Test the transport boundary.** Use [the host tests](../native/host-test.cpp), [controls](../native/phase6-test.cpp), [external VST3 capture](../native/event-test.cpp) and [receiver](../native/receiver.cpp) as templates. Check the first bend before On, stable ID, Off and bend reset on reuse. Include stopped transport, jumps, lost writes and DI Pass / Mute parity. Verify actual receiver pitch before listening.
5. **Track the negatives as well as the wins.** Start with the [benchmark](02-benchmark.md) and [score definitions](../bench/phase6_score.py). Freeze input hashes, block partitions, gain, pitch range, labels and build. Compare timely delivery over every intended attack, wrong first notes, false starts, missed and merged notes, release errors, trajectory coverage, memory and deadline misses. Move to new performances after the development comparison. The previously opened reserve is spent.

## Rebuilt and checked for this handoff

On Windows x64, CMake 4.5.2 and LLVM-MinGW Clang 23.1.8, a clean copy of the staged repository rebuilt **both VST3 modules byte for byte** against the player hashes. Both host and control tests passed for each. The 51 Clarity and 58 Focus staged files are checked by SHA-256 with only the build path normalized. The C++20 standalone example produced one C2 On and one Off with no stuck voice at both rates. The JavaScript suite passed 76 tests and the Python suite passed 136. The older 0.1 host test passed. Its 204 smoke comparisons had zero note differences and three [known bend-trace differences](19-macos-port.md#first-hosted-comparison).

### New eight-second release case

[All 64 synthetic rows](../integration/pairs.json) come from [hold-test](../native/hold-test.cpp) in Coupled mode with each player's defaults. Per engine and rate, four harmonic conditions × two upper pitches × two release orders give 16 cases. The input starts C2, adds a quieter C3 or G3 250 ms later and stops one voice after eight seconds together. The survivor continues for a third of a second. The checker measures On delay and signed Off error in milliseconds at observation + 1, with 5 ms pitch grids after the first 100 ms. It requires two starts, full original-ID coverage, at least 99% in tune, On by 80 ms, release within −20 to +100 ms and no open voices.

| Result in both engines | 44.1 kHz | 48 kHz |
| --- | ---: | ---: |
| Cases passing musical checks | 15 / 16 | 15 / 16 |
| Bass Off error when G3 changes colour and C2 stops first | +378.005 ms | +374.000 ms |
| Voices open at the end of this case | 0 | 0 |

In the failed case the bass survived past the upper mute. Both versions reproduced it. The earlier [five-minute holds](43-v0.6-verification.md#regression-screen-and-end-of-file-checks) had a different gate time. Keep both durations. [pairs.py](../integration/pairs.py) reports strict musical failures by default. The CTest reproduction check compares every stored column, including the failure. This handoff leaves detector behaviour intact.

## Evidence map

- [Original constraints](briefs/Astra_Guitar_MPE_Phase_1.md) · [architecture](03-architecture.md) · [phase decisions](04-roadmap.md) · [MPE routing](06-live11-surge.md)
- [Session B splits and limitations](22-session-b.md) · [earlier paired results](29-paired-results.md) · [Rapid](33-v0.3-verification.md) · [Articulate](36-v0.4-verification.md)
- [Clarity development decisions](37-clarity-log.md) · [player](38-v0.5-candidate.md) · [validation](39-v0.5-validation.md)
- [Focus experiments and rejected changes](40-v0.6-research.md) · [player](42-v0.6-focus.md) · [verification](43-v0.6-verification.md) · [home worksheet](44-v0.6-home.html)

Historical documents describe the original workstation and sometimes link to local lab commands. They do not grant access to recordings, synth presets or receipts. The public checkout supports synthetic regression and source reconstruction. No holdout was reopened and no new commercial plug-in comparison was run for this handoff.
