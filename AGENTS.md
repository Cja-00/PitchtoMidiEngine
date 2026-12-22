# PitchtoMidiEngine working agreement

## Purpose

Build a playable live guitar-to-synth instrument from one ordinary clean **mixed electric guitar DI**. Fast staccato, quiet notes over sustained bass, accurate releases, ringing chords and independent bends must coexist within a performance. A false start is audible even if the estimate is corrected later. Protect genuine octaves and fifths while reducing overtone triggers.

- Use **multi-F0** for simultaneous pitch estimation and **MPE** for MIDI Polyphonic Expression. Prioritize attacks, releases, velocity and continuous per-note pitch. Keep velocity separate from confidence.
- Support New Standard Tuning, low string 6 through high string 1. C2 G2 D3 A3 E4 G4 = MIDI 36 43 50 57 64 67 at A4 = 69 = 440 Hz. Low C2 (65.41 Hz) is mandatory. Document pitch names, MIDI numbers and Hz. Test high frets and bend headroom independently from gain sensitivity.
- Keep per-string audio, scores, annotation context and future samples out of mixed-input detection. Reference-only channels may help label. Hexaphonic input is a separate research question.
- Analyze before dry switching. DI Pass is unity, DI Mute silences only dry audio. Switch click-free with identical analysis and events. Treat host bypass separately.

## Start and stop by phase

Read the user's current request and inspect repository state, including untracked briefs. Respect existing work. Read the [task brief](docs/briefs/Astra_Guitar_MPE_Phase_1.md) and [original roadmap](docs/briefs/Guitar_MPE_Roadmap.md) for the founding constraints. Consult the [phase plan](docs/04-roadmap.md), [evidence](docs/01-research.md), [benchmark](docs/02-benchmark.md) and [architecture](docs/03-architecture.md) before changing the relevant area.

Work within the phase the user has authorized. A backlog or an exit criterion does not start the next phase. Phase 1 is documentation only. No scaffolding, detectors, dependency installation, dataset acquisition or training in that phase. Phase 2 proves replay, scoring, references and transport with scripted events. Phase 3 compares fixed baselines. Subsequent phases improve tracking, test context, integrate a playable plugin, then consolidate musical controls.

At each review report evidence against exit criteria, changed files, checks actually run, remaining risks and decisions that affect the next step. Distinguish proposed, published, derived and measured results. Update the relevant documents when evidence changes a decision. Stop at the authorized boundary.

## Engineering principles

- Preserve separable evidence, attribution, stable voice IDs, note decisions and transport. Permit direct end-to-end comparisons with opaque systems. Keep the research engine independent of hosts and frameworks. Windows, Live 11 and VST3 are provisional integration candidates.
- Prefer the simplest measured solution. Compare one change at a time with frozen controls. Specialist modes, learned components and switching must earn their cost on mixed passages without disturbing held IDs, channels or bends.
- Use source sample indices and explicit availability. Charge lookahead, buffering, confirmation, conversion and queues. Never backdate delivered events. Keep enough diagnostics to explain a bad note from input to synth.
- Bound real-time work and storage. Prepare outside the callback. Avoid allocation, blocking, I/O and unbounded searches on the audio thread. Handle overload, discontinuities, releases and stale work explicitly.
- Check code, dependency, model and dataset terms separately. Cite primary evidence with versions and paths. Keep recordings, weights and local captures out of commits unless explicitly intended and cleared. Preserve the older implementation unchanged for comparison when available.

## Verification when applicable

Follow the benchmark for any claim about performance. Separate development and fresh holdout takes before tuning. Group stems and derivatives with their source. Freeze inputs, settings, seeds, builds, hardware and labels. Preserve representative failures, including the audio reference, expected notes, actual trace, timing and reason.

- Check golden and deliberately broken traces, prefixes with different futures, 44.1/48 kHz, fixed and variable 32–256 sample blocks and varied onset offsets. Test reset, silence, overload and repeated runs.
- Pair C2-only negatives with genuine C2+C3 and C2+G3, both release orders, quiet attacks, short repeats, ringing transitions, dense chords, neighbour bends, noise and gain changes. Test the upper range and independent motion.
- Report timely correct deliveries over **all** intended attacks alongside false triggers, misses, matched median/p95, continuity, releases, pitch error, CPU spikes, missed deadlines and memory. Compare at similar false-trigger and compute budgets. State sample counts and uncertainty.
- Verify routes at sender, receiver and audio. Check range agreement, independent bends, channel reuse, stuck voices and dry parity. Distinguish detector timing from scheduling and synth response. Use blind listening and live play before setting product thresholds.
- Use documented project commands as they become available. For documentation changes check paths, references, arithmetic and scope. State which tests could not be performed and why.
