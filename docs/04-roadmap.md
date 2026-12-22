# 04 · Decisions and phase gates

**Playable experiment, 22 December 2026.** The user brought forward a limited Windows VST3 test alongside Phase 4. [v0.1.0](17-v0.1.md) runs Joint by default, offers Selective for manual comparison, and has an independent Test MPE button. [Direct Surge tests](18-v0.1-evidence.md) passed with channel bends and one setup CC per block. [Live 11 routing](18-v0.1-evidence.md#live-11-routing-check) passed the scripted independent bends, reuse and release checks on one rig. Keep the internal channel-bend route for player trials. Measure playing latency, detector errors and stability under load next. The original Phase 4, 5 and 6 exit criteria remain open. No automatic context switching or release decision.

**Current status.** Phase 4 is in progress. The [two-string study](16-phase4-duet.md) extends the [bass prediction trials](15-phase4-bass.md). Keep `verifiedStrike` as the earlier reference and `riseBank` as the direct control. Use `pairJoint` for the main offline comparison and `pairSelective` to investigate changes after a lower re-pick. A further upper pick and a temporary dip still confuse the tracker. Compare separate predictions for a hold, a mute and another attack across the same recent samples. Keep the rapid-picking, simultaneous, movement and noise controls. Defaults are unchanged. Reviewed development labels, fresh-session validation, callback deadlines and physical transport remain open.

Earlier results cover the [Phase 2 handoff](09-phase2-review.md), [fixed controls](10-fixed-comparison.md), [waveform prediction trials](11-phase4-prediction.md), [simultaneous notes and noise trials](12-phase4-separation.md), [independent string experiments](13-phase4-motion.md) and [attack experiments](14-phase4-excitation.md). The original plan and estimates below record the intended gates.

The player needs fast picked lines, complex sustained voicings, quiet entries above bass and independent pitch on one clean mixed electric DI. Judge progress by the sound the player could actually control. This plan refines the [original sequence](briefs/Guitar_MPE_Roadmap.md) under the [Phase 1 brief](briefs/Astra_Guitar_MPE_Phase_1.md).

**First musical experiment.** Can the tracker distinguish a change in C2's overtones from a real, quieter C3 or G3? Begin by measuring the errors a simplistic score makes in both directions. Hold analysis and event policy fixed while comparing greedy cancellation with a joint fit. Test early through a neutral event sink. A soft note silently suppressed to eliminate a phantom is a failed trade.

**First engineering work, if authorized.** Prove that the scorer detects wrong and late events and that a scripted bend survives routing. Keep these tasks independent. Evidence for a good detector does not resolve a host problem.

[Source audit and shortlist](01-research.md) · [Cards, replay and scoring](02-benchmark.md) · [Interfaces and route](03-architecture.md)

## Phase gates

| Phase | Scope | Exit evidence and next decision |
| --- | --- | --- |
| 1 · Research and design | Audit primary sources, implementations, data and host claims. Design comparisons and capture. | Four linked documents, durable instructions, bounded pilot, open assumptions and review. **Stop here.** |
| 2 · Tools, references and transport | One neutral replay/scoring path, small labelled sessions, one detector-free route probe. | Golden traces pass, deliberate faults caught, labels independently reviewed, holdout sealed. Retain one verified route or exact failure evidence and the next ranked probe. No detector ranking. |
| 3 · Fixed baselines | One monophonic speed control plus direct, greedy and joint polyphonic variants under a common policy. | Frozen paired results with uncertainty, cost, representative error bundles and candidate vs event vs route attribution. Select the simplest surviving fixed method or identify a missing evidence source. |
| 4 · Better evidence and note decisions | Expand data, change one decision or modelling assumption per run. Only then consider a learned challenger. | Fresh-session gains survive matched false-start rates, CPU, C2, quiet notes, re-picks, releases and moving-neighbour checks. Reject changes supported only on development. |
| 5 · Playing context | Fixed vs manually selected presets, reference-labelled selector and causal parameter changes. Include overlap and reversals. | Keep fixed by default. Adopt adaptation only for repeatable player-valued gains after switch costs and no switch-induced cuts, new notes, pitch discontinuities or member loss. |
| 6 · Playable plugin | Choose wrapper and integration only around a proven route. Add dry monitoring, lifecycle handling and live comparisons. | Real rig under load, pass/mute event parity, correct bends, clean switching, stop/restart and session recall, no observed stuck voices or dropouts. Player trials set acceptable margins. Block release if transport is unresolved. |
| 7 · Musical controls and consolidation | Address demonstrated needs for sustain, mappings, presets, mode control, accessibility and regression comparison. | Each feature has a player use case, safe held-note semantics, repeatable tests and blind/live evidence. Retain originals as controls for any combination. |

The older implementation can enter at **any** phase. Start with captured end-to-end comparisons using [the adapter plan](03-architecture.md#older-project). Never wait for it to start the mixed-DI investigation. A failed route need not halt host-independent experiments after review.

## Ordered Phase 2 backlog

This is a future work order. Estimates are planning ranges in person-hours for one developer familiar with audio, assuming an available guitar, interface, Windows host, synth and a usable scripted-event facility. Time waiting for gear or access is excluded. No tools, datasets or purchases are required in Phase 1.

| Order | Future work and limit | Acceptance evidence | Estimate |
| --- | --- | --- | ---: |
| 2.1 | Freeze protocol revision, run clock, endpoint, input permissions, manifest IDs, split groups and trace examples. Inventory exact rig and MPE modes. | One reviewed example and expected counts including ambiguous and unavailable fields. | 2–4 h |
| 2.2 | Prepare deterministic S01/S02 subset and hand-authored reference/output fixtures. Include silence, known delay, exact octave collision and reset. | Independently computed times, frequencies, ordering and expected scores. | 4–6 h |
| 2.3 | Probe direct receiver then Live route using [the two-note script](03-architecture.md#detector-free-probe-for-phase-2). Try both VST3 encodings where exposed. | Source/receiver/audio capture with independent movement and reuse, or a reproducible first failing boundary. Timebox tooling gaps and specify a fallback. | 6–12 h |
| 2.4 | Build the minimal host-independent timed replay and capture contract, scripted responder only. Include rates, schedules, prefixes, queue lateness and overhead accounting. | Identity responder and intentional lookahead traces reproduce expected boundaries. Faulty prefix reader fails. | 8–14 h |
| 2.5 | Build matcher, voice/Off and bend checks, slice reports, deadline vs FP curves and cost ledger. | Golden cases below pass. Opaque capture works without invented internals. | 8–14 h |
| 2.6 | Record development and separately sealed pilot performances. Label, adjudicate and prepare M01 parents and derivation manifest. | Core events and uncertainty reviewed, source-only replay demonstrable, no family crossing partitions. | 8–14 h |
| 2.7 | Dry run with scripted outputs only. Check provenance, rerun instructions, overhead, route decision and clear stop report. | Another run reproduces deterministic scores. No blind audio used for tuning. Review before Phase 3. | 2–4 h |

**Phase 2 estimate · 38–68 developer hours**, plus roughly two 45–60 minute player sessions and 3–6 hours of independent label review. Allow longer if arranging a second date or if a receiving logger must be built. If only a hardware or port route is available, record that reference and label the VST3 path unverified. Do not let a missing test sender turn into an unplanned product wrapper. No commercial datasets, training or GUI work in this slice.

### Phase 2 acceptance fixtures

| Controlled fault or positive case | Expected observation |
| --- | --- |
| Exact copy of two intended notes, no movement error | TP=2, FP=FN=0. Correct ordered lifetimes, complete curve coverage. |
| [Illustrative N03](02-benchmark.md#worked-record--invented-for-arithmetic-only) | Timely counts at 10/20/30/50 ms are 0/0/1/2. Estimates near attack do not advance them. |
| One intended note delivered 41 ms late, onset estimate exact | One match, no 30 ms success, one 50 ms success. At 81 ms, FP=1 and FN=1 under the 80 ms window. |
| One octave guess then correct On at 25 ms | TP=1, FP=1, octave and wrong-first tags, timely at 30 ms but no clean-first success. Bend-only correction leaves FP=1, FN=1. |
| Two same-key attacks 60 ms apart, only one On 10 ms after the second | TP=1 for second only, FN=1. Add an extra On 5 ms later and expect one duplicate FP. |
| Silence with one On, missing Off, later panic | One FP, no reference recall denominator, hanging voice flagged before cleanup. Verify no survivor after panic. |
| Steady A moved by B, then swapped pitch trajectories and a bent-member reuse | Detect neighbour leakage, swapped IDs during distinct spans and non-centred next attack as separate faults. |
| Shared prefixes with changed suffixes, a deliberate whole-file maximum, worker stall, offset wrap near block end | Catch prefix leak and missed delivery deadline. No negative scheduling, retroactive note or silent truncation. |
| Same dry input with switch toggled | Identical script and tap hashes. Audio matches unity, ramp and silence intervals. Defer actual detector parity to wrapper tests. |

## Bounded first experiment after the tools

Use the [pilot](02-benchmark.md#collection-and-splits) only, no public data dependency. Two dates, one pickup, three repetitions per condition. One family of C2/C3 and C2/G3 stems per partition yields 80 controlled mixtures per partition before repeats. Keep the two dates separate. Begin with S01 controls, N01–N07, B01 and Z01, then the controlled grid. Send only mono to the engine. Expand to the full validation cards after inspecting development failures. Pilot results can determine the next engineering step, never establish production reliability.

**Common controls.** Reuse the same trailing spectra, shortlist cap, channel allocator, confirmation and release policy for A/B/C. Record candidate recall before fitting. Run each fit on an identical frozen proposal stream for attribution, then with its own held-state feedback for end-to-end scoring. Log where the streams diverge. Use the [budget and paired rules](02-benchmark.md#cost-fairness-and-playability), including equal search allowances and a frozen unseen evaluation. Predeclare the 30 ms joint success outcome, separate false octaves, bass continuity, 10/20/30/50 ms coverage, Offs and maximum callback time. Always include a no-output control to expose a misleading zero FP rate.

| Trial | Hypothesis and control | Expected failure | Keep or reject |
| --- | --- | --- | --- |
| T · route, Phase 2 | Script survives Live in MPE mode compared with the same direct receiver and disabled-mode control. | Missing source bus, merged bends, scaling or reuse error. | Keep only a verified topology with intact audio and lifetimes. Otherwise save captures and test next route. |
| M · isolated speed | Trailing YIN-style control is faster than A on N01/N02. Include N07 deliberately. | Follows the loudest period or needs a long trough history. | Keep measurements as speed reference. Reject a specialist engine if isolated gains are negligible or overlapping bass is sacrificed. |
| A · direct salience | Multi-resolution partial grouping improves weak-C2 coverage over taking the strongest peak. | Phantom octave or subharmonic, real upper absent from shortlist. | Retain as cheap control. If candidates are missing even before policy, repair proposal coverage before spending on fits. |
| B · greedy | Partial attenuation reduces A's extras without losing real quiet entries. | Winner erases a genuine octave, especially for bass-first attacks. | Keep only if comparable FP and cost yield better joint outcomes or equivalent outcomes at lower cost, across both orders. |
| C · joint | Shared template fitting beats A and B on soft entries, with no loss of held bass. | Correlated columns, too-flexible bass, transient mismatch, CPU spikes. | Prefer only with repeatable paired benefit and intact stops/bends at matched cost. Drop for a tie or persistent overrun. |
| H · later hybrid | When proposals exist but starts are wrong, adding a single causal onset cue to the winner reduces extras. | Suppressed semitone or soft legato, pitch-blind click triggers. | Compare with unchanged policy minus that cue. Reject if gains come from muting difficult events. |
| L · conditional learning | If residual ambiguity persists, a released causal activity head adds early support compared with the best fixed engine and the same event policy. | Old-frame updates arrive too late, training leakage, burst CPU or absent continuous trajectory. | Require cleared provenance, prefix pass and additional timely starts without new movement errors. Otherwise keep offline or drop. |
| P · context | Specialist headroom on labelled passages transfers to causal parameter changes over the fixed engine. | A false chord reinforces itself, latency of selection outlasts the passage or transition loses IDs. | Test manual and label-informed settings first. Stop if headroom is immaterial. Reject live changes that lose held-state invariants or player benefit. |

**Incremental Phase 3 estimate.** Timebox M and common proposals/A to 12–20 hours, B to 4–8, C to 8–16, shared voice decisions and tracing to 8–14, paired replay and diagnosis to 6–10. Total 38–68 developer hours beyond the harness, assuming basic DSP facilities and no production optimization. Stop at this comparison. H, L and P are later, separately scoped decisions. Wider data collection and live polishing are excluded.

**Decision logic.** Reject causal leaks and uncontrolled overruns before musical ranking. Use paired take deltas and confidence intervals, inspect both real and controlled release orders. If the pilot is mixed or uncertainty covers meaningful gains and losses, mark inconclusive and collect fresh paired takes, retaining the cheapest defensible baseline. If a candidate exists on time but does not sound, work on confirmation. If a correct event leaves the source but arrives corrupted, work on routing. Do not select a larger estimator to fix either issue.

## Risks and deferred decisions

| Risk or choice | Trigger and response |
| --- | --- |
| Mono ambiguity, true octaves and unisons | Audit ambiguous spans and quiet-note recall together. Document limits. A hexaphonic product path would be a separate study. |
| Domain shift and rights | Split before derivation, test new players and pickups, track code/model/data rights separately. Use local DI first. No dependence on GOAT. |
| C2 and upper bends | Keep 36 mandatory. Validate the actual top fret and headroom. Expand endpoints only after isolated range and level sweeps. Defer other instruments. |
| Latency vs errors, adaptation | Player trials set margins. Prefer one fixed engine until gap and transition tests justify manual, automatic or footswitch modes. |
| Sustain, pressure and brightness | Test natural release before pedal or chord latch. Define who owns held channels during new playing. Require separable evidence for extra expression. |
| Controls and presets | Keep input calibration, tracking and receiver ranges distinct. Define changes during held notes before automation, GUI or preset design. |
| Framework, VST3 and monitoring | Choose after the probe and CPU evidence. DI pass/mute invariants are fixed. Host bypass, dry delay alignment and alternative bridges need separate decisions. |

## Review before proceeding

Only the **target test rig** and **availability of real NST DI** materially change the immediate work. Identify the Windows/Live 11 build and MPE synth to validate, including whether a dedicated MIDI port would be acceptable if internal routing fails. Establish access to the instrument and two sessions or existing independent clean takes. With no rig, tooling can proceed later but the intended route remains unverified. With no real DI, controlled tests cannot settle the player question.

For now assume sounding natural harmonics, continuous unpicked slides, fresh discrete legato targets, a fixed configuration and no extra expression mappings. Review these after listening. No algorithm, plugin format, framework, numerical release target or older-project integration needs approval at this stage.

**End of Phase 1.** The backlog describes future work. Proceed only on a subsequent instruction.
