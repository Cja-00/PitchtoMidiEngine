# Project handoff — Guitar-to-MIDI engine integration

## 1. Background and objective

I have been independently developing another polyphonic guitar-to-MIDI engine in a separate project. That project has progressed through multiple research phases, algorithm experiments, real guitar performance benchmarks and working VST3 prototypes.

I now want you to investigate that work alongside our existing implementation and determine how we can combine the strongest elements of both projects to produce a superior guitar-to-MIDI engine.

**Preserve our existing work as an independent reference.** Compare the implementations under equivalent conditions before deciding which mechanisms to adopt.

## 2. Repository and documentation

The complete handoff is available on GitHub.

- **Repository** — [Cja-00/PitchtoMidiEngine](https://github.com/Cja-00/PitchtoMidiEngine)
- **Branch** — `main`
- **Engine reference commit** — [`e5ef18e8ddc59e05bf389bee02d46d4fdd02407b`](https://github.com/Cja-00/PitchtoMidiEngine/tree/e5ef18e8ddc59e05bf389bee02d46d4fdd02407b)

Clone the repository into a separate reference directory within our workspace. Preserve the original implementation unchanged. This prompt was added after the engine reference commit. Keep the prompt available while using that commit for the comparison.

Start by reading these documents in order.

| Document | Purpose |
| --- | --- |
| [Integration guide](integration/README.md) | Building and embedding the engines |
| [Engineering handoff](docs/45-integration.md) | Key findings, failure cases and integration recommendations |
| [Architecture](docs/03-architecture.md) | Signal processing, voice tracking and event design |
| [Benchmark protocol](docs/02-benchmark.md) | Measurement methodology |
| [Research](docs/01-research.md) | Algorithm families and supporting evidence |
| [Clarity validation](docs/39-v0.5-validation.md) | Version 0.5.0 results |
| [Focus research](docs/40-v0.6-research.md) | Version 0.6.0 experiments and rejected approaches |
| [MIDI Guitar 3 comparison](docs/41-v0.5-vs-midi-guitar.md) | Commercial benchmark |
| [Focus verification](docs/43-v0.6-verification.md) | Final comparative evidence |

Consult the earlier development logs when investigating specific mechanisms.

## 3. Engines available for integration

### v0.5.0 — Clarity

This is the preferred reference implementation from the other project.

Clarity performed well in several areas during development.

- Fast picking and repeated-note articulation.
- Quiet notes entering over sustained bass.
- Polyphonic chord recognition.
- Independent voice tracking and release decisions.
- Low-frequency pitch estimation.
- Continuous per-note pitch expression.
- Improved separation of genuine attacks from existing harmonic content.

The player reported substantial improvements over previous versions, particularly during playback of fast passages.

Its remaining weaknesses include occasional harmonic triggers during sustained low notes, difficult chord transitions and some excessively long releases.

### v0.6.0 — Focus

This experimental development of Clarity adds several mechanisms.

- Harmonic ownership and attribution.
- Residual attack detection.
- Prediction of existing chord content.
- Distinguishing genuine second strings from changing overtones.
- Two-string continuity.
- Re-pick identification.
- Independent damping and release decisions.

Use the **corrected `v06-fix` implementation** provided by the integration exporter. An earlier experimental build had a sustained-note continuity defect.

Focus demonstrated meaningful improvements in some areas and regressions in others. Evaluate its individual mechanisms before adopting them wholesale.

## 4. Important findings from previous development

### Harmonic suppression

One of the hardest problems is distinguishing a genuine additional note from an overtone of an existing note.

A sustained C2 produces harmonic energy close to C3 and G3. Suppressing those pitches indiscriminately destroys legitimate polyphony.

The promising approach is to model what the existing voice can already explain and investigate the remaining independent evidence.

Focus reduced false starts of a different pitch while low C was sounding from **12 to 1 across 480 controlled conditions**.

However, genuine quiet G3 detection at −15 dB regressed from 130 to 110 successful starts by 80 ms out of 192.

Any proposed improvement must address both sides of this trade-off.

### Chord-to-lead transitions

Predicting the contribution of an existing ringing chord improved clean first-note detection within 30 ms from **22/192 to 82/192** in controlled transition tests.

This is a particularly promising area for integration.

### Latency and buffering

Buffer size had a substantial effect on scheduled delivery. Across 367 fast development attacks, both recent engines achieved the following results.

| Buffer at 48 kHz | Clean correct attacks within 30 ms |
| --- | ---: |
| 64 samples | 365/367 |
| 480 samples | 214/367 |

Separate detector latency, processing time, host scheduling, audio-interface buffering and synthesizer response throughout development.

### Attack and release behaviour

Correct pitch recognition alone does not guarantee a playable instrument. Check for these problems even when the pitch is correct.

- Starting too late.
- Triggering twice.
- Merging with a subsequent pick.
- Ending prematurely.
- Continuing after the string has been muted.
- Losing its original voice identity.
- Bending another note unintentionally.

Treat these as separate engineering problems.

Both engines also exhibit a late bass release of approximately 374–378 ms in one [eight-second synthetic C2/G3 test](integration/pairs.json). Retain this as a regression case. The reproduction test checks whether the recorded result recurs. The strict musical check reports the late release as a failure.

### Commercial comparison

The previous project benchmarked Clarity against the installed Jam Origin MIDI Guitar 3.0.84 demo. The first scheduled pass used 433 intended attacks at the original saved settings.

| Metric | Clarity | MIDI Guitar 3 |
| --- | ---: | ---: |
| Clean attacks within 30 ms | 382 | 173 |
| Correct attacks within 80 ms | 431 | 369 |
| Missed attacks | 2 | 64 |
| Extra starts | 11 | 900 |
| Median matched delay | 15.7 ms | 29.9 ms |

These results depend on gain, configuration and previous exposure to the development recordings. At −24 dB attenuation, MIDI Guitar 3 performed better on timely clean attacks.

Use MIDI Guitar 3 as an external reference where available. Avoid assuming that either project has established commercial superiority.

## 5. Musical and technical requirements

The ultimate goal is a highly playable guitar-controlled polyphonic synthesizer using one ordinary clean, mixed electric guitar DI.

The engine must handle these playing techniques and performance requirements together.

- Fast staccato and alternate picking.
- Complex sustained chords.
- Rapid string crossings.
- Quiet notes over louder sustained notes.
- Repeated attacks at the same pitch.
- Independent bends, slides and vibrato.
- Natural velocity response.
- Accurate damping and note releases.
- Reliable rejection of harmonic and noise triggers.
- Low and predictable real-time processing cost.

Support New Standard Tuning at A4 = 440 Hz.

| String | Pitch | MIDI | Frequency |
| --- | --- | ---: | ---: |
| 6 | C2 | 36 | 65.41 Hz |
| 5 | G2 | 43 | 98.00 Hz |
| 4 | D3 | 50 | 146.83 Hz |
| 3 | A3 | 57 | 220.00 Hz |
| 2 | E4 | 64 | 329.63 Hz |
| 1 | G4 | 67 | 392.00 Hz |

Low C2 tracking is mandatory.

Preserve multi-F0 estimation, stable voice identities and MPE output. Keep velocity independent from confidence.

Analysis must occur before dry audio monitoring is switched between Pass and Mute.

## 6. How to approach integration

### Stage A — Understand both projects

Inspect our existing implementation completely before modifying it.

Compare the two projects across the following areas.

- Input conditioning.
- Pitch estimation.
- Spectral and waveform analysis.
- Harmonic attribution.
- Attack detection.
- Pitch confirmation.
- Polyphonic voice tracking.
- Rearticulation.
- Release detection.
- Velocity estimation.
- Bend tracking.
- MIDI and MPE generation.
- Computational cost.
- Real-time safety.

Identify overlapping techniques, complementary approaches, fundamental differences and opportunities for improvement.

### Stage B — Establish independent baselines

Build and run the imported engines independently. Follow the [standalone CMake instructions](integration/README.md#build-a-standalone-detector). For other build systems, run the source reconstruction commands from the reference repository root.

```bash
python -B integration/export.py 0.5.0 --out build-clarity-src
python -B integration/export.py 0.6.0 --out build-focus-src
```

The handoff also provides a standalone CMake integration target and a [minimal C++20 example](integration/example.cpp).

**Important implementation detail.** Select `pitch::Model::Coupled` explicitly. Default-constructed options select the legacy model. Keep the two exports in separate builds or processes because they define identically named types with different layouts.

Establish four comparison arms where available.

1. Our existing engine.
2. PitchtoMidiEngine v0.5.0 Clarity.
3. PitchtoMidiEngine v0.6.0 Focus.
4. Jam Origin MIDI Guitar 3.

Use identical input material, sample rates, gain, buffer schedules and scoring wherever possible.

The original project excludes private recordings, commercial binaries and user presets from GitHub. Use our available recordings and the supplied synthetic generators. Identify any additional material required.

### Stage C — Design the integration architecture

Prefer a modular architecture that allows individual components to be exchanged and evaluated independently.

Investigate a processing structure along these lines.

```text
Mixed Guitar DI
       │
       ▼
Input Conditioning
       │
       ├── Spectral Analysis
       ├── Waveform / Periodicity Analysis
       ├── Transient Detection
       └── Existing Voice Prediction
                   │
                   ▼
         Candidate Pitch Evidence
                   │
                   ▼
       Harmonic Attribution and
          Residual Analysis
                   │
                   ▼
        Polyphonic Voice Tracker
                   │
                   ▼
      Attack / Hold / Re-pick /
          Release Decisions
                   │
                   ▼
       Velocity and Per-Note Pitch
                   │
                   ▼
             MIDI / MPE
```

Treat this as a proposed starting architecture. Let the comparative evidence determine the final design.

Investigate whether our existing engine can supply stronger evidence to the imported voice tracker, whether the imported harmonic prediction can improve our existing detector, or whether another combination is preferable.

Avoid blindly running multiple complete engines simultaneously. Any additional processing must earn its computational and latency cost.

### Stage D — Controlled hybrid experiments

Evaluate individual changes against frozen controls.

Use this initial priority order for the experiments.

1. Harmonic ownership and false-note suppression.
2. Quiet independent note detection.
3. Fast picking and repeated-note articulation.
4. Prediction of ringing chords during incoming attacks.
5. Low C2 detection speed and stability.
6. Independent note releases.
7. Bend accuracy and voice continuity.
8. CPU optimization and real-time reliability.

For each experiment, document the hypothesis, implementation, before-and-after measurements, regressions and decision to retain or reject it.

Preserve unsuccessful experiments and their findings so that we avoid repeatedly exploring the same dead ends.

## 7. Benchmarking principles

Include each of these measures in the benchmark.

- Clean correct attacks within 5, 10, 15, 20, 30, 50 and 80 ms.
- False triggers per minute.
- Missed attacks.
- Octave and harmonic errors.
- Duplicate triggers and merged repeats.
- Median and p95 latency.
- Early, late and hanging releases.
- Complete chord recognition.
- Independent pitch error in cents.
- Original voice identity retention.
- Velocity response.
- CPU load, processing spikes and missed deadlines.
- Memory usage and real-time safety.

Test both 44.1 and 48 kHz with multiple fixed and variable buffer sizes.

Keep development and fresh validation performances separate. Preserve causal processing and never backdate a delivered event. A false start is audible even when corrected shortly afterwards.

## 8. What I want you to do first

Begin by accessing the repository, reading the handoff documentation and inspecting our existing project.

Use the findings to complete the first review.

1. Build and verify the imported engines independently.
2. Produce a detailed comparison of all three research engines.
3. Identify the strongest concepts and implementation techniques from each.
4. Identify incompatible assumptions and potential integration risks.
5. Establish a reproducible comparative benchmark.
6. Recommend a specific integration strategy and prioritized development roadmap.

**Present your findings before making substantial architectural changes to our existing engine.**

The objective is to develop the best possible instrument by combining the strongest independently verified ideas from both projects. Preserve everything that already works, challenge previous assumptions and allow measured musical performance to guide development.
