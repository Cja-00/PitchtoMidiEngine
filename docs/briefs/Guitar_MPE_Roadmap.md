# Guitar to MPE | Research and build roadmap

**Current scope is Phase 1 only.** Give Astra the standalone Phase 1 brief. This roadmap records the initial priorities and a concrete starting experiment. Astra should refine the sequence where the evidence warrants it.

## What would make this playable?

A picked line should feel immediate. A ringing chord should keep its quieter voices. Moving from one to the other should leave held notes intact. These goals can conflict. Compare how many intended notes arrive in time, how many extra notes sound and what happens to notes already ringing.

**First decision** — How much of the problem can one causal polyphonic tracker solve with good note decisions? A comparison with a single-note specialist will show what speed might be gained. A comparison with a chord specialist will show what accuracy might be gained. Pay for automatic switching only when that gap is musically significant and survives transitions.

## Proposed sequence

| Phase | Work | Evidence needed to move on |
| --- | --- | --- |
| 1 · Research and design | Survey techniques, audit latency claims, design the recording set and scoring, investigate MPE routing. | A short list of competing methods, defined tests, an integration probe and a costed first experiment. No plugin build. |
| 2 · Test tools and routing | Build a small streaming replay runner, reference labels, event capture and scorer. Separately send scripted expression through the intended host route. | Known-good traces score correctly. Deliberately late, wrong, missing and duplicate events are caught. An independent bend reaches the target synth, or the route failure and next alternative are documented. |
| 3 · Fixed baselines | Compare a fast single-note reference and at least two approaches that can resolve simultaneous pitches. Start with shared note decisions wherever practical. | Reproducible results by register and technique on the same clips. Explain representative failures from evidence to emitted MIDI. |
| 4 · Improve tracking | Vary harmonic modelling, noise estimates, attack confirmation, retrigger and release logic one at a time. Trial a learned component if the evidence supports it. | Measured improvements persist on held-out performances. The cost to soft attacks, C2 response and sustained notes is visible. |
| 5 · Playing context | Compare fixed settings, manual specialists, an ideal selector given the labels and a causal selector. Test a held bass under a fast line. | Keep the simplest option that meets playing needs. Automatic changes earn their place only if they improve mixed passages without disturbing active voices. |
| 6 · Playable plugin | Wrap the preferred engine, implement the proven MPE route and dry monitoring, then measure live performance. | The player can run a session without dropped audio, stuck voices or expression leaking to other notes. Dry mute and pass give identical events. |
| 7 · Musical controls and consolidation | Scope sustain, expression curves, presets, mode selection and automation. Repeat the benchmark against the older project and any proposed combination. | Every retained feature solves a demonstrated playing problem. Selected changes survive regression tests and a live comparison. |

The older project can join as soon as it becomes available. Do not wait for Phase 7 to compare it. If the integration probe fails, keep the detector experiments running while investigating another route.

## First experiment | Can it tell a partial from a second player action?

A strong low C can put energy at twice and three times its fundamental. With A4 at 440 Hz, C2 is about 65.41 Hz. Its ideal second partial is 130.81 Hz (C3) and its third is 196.22 Hz, very close to G3 at 196.00 Hz. A detector that emits notes for every peak may add voices. A blanket rejection of harmonic relationships may lose the real second note.

**Proposed recording card** — Use a clean mono DI, fixed gain, no pedals, compressor or noise gate. Keep the original level. Start each take with a quiet lead-in and finish with a clean stop and a few seconds of silence. String 6 is the lowest. Fingerings assume C2 G2 D3 A3 E4 G4.

| ID | What to play | What should come out |
| --- | --- | --- |
| N01 | Pick open string 6 alone. Repeat gently and firmly, near the neck and near the bridge. Let each ring. | One C2 (36) per attack. No C3 or G3 as the tone changes. |
| N02 | Play string 5 fret 5 alone, then string 4 fret 5 alone, with a gap. | C3 (48), then G3 (55). Establish that both can be heard in isolation. |
| N03 | Ring open string 6, add string 5 fret 5 softly after roughly half a second, then mute only string 5. | C2 holds. One C3 enters and leaves. The C2 does not retrigger. |
| N04 | Repeat N03 with string 4 fret 5. This time stop the bass first. | G3 enters independently and survives the loss of C2. |
| N05 | Pluck C2 and C3 together, then C2 and G3 together. Repeat with a slight roll and reversed attack order. | Two distinct voices for each pair. Score each actual attack time. |
| N06 | Touch the low string at the 12th fret to sound a natural harmonic, then play the ordinary open string after a gap. | Under a sounding-pitch policy, C3 then C2. Confirm this preference before treating it as a release requirement. |
| N07 | Hold C2 under repeated short G3s, let the last G3 ring, then resume a single-note line. | One bass attack, each intentional re-pick and no extra attacks caused by the change in texture. |

Record separate development and blind takes. Start with three repetitions per condition as a pilot. Use a fresh session for validation. The pilot reveals failure modes and cannot establish a reliable tail-latency estimate by itself. Preserve a note of the guitar, pickup, gain, tuning, sample rate and take. Label what was actually played, with uncertainty where needed.

**Controlled companion test** — Combine isolated C2 and upper-note recordings at known offsets and levels. Keep the original stems for timing checks. Compare the blend with real double-stops to catch behaviour the mixture misses. Run a second version with a weak bass fundamental. Never give the detector the separate stems.

**Decision rule** — Compare a simple harmonic score, iterative partial subtraction and a joint explanation of both pitches. Hold the event policy fixed initially. At matched false-note rates on development takes, compare timely upper-note recall and bass continuity on unseen takes. Reject any apparent improvement that comes only from silencing the quiet upper note. If pitch candidates are correct but the emitted notes are wrong, investigate confirmation and voice tracking next.

## Keep the comparison honest

- **Timing.** Score when the synth could first receive a note. A backdated onset estimate cannot undo an audible delay. Compare the fraction of all reference attacks correctly delivered by 10, 20, 30 and 50 ms as initial reporting points. These are diagnostic checkpoints, not pass marks. Include unmatched notes and wrong first guesses.
- **Failure replay.** Save the original clip, expected notes, actual event trace and settings for each important error. Identify whether the candidate was missing, a tracked voice was lost, the decision was late or the host dropped expression.
- **Fair comparisons.** Tune on development takes with a similar search budget. Freeze versions and settings. Report held-out results per playing style. Refresh the holdout if repeated inspection turns it into tuning data.
- **Old project.** Feed it the same dry files and capture timestamped output with an independently measured routing offset. Compare end to end first. Swap one component at a time only when both implementations expose compatible data. Keep the unmodified originals as controls.

## Test the synth route before trusting it

Send two overlapping notes on separate MPE member channels. Hold the first steady while the second bends up two semitones, then move the first while holding the second. Release the bent voice and immediately reuse its channel for an unbent note. Check source events, received expression and the synth audio for shared bends or inherited pitch. Repeat through the intended host path and an independent reference route. Confirm matching bend ranges and disable synth effects that obscure pitch.

[Ableton documents channel merging during internal track routing](https://help.ableton.com/hc/en-us/articles/209070189-Accessing-the-MIDI-output-of-a-VST-plug-in). [Live also supports MPE](https://help.ableton.com/hc/en-us/articles/360019144999-MPE-in-Live-FAQ). Verify the exact plugin, host version, track configuration and target synth before committing to a transport. If expression is lost, evaluate a dedicated MIDI port into an MPE-enabled input and measure its added delay.

## Decisions for later play tests

| Decision | What to try before committing |
| --- | --- |
| Sustain | Compare natural tracking, pedal-held notes and a chord latch. Decide how to release old notes while playing over them. |
| Playing modes | Compare one stable default, manual lead or chord settings and automatic adaptation. Check whether a footswitch is useful. |
| Expression | Test velocity response, pitch stability, bend range and continuous versus rearticulated slides. Add pressure or brightness only where a mixed DI supports a useful mapping. |
| Presets | Separate guitar input calibration, tracking preferences and synth-specific output settings. Check what should change while notes are held. |
| Pitch range | Verify low C2 and the highest fretted note plus bends. Define wider instrument profiles after measuring latency and false triggers. |
| Monitoring | Verify unity dry pass, silent dry mute and click-free switching with identical event logs. Decide separately whether players want delay alignment. |
