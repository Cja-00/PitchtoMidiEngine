# 03 · Engine boundaries, voices and delivery

**Proposed contracts, Phase 1.** These describe observations that different implementations should be able to exchange. They do not choose a language, framework, plugin format, inference library or thread layout. [Evidence](01-research.md) · [Replay and scoring](02-benchmark.md) · [Phase plan](04-roadmap.md)

## Signal and data flow

~~~text
One clean mono DI ──┬── unprocessed dry path ── ramped unity / mute ── audio out
                    │
                    └── causal conditioning ── timed evidence ── voice association
                                                    │                    │
                                                    │              event decisions
                                                    │                    │
                                                    └── trace     semantic events
                                                                         │
                                                             output adapter / sink
                                                                         │
                                                            destination capture
~~~

The split precedes any dry control. Analysis never reads the output buffer after it has been attenuated. For in-place processing, preserve the original samples needed for both consumers first. DI Pass returns the original samples at unity, DI Mute returns zero after the ramp. Use a short sample-continuous gain ramp (trial 5 ms, resume from current value on reversal). No ramp on the analysis feed. Host bypass, delay compensation, stereo mappings and whether to align dry monitoring are separate integration choices.

### Minimum exchange fields

Use source-rate samples on a monotonic run clock, a stream epoch after resets, explicit nulls for unavailable fields and sequence numbers for ties. No required shared objects or binary interface. All optional diagnostics can be tapped outside the audio thread. String hints are hypotheses inferred from the mixture.

| Boundary | Minimum payload | What is replaceable or forbidden |
| --- | --- | --- |
| Source → conditioning | Epoch, first sample, frame count, rate, mono samples, discontinuity and config version. | Immutable input, no score, future samples, reference context, stems or dry state. |
| Conditioning → analysis | Time-aligned analysis samples, gain and clipping flags, noise estimates and validity, sample mapping and filter delay, latest source index read. | First control is identity. Compare DC removal and noise handling independently. High-pass, hum rejection and adaptation must preserve C2. |
| Analysis → hypothesis selection | Observation span and hop, latest dependency `u`, candidate ID and fractional pitch in Hz or MIDI with units, salience and validity. Supply partial indices, strengths, phase, band novelty, periodicity and uncertainty when present. | Multiple candidates per nominal pitch allowed. Stable peak IDs link shared partials. A missing cue is unknown, not a zero-valued measurement. |
| Hypothesis selection → tracker | Supported pitches, local energy, evidence score and scale, residual improvement, shared/independent support, alternatives and observation stamp. | Direct, greedy, joint or learned. Same held-state snapshot **from the previous hop**. No reference count. A neural system may enter here with per-pitch activity. |
| Tracker → decisions | Voice ID, state, current/predicted pitch and slope, amplitude, confidence history, competing association, attack and last-support times, evidence references and release/re-pick flags. | One owner of identities and one commit point. A voice may remain tentative without a MIDI channel. |
| Decisions → adapter | Epoch, monotonically ordered sequence, On/Off/Pitch/reset, stable voice ID, anchor key, current absolute pitch, normalized attack velocity, timing and reason. | No host channels in tracking. Optional pressure/brightness only with explicit validity. Preserve initial fractional tuning. |
| Adapter → destination | Source sequence, port/bus, ID→member or noteId map, actual payload, range, requested offset, legal delivery, send result and receipt where observable. | MPE, native per-note formats or capture only. Never conflate queue insertion with receipt. |

**Timing.** Propagate the greatest input dependency through filters, normalization, model context, voice history and policy. Carry estimated onset `o`, inclusive latest input `u`, block end `b`, decision ready `a` and earliest legal delivery `d` in the [benchmark clock](02-benchmark.md#exchange-contract). The reference `r` is joined only for scoring. Keep host sample offsets, observed monotonic timestamps and destination audio `z` alongside these. Map clocks using measured markers and flag drift. A backdated estimate may annotate a trace. It never schedules an event into a past block.

A monolithic system can bypass all internal boundaries and output timestamped native events or captures. Compare identical inputs at the same observable endpoint first. The richer contracts are diagnostic opportunities, never a requirement for entry.

## Voice and note decisions

### Association and lifecycle

1. Predict a short continuation from each held pitch and recent slope. Match candidates to voices in a bounded one-to-one assignment with alternatives for birth and temporary loss. Trial costs increase with pitch-prediction error in cents, discontinuous partial motion, unexplained level jumps and incompatible attacks. Reduce pitch penalty for coherent motion. Compare against simple nearest pitch. A single candidate cannot maintain two confident distinct voices. Retain shared peaks as shared evidence without double-counting their full energy.
2. **Tentative.** A proposal gets an internal ID and observation history. Confirm via new evidence and persistence. Discard if unsupported, with reason recorded. Never allocate a sounding member for a guess. On confirmation choose the nearest valid MIDI key once, attach initial tuning and velocity, allocate a member and emit exactly one On.
3. **Active.** Update fractional pitch relative to the original anchor. A smooth oscillation is vibrato. Coherent directional motion and return without new excitation is a slide or bend, even across semitone boundaries. Allow a short uncertain interval with bounded extrapolation, then hold the last reliable pitch. A new independent track with evidence for the old one remaining is overlap. A transient on the same pitch plus a local energy restart may require Off then a new ID and On. A distinct stable legato step with a discontinued old trajectory may trigger replacement even without a pick. Test it separately from glides.
4. **Releasing.** Loss of support enters a grace interval, still owning the same ID and member. Recovery without a fresh attack cancels release silently. An abrupt mute with broadband damping may justify a shorter interval. A tail below the release threshold for the grace interval sends one Off, retires the ID and frees the member subject to reuse rules. Count failures when sympathetic resonance prolongs a voice. Bound loss time even when confidence oscillates. A new attack can close a releasing predecessor before its grace expires.
5. **Ambiguity.** At unison or crossing keep alternatives and continuity of already sounding IDs. Avoid speculative duplication without independent attack evidence. On separation resolve with motion history where possible. Flag unresolved identity and count coverage. Mono audio may be consistent with different string assignments or intentions. Six strings are a useful initial concurrency cap, not proof of string identity.

Estimate attack velocity from calibrated, attributable early energy or fitted amplitude rise with a monotone compressed mapping. Freeze it at commit. Do not wait for the entire sustain, use total chord loudness for each note or equate model confidence with force. Test soft/firm ranks and velocity saturation on the same pitch. Pressure and brightness could be derived from amplitude and spectral tilt **only** if changing a neighbour leaves them usable. Leave them disabled in the base experiment.

### One-variable decision trials

Start with one frozen evidence source, candidate cap, policy and event allocator. Use a documented raw score scale or a fixed monotone calibration per source fitted on development only. A provisional base has one fixed support threshold, two consecutive qualifying hops for onset, the same threshold for retention, 20 ms release grace and no required pick cue. Base retrigger requires returning below support then renewed evidence. Keep per-hop and emitted traces. Replay the same evidence for policy-only ablations, then rerun the closed loop to measure held-state feedback. Reset to the base for each row before combining winners.

| Change alone | Test and causal definition | Failure that outweighs a gain |
| --- | --- | --- |
| No input gate | Keep evidence and event decisions running everywhere. Compare adding a fixed broadband RMS floor at candidate admission only. Log suppressed candidates. Also inspect raw proposals with no event threshold as a diagnostic. | Input silencing hides noise at the cost of soft notes or suppresses releases. |
| Noise-relative threshold | Replace the absolute floor with margin over a past-only robust quiet-level estimate. Initialize explicitly, update slowly in credible quiet, freeze through attacks. Test cold plug-in during a sustained note. | Floor learns the bass or pumps after gain changes. |
| Per-band margin | Replace global margin by noise-relative support local to proposed partials. Keep threshold count fixed. | Hum dominates low bands, upper energy triggers subharmonics. |
| Attack or change | Compare energy rise, positive spectral flux and frequency-neighbourhood flux individually as onset bonuses with a persistent soft-entry path. | A click or a bend starts several voices, or quiet attacks now require a click. |
| Periodicity | Add local periodicity support only to an isolated or residual candidate. Stress actual intervals and weak fundamentals. | Whole-mixture periodicity suppresses a genuine second pitch. |
| Persistence | Sweep one, two and three qualifying hops with the same threshold. | Extra wait loses staccato notes or one-hop guesses chirp. |
| Hysteresis and release | First lower only the retention threshold. Separately test 8/20/40 ms grace, then a mute-specific exit. | Tails hang, releases chatter or bass cuts out before the upper stops. |
| Residual support | Add only the gain in fit from a new voice over the predicted held-only mixture. Include a slowly changing bass envelope in both arms. | True octave is explained away or a changing pluck spectrum fabricates a voice. |
| Re-pick | Permit a second local transient with renewed pitched energy without requiring silence. Separately test a brief pitch-local refractory period. | Vibrato restarts, rapid alternate picking merges or one re-pick produces two attacks. |

### Worked lifecycle and diagnosis

This is the invented [N03 arithmetic example](02-benchmark.md#worked-record--invented-for-arithmetic-only), with an illustrative 96-sample hop at 48 kHz.

| Input evidence and decision | State and output |
| --- | --- |
| C2 attacked at 24000. Multiple partials persist. C3 candidate initially shares the even series with no independent change. | Confirm v7 at `u=25535`. On 36 delivered at 25600 on member 2. Keep the C3 alternative silent. |
| The second partial grows alone. Held-only fit changes its envelope without a local multi-partial attack. | Keep v7. Log the rejected candidate and competing improvement. No new On. |
| Actual higher attack at 48000. Several even partials change together with a local transient while other bass partials persist. | Tentative v8 first qualifies at 48863. Recheck at 48959, ready 48984, deliver On 48 at 49024 on member 3 with velocity 42. v7 is neither re-picked nor retuned. |
| Upper mute at 72000. Its incremental evidence disappears while the bass still explains some C3 energy. | Release v8 only. Off at 73024 after loss grace and scheduling. No duplicate v8 from the surviving second partial. |
| Bass mute at 96000, then silence. | v7 releases, Off at 97024. Both member lifetimes close. |

For a phantom at the second row retain a bounded ring of input context or an immutable clip reference, exact settings and build, frame bounds, peaks and partial ownership, candidate rankings including pruned entries, held-only vs added fit, band floors, onset/periodicity, thresholds crossed, assignment alternatives, state transition reasons, velocity, context weights, queue depth, ID/member mapping, actual bytes/events, receipts and synth trace. Mark missing diagnostics. First check raw coverage, then attribution, ID, decision time and route in that order. Save a case where the real upper was missed as the paired counterexample.

## Playing context is an experiment

Run this only after a fixed baseline and policy ablations. Context can be a line, sustained texture, their overlap or uncertain.

| Arm | Information and control |
| --- | --- |
| Fixed | One development-selected compromise for every passage. |
| Manual | Same engine with lead or chord parameters selected in advance by the player. Test each across whole clips, then timestamped player changes with real reaction time. |
| Reference selector | Apply the same two presets using annotated context boundaries. Offline diagnostic for available headroom, including switch cost. No access to note pitches or future output quality. Keep mixed spans explicit. |
| Causal selector | Same parameter sets, only past/current audio. Start fixed, compare on identical transitions. No reference labels in engine. |

Trial cues are pick density over trailing 150/500 ms, attack sharpness, spectral sparsity and persistent energy in several independent partial families after accounting for one strong string. Cross-check held and changing energy directly in the audio. A detector's count of active notes can create positive feedback. Exclude it as a selector input. Inject false candidates with unchanged audio and require the acoustic selector to stay unchanged.

Start with normalized context confidence from development. As trial settings, require >0.75 for 60 ms to enter a specialist, <0.45 for 100 ms to leave, minimum residence 150 ms. Hold briefly when unsure, then return smoothly to fixed. Blend comparable thresholds over 30 ms first. Compare hard change with the same hysteresis only if the endpoints help. Do not blend raw uncalibrated model scores or MIDI streams. A fast line over ringing bass should allow quick *new* attacks while held voices retain their prior release and motion policy.

Latch per-voice rules through release, preserve tentative history or resolve explicitly, and never restart the allocator. Switching alone must produce no On, Off, anchor change, channel change or pitch jump. Charge detection lag, wrong-mode time, switches/min, duplicate births, missed entries, pitch steps, induced cuts, CPU and any parallel warmup. Compare ±250 ms around changes and the remainder. Reject adaptation if even the reference selector adds little, live improvement disappears on unseen transitions, held notes suffer, or compute/playability loses. A second running engine needs a separate measured justification and one shared commit owner.

## Real-time limits

- Size audio histories, transforms, association scratch, model state, event buffers and trace rings at preparation. Bound candidates, iterations and work per hop across all block sizes. No audio-thread allocation, blocking synchronization, file/network I/O, logging formatting or model loading. Flush diagnostics on a non-critical path and count lost records.
- Use sample-indexed state independent of callback partition. Apply immutable settings changes at known boundaries. If a worker is needed, cap queues and deadlines, measure actual availability and reject stale epochs. Never wait on a worker or pretend late evidence arrived earlier. Compare with single-thread cost first.
- Preserve Off/reset capacity ahead of modulation. Coalesce redundant pitch updates only per voice without crossing lifecycle boundaries. If saturated, reject a new tentative birth before stealing a held voice. Record overflow, active IDs and any dropped events. On desynchronization request explicit release and resynchronize at the next safe opportunity. A failed host write is a delivery error.
- Stop, seek, loop discontinuity, sample-rate change and source loss require a defined epoch policy. For the probe, release active notes once, neutralize owned members safely, invalidate pending work, reset analysis and log unavailable delivery opportunities. Test restart and free-running input while transport is stopped. Do not assume callbacks continue after unload. Verify recovery at the recipient.

## Transport evidence

**All routes below are unverified on the target machine.** Windows and Live 11 are provisional. No assumption that a VST3 audio effect will expose the right output in a given build.

| Primary source | Established capability | Remaining question |
| --- | --- | --- |
| [MIDI Association, M1-100-UM v1.1](https://midi.org/mpe-midi-polyphonic-expression), [specification copy, §§2.2–2.4 and 3](https://community.vcvrack.com/uploads/short-url/d96VkDiPYCVqyBTk2JOjzv82oAJ.pdf), [controller table](https://midi.org/midi-1-0-control-change-messages) | MIDI 1.0 MPE groups a manager and members. RPN 6 configures the zone. RPN 0 sets pitch sensitivity. Initialize used controls before On. A released voice should ignore further member bends. | Does the receiver accept setup, honour range, ordering and release isolation? |
| [Steinberg MIDI mapping](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/About%2BMIDI/Index.html), [3.6.12 legacy output](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Change%2BHistory/3.6.12/LegacyMIDICCOutEvent.html), [ivstevents.h](https://github.com/steinbergmedia/vst3_pluginterfaces/blob/4f547e8e102b47de4a8b8aaf343c73b700786372/vst/ivstevents.h#L31-L185), [ivstnoteexpression.h](https://github.com/steinbergmedia/vst3_pluginterfaces/blob/4f547e8e102b47de4a8b8aaf343c73b700786372/vst/ivstnoteexpression.h#L41-L127) | An output event bus can carry offset-stamped notes and legacy controller output including pitch bend. Native tuning expression targets a noteId after Note On. Input controller mapping is a separate interface. | Which representations does this host accept from an effect, remap and deliver? Neither wrapper support nor a synth's input capabilities settle this. |
| [Live 11 manual §§11.5–11.6](https://www.ableton.com/en/live-manual/11/editing-mpe/), [release notes, MPE Editing](https://www.ableton.com/en/release-notes/live-11/), [MPE FAQ](https://help.ableton.com/hc/en-us/articles/360019144999-MPE-in-Live-FAQ) | The manual explicitly covers MPE output from enabled plug-ins with MIDI outs, in addition to controller input. Zone settings govern output. [Zone configuration](https://help.ableton.com/hc/en-us/articles/4409113250322-MPE-Zone-Configuration) is documented for 11.1 onward. | Is source MPE mode selectable for the intended audio bus layout and does the receiving device see continuous per-note data? |
| [Ableton VST MIDI output guide](https://help.ableton.com/hc/en-us/articles/209070189-Accessing-the-MIDI-output-of-a-VST-plug-in) | Describes selection of a generator on a MIDI track and warns of ordinary channel merging between tracks. | The guide alone neither validates an audio-track source nor rules out host-managed per-note expression. Compare MPE enabled and disabled. |

### Detector-free probe for Phase 2

Use a scripted sender, event recorder and transparent receiving test instrument or instrumented receiver, independent of pitch detection. Test one path at a time. Log OS build, Live edition and exact 11.x build, bitness, device class, SDK and wrapper versions, bus activation, track inputs, monitoring, plugin modes, compensation, audio interface/driver, buffer and rate, destination version, patch, channel and pitch setup. Save a routing diagram or screenshots with the capture.

1. **Reference.** On a dedicated endpoint send MIDI 1.0 MPE directly to a known receiver outside the proposed track route. Capture sender output, receiver input and isolated synth audio. Establish the same synth/patch where possible. Also use a known-good MPE input into Live to isolate its receiver path. If the reference fails, resolve patch, range or receiver first.
2. **Internal route first.** On a Live audio track with monitored DI, test an audio-effect source with an active event output. Record whether Live offers MPE Mode on its device and exposes the device in the downstream MIDI track's lower `MIDI From` chooser. Select the source track and device, Monitor In, MPE enabled on source and destination. If missing, record that as a topology failure. Separately try a MIDI-track generator with audio side input if supported. It tests a different topology. Repeat with source mode off as a negative control and reload the saved set.
3. **Encoding A.** In VST3 test note On/Off with member channel and paired noteId, plus `kLegacyMIDICCOutEvent` for bend and supported setup messages, checking host acceptance and decoding against the [SDK helpers](https://steinbergmedia.github.io/vst3_doc/vstsdk/vsteventshelper_8h.html). Record event bus, sample offset and add result. Translate user channels 1–16 to index 0–15. No assumption of raw byte passthrough.
4. **Encoding B.** Independently try native note expression where supported. Use unique noteId, initial tuning in cents on On and subsequent `kTuningTypeID` events after On for the same ID. Normalized centre is 0.5 and ±120 semitones span the full range, so +2 uses `0.5 + 2/240`. Check supported type/range and actual sounding result. Avoid applying initial tuning twice. Do not send competing legacy bends on this run. Native expression is useful only if translated or consumed correctly.
5. **Capture.** Log semantic events before encoding, exact encoded sequence, receiver-side host events or decoded MPE and recorded synth audio on the same calibrated timeline. If the target synth cannot log, repeat with a logging receiver in the same slot and compare actual synth audio separately. Mark the observation gap. Check recorded clip lanes and replay too. Channel renumbering across a translating host is acceptable when voice pairing, timing and independent expression survive. A visible MIDI meter proves only activity.

**MIDI setup on an owned test endpoint.** Lower zone manager 1, members 2–7. On channel 1 select RPN 6 with CC101=0, CC100=6, then CC6=6. Configure ±2 semitones on the manager and ±48 on each member using RPN 0 (CC101=0, CC100=0, CC6=range, CC38=0 where used). Deselect RPN with CC101/100=127. Confirm matching receiver settings manually as well. Log any filtered setup and test manual preconfiguration separately. Do not reconfigure a zone mid-note. Keep manager bend centred. Initialize each used member control before On, pitch centre 8192 for unbent notes. If testing pressure or CC74, initialize them to patch-appropriate values too. For member range R, trial bend word `clamp(round(8192 + 8192 × semitones/R),0,16383)`. +2 at R=48 is 8533, −1 is 8021. Verify LSB/MSB order and receiver scaling. Test an intentional mismatch once as a negative control, then restore.

**Script.** Time in ms relative to first attack, stamped in source samples. Use a dry polyphonic sine-like patch at A4=440 Hz, minimal attack, no unison, glide, FX or modulation. Set enough voices. Repeat with long release. Keep velocity fixed at 96, issue bend ramp updates every 5 ms including endpoints.

| Time | Source command | Expected audio and state |
| ---: | --- | --- |
| −500 | Configure zone/ranges, clear own previous state. | Silence, no pending members. |
| 0 | Centre 2, On A = C4 (60, 261.63 Hz). | A alone. |
| 200 | Centre 3, On B = E4 (64, 329.63 Hz). | Both steady. |
| 400–600 | Bend B +2 semitones, hold there. | B reaches F♯4 (66, 369.99 Hz), A unchanged. |
| 800–1000 | Bend A −1 semitone, hold. | A reaches B3 (59, 246.94 Hz), B still bent. |
| 1200 | Off B on 3, centre 3, On C = A4 (69, 440 Hz) on 3, in that order. | No inherited pitch or jump in B's tail. A stays flat by one semitone. Repeat with one-sample and one-block reuse gaps. |
| 1400–1600 | Return A to centre. | C stationary, A returns to C4. |
| 1800, 2000 | Off A then Off C. | Correct releases, silence after expected tail, all allocations free. |

Repeat a pre-bent attack, swap member roles and transpose the pair. Test stop/seek mid-bend, loop wrap, reset, panic, unload/reload and subsequent first unbent attack. Inject an output rejection in a controlled receiver. Verify explicit Offs before reuse, no orphan notes, old queue replay, stuck pedal or surprise zone reset. Prefer a free, least recently released member in normal use. Immediate reuse is deliberately adversarial.

**DI check.** Feed the same nonzero dry loop under the script with Pass, Mute and mid-note toggles, including reversal during a ramp. Null steady Pass against input after known path alignment and require zero steady Mute. Compare transitions to the declared ramp, inspect sample discontinuities and audition clicks. Input analysis tap hashes, note events, sequence and source offsets must match exactly. Compare external timing within measured jitter. Repeat with a real detector at wrapper integration. Test host bypass separately and record whether processing stops.

**Pass evidence.** Save repetitions at both sample rates and small/large buffers. Require three matched lifetimes, correct independent bend signs, stable neighbour and reset, no dropped releases or residual state. Compare pitch plateaus in the central 100 ms against direct reference (trial ±5 cents, also report ramp error and lag), onset/Off order, latency and jitter. Report missing or coalesced controller points. Verify by ear on both patches. A listener must be able to hear the two independent movements. Treat incomplete captures as inconclusive.

### If internal delivery fails

1. First retain a working internal encoding or supported alternate track layout if it passes the same test. Document dry monitoring and recall limitations for a side-input generator.
2. Try a dedicated Windows virtual MIDI port from an isolated sender or companion into an MPE-enabled Live input ([Ableton virtual bus guide](https://help.ableton.com/hc/en-us/articles/209774225-Setting-up-a-virtual-MIDI-bus)). Use a one-way route, prevent feedback and duplicate internal monitoring. Check port availability, driver, permissions, multi-instance isolation, scheduling jitter and project recall. Keep OS sends off the audio thread.
3. Try a separate synth host or external MPE instrument with direct MIDI and audio return. Measure interface buffering, clock drift, controller bandwidth and monitoring complexity. This can validate the engine even if Live cannot forward the stream.
4. An integrated synth or private bridge changes the product and interoperability. Consider only after reviewing the failures. Ordinary merged-channel MIDI can be a diagnostic control, never a successful MPE result.

## Older project

As soon as available, preserve the original binary/project, settings, patch and version as a control. Drive it and the new system with the same timed mono input, level, reset, warmup and transport. Compare default and equally budgeted calibrated configurations separately. Capture raw output before and after any common route where possible. Use independent start/end markers to measure capture offset, jitter and drift, never derive alignment by sliding its notes against the references.

Translate observed events to the [exchange contract](02-benchmark.md#exchange-contract). Record unknown state honestly and report only metrics observable on both. If only audio is available, use the same neutral patch and report audible timing and listening separately from event precision. If interfaces later permit it, replay one component's immutable candidate trace through the other's policy or send a common semantic stream through each adapter. Check units, confidence calibration, timestamp provenance, resets, pitch range and ID lifetimes first. Change one boundary per comparison, test each original and the combination on fresh paired takes, and include conversion cost. No source access, shared language or framework is assumed.
