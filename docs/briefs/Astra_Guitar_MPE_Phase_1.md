# Astra brief | Polyphonic guitar to MPE, Phase 1

Act as the research lead for a live guitar-to-synth instrument. Investigate how to turn one mixed guitar signal into reliable, independently expressive notes. Produce a research report, an executable-in-principle test plan and a bounded proposal for the first experiments. **Stop after planning.** Write documentation only. Do not scaffold a plugin, implement detectors, install dependencies, download large datasets, train models or start Phase 2.

## What the player needs

I want fast, clean staccato runs and complex ringing chords to work in the same performance. A quiet note picked over a loud sustaining bass must come through. A change in the bass note's overtone balance must not trigger a phantom synth voice. When I bend one note, the other voices should stay put.

I have a separate implementation that is currently unavailable. Work independently. My prior tests suggest that overtones and false note triggers are major problems. Treat that as a lead to investigate. Design the comparisons so we can later combine useful parts of both projects without assuming a shared language, framework or internal architecture.

- Assume one clean, ordinary electric guitar DI carrying all six strings. Per-string recordings may help establish reference labels. Keep those channels out of the mixed-input detector. A future hexaphonic path is a separate experiment.
- Support New Standard Tuning (NST). Assume C2 G2 D3 A3 E4 G4, low to high, with A4 = 440 Hz. Low C2 is mandatory. Use MIDI note numbers and Hz alongside octave names. Study the upper frets and bend headroom. Propose a configurable range that extends beyond standard guitar and test sensitivity to level separately. Leave the ultimate endpoints and other instruments open.
- Target live MIDI Polyphonic Expression (MPE) for synth control. Use “multi-F0” for estimating simultaneous fundamental frequencies. Prioritise correct attacks, releases, velocity and independent continuous pitch. Treat per-note pressure and brightness as research questions.
- In the eventual plugin, take the analysis feed before the dry output switch. DI Pass sends the dry signal at unity. DI Mute silences only that audio. Detection and event output must be identical in both states. Switching should be click-free. Host bypass is a separate behaviour.
- Use Windows and Ableton Live 11 as a provisional integration case. Investigate VST3 without committing to it. Keep the research engine host-independent.
- Sustain modes, presets, manual algorithm selection, automatic adaptation, expression mappings, GUI and framework choices remain open. Capture decisions and dependencies without expanding this phase.

## 1. Investigate competing explanations

Start by inspecting available project instructions and documents. If the workspace is empty, proceed. Search recent work and seminal papers, inspect primary sources and available implementations, and cite specific supporting sections or code paths with URLs and versions. Follow promising leads beyond the starting references below. Record what you could actually verify. If browsing is unavailable, produce the plan and flag unresolved evidence instead of inventing findings.

Separate four questions throughout the review.

1. Which frequencies could be sounding, including weak or missing fundamentals?
2. Which combinations of notes best explain the partials already present, and what evidence suggests a new note?
3. When should a tentative note become an audible Note On, remain active, retrigger, bend or end?
4. Can those events reach a synth with their timing and independent expression intact?

Compare these families and any stronger alternatives you find.

| Family | Question to answer |
| --- | --- |
| Fast monophonic reference, e.g. YIN, MPM or a low-latency parametric estimator | How quickly can we identify isolated attacks by register? When does a ringing string invalidate this result? |
| Multi-resolution spectral peaks and harmonic summation | Can partial relationships recover a weak C2 without inventing octave or subharmonic notes? |
| Iterative cancellation versus joint harmonic template fitting | Can the model share partials between real notes without erasing a quieter voice? Consider constrained sparse fitting or online NMF. |
| Learned onset, activity and continuous pitch models | Which approaches support genuinely causal execution, C2 and plausible CPU cost? Which belong only in an offline reference test? |
| Hybrid systems | Could a cheap onset detector, pitch proposals, periodicity checks or a learned validator improve the speed versus false-trigger trade-off? |

For each credible candidate, tabulate the observation history, required future audio, hop, confirmation delay, compute and memory evidence, training assumptions, supported pitch range, failure modes, implementation availability and licence. Distinguish published results, calculations, hypotheses and unknowns. Check for centred windows, bidirectional models, whole-file normalisation and retrospective decoding. Do not rank methods by accuracy scores from incompatible datasets. Shortlist a small, diverse first experiment and state what would rule each candidate out.

## 2. Design the note decisions and the adaptation experiment

Sketch replaceable boundaries for input conditioning, candidate evidence, active voice tracking, event decisions and output encoding. Preserve a direct end-to-end comparison for systems that cannot expose candidates. Describe the minimum data crossing each boundary and the diagnostic trace needed to explain one bad note. Use an example where a strong bass sustains while a quiet higher string enters and leaves.

- Compare fixed and noise-relative thresholds, per-band evidence, attack or spectral change, periodicity, persistence, different start and release thresholds, and residual energy after explaining held notes. Specify how to test one change at a time. Include a no-gate control. Account for soft attacks, re-picks, muting and tails.
- Model tentative, active and releasing voices with stable IDs. Explain how to distinguish vibrato, a slide, a new picked note and a second overlapping voice. Describe what is genuinely ambiguous in a mono mix, especially unisons. Keep confidence separate from velocity.
- Treat playing context as a hypothesis. Compare one fixed configuration, manually chosen specialist settings, an ideal selector given reference context labels for analysis only, and a live selector using past and present audio. Test parameter changes before adding a second running detector. Consider blending and hard switching if justified.
- Define causal cues, transition costs, hysteresis and behaviour when unsure. Include a fast line over a ringing chord. A switch must preserve held notes, channel assignments and bend continuity. Explain how to prevent phantom notes from convincing the selector that a chord exists. State when to reject adaptation entirely.

## 3. Specify a reproducible benchmark

Design a small first recording session and a larger validation set. Supply a table of clip IDs, playing instructions, expected events, plausible errors and metrics. Use controlled synthetic signals, mixtures with known isolated stems, real unprocessed NST performances and suitable public datasets. Verify annotation accuracy, pickup type, tuning, licences and coverage gaps. Separate development and holdout performances before tuning. Keep stems, remixes and altered copies with their original performance.

Include these discriminating cases.

- Compare low C2 alone with C2 plus a deliberately played C3, then with C2 plus G3. Vary relative level, entry delay and which string stops first. Include weak fundamentals and deliberate natural harmonics. Suppression that kills a genuine octave is a failure.
- Test short damped notes, repeated same-pitch attacks, alternate picking at increasing speeds, string skips, legato and fast lines that leave lower strings ringing.
- Test simultaneous and rolled chords, close intervals, open fifths, dense sustained voicings, one changing inner voice and chord-to-lead transitions in both directions.
- Test one moving pitch against a held neighbour, bends, vibrato, slides, hammer-ons, pull-offs, upper-register notes and returns to pitch.
- Include quiet playing, abrupt gain changes, idle hum, pick clicks, fret noise, sympathetic ringing, hard stops and long decays. Label intended musical events separately from merely audible resonances.

Define an annotation guide with sample-based timing, uncertainty bounds, reference pitch curves where feasible, rearticulation policy and ambiguous cases. Provide one worked example of a clip record, reference events and an emitted trace, clearly marked illustrative. Define a common replay and scoring contract that an older plugin can later satisfy through captured output alone.

Specify the following before any measurements.

1. Replay the same audio in time order with fixed and variable block sizes. Include 44.1 and 48 kHz, representative blocks from 32 to 256 samples and onsets at different block offsets. Include a causality check using identical prefixes with different future audio. Document any intentional lookahead and charge it to delay.
2. Log the reference attack, estimated onset, latest input sample used, decision availability and earliest deliverable output. Never backdate a late Note On for scoring. At C2, about 65.41 Hz, one cycle takes about 15.29 ms. Use this to reason about evidence windows and early harmonic cues. Derive testable latency bands by register without assuming a universal minimum or promising a target.
3. Define one-to-one event matching, onset and pitch tolerances, treatment of short repeats, duplicate notes, incorrect first guesses and misses. Report precision, recall, F1, false triggers per minute, octave errors, retriggers, early cuts, hanging notes and complete-chord accuracy. Include pitch drift in cents, bend error and voice swaps.
4. Plot correct Note Ons delivered by several deadlines as a fraction of **all** intended attacks, alongside false-trigger rates. Give median and p95 delay for matches with the miss rate. Report per register, playing style, polyphony, gain and transitions. Separate detector delay from scheduling, interface and synth delay. Include callback time, worst spikes, deadline misses and memory behaviour.
5. Define a paired comparison at comparable false-trigger rates and compute budgets. Report counts and uncertainty by take. Propose a blinded listening and live playability check using a fast-attack patch and a sustained patch. Keep numerical thresholds provisional until the player has tried them.

## 4. Retire the integration risk early

Investigate the difference between a host accepting MPE controllers and forwarding MPE generated by an audio plugin. Check official host, format and MPE documentation. Propose a detector-free test using two overlapping notes with different pitch movements, note releases and channel reuse. Capture at the source and destination and check the audible result. Include pitch-bend range agreement, initialisation, stuck notes, transport reset and DI switching. If the proposed route loses expression, rank feasible alternatives and their trade-offs. Mark untested routes as unverified.

## 5. Deliver and stop

Write these four Markdown documents in the working project, following existing repository conventions if present.

| Document | Required result |
| --- | --- |
| `docs/01-research.md` | Evidence matrix, critical reading of sources, ranked shortlist, rejected options and remaining unknowns. |
| `docs/02-benchmark.md` | Recording cards, label guide, worked example, streaming replay rules, scoring definitions, comparison protocol and empty results table. |
| `docs/03-architecture.md` | Data flow, timing and voice contracts, one worked note lifecycle, real-time constraints, routing probe and old-project adapter plan. |
| `docs/04-roadmap.md` | Phases with exit criteria, risks, deferred feature decisions and ordered Phase 2 tasks. Give each first experiment a hypothesis, control, expected failure and keep or reject rule. |

Start your final response with the first experiment you recommend and why. Summarise the biggest uncertainties, link the four documents and identify only decisions that would materially change the next phase. Make sensible reversible assumptions elsewhere. Do not report a planned test as a measured result. **End at the Phase 1 review.**

## Starting references

These are research leads. Verify their scope and find newer competing work.

- [Derrien, low-latency single-pitch tracking for audio to MIDI](https://www.dafx14.fau.de/papers/dafx14_olivier_derrien_a_very_low_latency_pitch_.pdf)
- [Klapuri, multiple fundamental frequency estimation by summing harmonic amplitudes](https://zenodo.org/records/1416740)
- [Kehling et al., electric guitar partial tracking and instrument constraints](https://www.dafx.de/paper-archive/details/qju38y-PU2cNkb-AMIvemQ)
- [FretNet, continuous guitar pitch contours](https://arxiv.org/abs/2212.03023) and [Spotify Basic Pitch, code and paper](https://github.com/spotify/basic-pitch)
- [GuitarSet](https://zenodo.org/records/1422265) and [GOAT, electric guitar DI and tablature](https://arxiv.org/abs/2509.22655)
- [MIDI Association, MPE specification](https://midi.org/mpe-midi-polyphonic-expression), [Ableton, accessing VST MIDI output](https://help.ableton.com/hc/en-us/articles/209070189-Accessing-the-MIDI-output-of-a-VST-plug-in) and [MPE in Live](https://help.ableton.com/hc/en-us/articles/360019144999-MPE-in-Live-FAQ)
