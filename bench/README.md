# Phase 2 · Replay and scoring tools

For the later private Session B intake, development split, native sensitivity replays and MIDI Guitar 3 comparison, use the [Session B instructions](../docs/22-session-b.md).

Run from the repository root in PowerShell with Node.js 24 (tested on 24.24.0). Uses Node built-ins. No package install, audio driver, detector, GUI, plugin or network service is needed for the synthetic suite. The Windows port tool is separate. See [run evidence](../docs/07-phase2-status.md), [recording sheet](../docs/05-nst-recordings.md), [Live and Surge sheet](../docs/06-live11-surge.md) and [protocol](../docs/02-benchmark.md).

## Repeat a dry run

~~~powershell
node --test --test-isolation=none bench/*.test.mjs
node bench/cli.mjs demo bench-out/run-A
node bench/cli.mjs demo bench-out/run-B
Get-FileHash bench-out/run-A/deterministic.json,bench-out/run-B/deterministic.json
node bench/cli.mjs score bench/fixtures/N03.ref.json bench/fixtures/N03.events.json bench-out/check-N03
~~~

**Local Live evidence.** The [player Set](../docs/28-phase6-prototype.md) is already separate. The optional preparation scripts target one exact pair of known v0.1 templates. Do not regenerate over any existing project. On this rig the original preparation was `python native/p6_live.py --recorded --create` and `python native/p6_recorders.py --create`. Without the write flag the first previews the 120 bpm layout and the second checks the source diagnostics and imported files. Both paired tests used No Input on the DI, MPE Mode, Surge Monitor In, track 3 from P6 to No Output, track 4 Post Mixer from Surge and Master −inf. Record internally from 1.1.1. Trigger Test MPE once for Route. Let DI run past 277 s. Stop, save the test copy and close it before reading a waveform. Inspect the paired MIDI and sound on the same recording. The readers expect the local track names and 48 kHz for the MIDI comparison. Use a fresh local output name for each report. The source .als and WAV files stay outside the checkout.

~~~powershell
python bench/phase6_live_midi.py
python bench/phase6_live_sound.py probe "<full path of the Route post-mixer WAV>" LiveProbeNext
python bench/phase6_live_sound.py recorded "<full path of the DI post-mixer WAV>" LiveDINext
~~~

The MIDI comparison expects the original full development sender pass in `bench-out/p6/Built/1p6`. It compares sample offsets and keys without shifting or rescaling. The sound comparisons use `bench-out/p6/SurgeDI`. The MIDI reader keeps its first result in `bench-out/p6/LiveMIDI` and refuses to overwrite it. These are transport checks. Use the scored reports to assess detection accuracy.

Use **new output directories** on every run. Commands reject nonempty destinations. Compare `deterministic.json` hashes on the same version and platform. It covers audio and reference hashes, schedule details, per-run event and score hashes, route script hashes and the N03 result. Do not expect floating-point waveforms to be bit-identical across all math libraries. `manifest.json` records environment and tool hashes. `cost.json` contains non-deterministic observer timings and process memory. `ledger.csv` is grouped by clip, rate and block schedule. `N03.svg` plots the invented example. `audio/` contains mono PCM24 WAVs, references and cue schedules. `runs/` holds emitted traces and scores. `probe/` contains wire scripts, format-0 MIDI files, reference curves and offline checks.

`demo` generates 16 cases per rate at 44.1 and 48 kHz. Two per rate are acoustically identical despite conflicting source labels and are never scored. The remaining 14 each use six partitions. The synthetic positive control follows an externally supplied schedule with 8 ms of required observation and one sample of simulated execution. A successful result tests clocks and matching only. It says nothing about detecting pitches.

## Inspect the first NST session

These optional commands require the private 21 December date A session sheet and its audio in `recordings/dev/`. They read only the named development files through B01. Use a fresh folder name for each audit. The report command accepts the name used for that audit.

~~~powershell
node bench/date-a.mjs date-A-check
node bench/date-a-report.mjs date-A-check
~~~

Open `bench-out/date-A-check/findings.html` locally. The same folder contains `inspection.json` with hashes, checks and measurements and `review.csv` with zero-based cue positions. Keep an independent copy for each reviewer. Review bounds and best estimates use source frames. The cues are provisional and are never used for detection. See [observations and exclusions](../docs/08-date-a.md) before using any audio. The commands produce no sound or MIDI.

## Complete development card audit

Use the current private date A sheet, 12 parents and exact selected excerpts. This path skips tuning files and the holdout. The earlier `date-a.mjs` experiment covers only the initial cards.

~~~powershell
node bench/cards.mjs cards-run
node bench/review.mjs cards-run
~~~

The ignored directory `bench-out/cards-run/` contains the file audit, a navigation CSV and `blind.json`. Each listener works from a separate copy of the blank JSON and selected excerpts, without machine output. Label in zero-based **excerpt** samples for that JSON. The separate navigation CSV retains source offsets. Set a distinct `reviewer`, each clip's `checked` to true and its `events` to an array of all audible targets, noises or unresolved intervals. A checked empty array means no events. Keep the clip list in order. Each event takes the following form.

~~~json
{"class":"intended","lo":4700,"on":4800,"hi":4890,"initialMidi":48.04,"stableStart":5100,"offLo":19600,"off":19800,"offHi":20300}
~~~

For a censored release omit all Off fields and use `"censored":true`. Classes are `intended`, `acoustic-only`, `ambiguous`. Refer to the [annotation protocol](../docs/02-benchmark.md#annotation-guide) for gesture and curve data. Run `node bench/review.mjs cards-run path/to/first.json path/to/second.json` for disagreement flags and reviewer-file hashes. Changed counts or reordered chord attacks require manual association. Two matching files alone cannot establish listener independence or approve labels. Sign off curves, stable times, masks and agreement before creating score references.

## Fixed baselines and exploratory trials

Run sequentially from the repository root with unused output names. These commands are offline and can take several minutes. The first block is fully synthetic. Keep the cost run separate from other heavy jobs.

~~~powershell
node bench/compare.mjs frozen fixed-run
node bench/results.mjs fixed-run report
node bench/compare.mjs cost cost-run
node bench/results.mjs cost-run report
node bench/compare.mjs policy policy-run
node bench/results.mjs policy-run report
node bench/challenge.mjs fixed-run admission-run
node bench/results.mjs admission-run report
node bench/dashboard.mjs fixed-run policy-run admission-run
~~~

Open `bench-out/fixed-run/comparison.html` locally. `manifest.json` stores inputs, settings and code hashes. `rows.json.gz` stores individual measurements. The fixed folder also holds 20 failure traces with synthetic input references, peak and fit details, held-state snapshots, events and scores. Rates share the same clip families. The CSVs in `report/` separate active, noise, grid, paired and uncertainty views. Compare repeated fixed runs by uncompressed row digest. Cost data depend on load. The `measured` replay option charges elapsed callback time against simulated block arrivals. It does not simulate a DAW thread.

Only with the private development recordings, run the following descriptive checks.

~~~powershell
node bench/compare.mjs dev dev-run
node bench/results.mjs dev-run report
node bench/gesture-check.mjs dev-run gestures-run
~~~

The dev folder contains per-clip event traces. Keep these separate from blind reviewers. Neither diagnostic path turns approximate cues into reference timings. See [measured outcomes and limitations](../docs/10-fixed-comparison.md).

## Phase 4 two-string decay and re-picks

The [two-string report](../docs/16-phase4-duet.md) compares the existing bass forecast with a forecast for each string. Use a fresh prefix from the repository root. Pick one command. The first uses synthesis only. The second also runs the experimental settings and local Date A diagnostics. Keep the machine awake and idle during the two pairs of callback timing passes.

~~~powershell
node bench/duet-suite.mjs duet-A
node bench/duet-suite.mjs duet-B --alternatives --dev
~~~

For a shorter synthetic reproduction of the interactive examples use the following commands.

~~~powershell
node bench/prediction-run.mjs decays duet-actions-A --duet riseBank pairJoint pairRenew
node bench/prediction-run.mjs crossings duet-motion-A --duet riseBank pairJoint pairRenew
node bench/prediction-summary.mjs duet-view-A duet-actions-A duet-motion-A
node bench/motion-view.mjs duet-view-A --duet
~~~

Open `bench-out/duet-view-A/duet-traces.html` locally. The chart compares `riseBank` and `pairJoint`. The `actions.csv` file separates upper mutes, bass dips, fades and re-picks. `lifetimes.csv` counts notes with timely starts and releases, plus fully correct clips. `paired-decays.csv` resamples whole groups of ten interventions. The separate `sustains` mode covers long holds and close intervals. Existing screens remain available with `--duet`. Keep method names explicit. When a pair method and `riseBank` are both present the summary uses the latter as reference.

To isolate what happens after the lower string is picked again, run the following smaller comparison. Each `rebuilds` group has a shared lower attack followed by five possible continuations. Inspect `actions.csv` for the release orders, temporary upper dip and subsequent pick. The `pick30` column here refers to the first bass re-pick. The `afterBass30` column counts timely upper re-picks after that bass attack. The `secondUpper` note in the compressed rows identifies the last pick.

~~~powershell
node bench/prediction-run.mjs rebuilds duet-lower-A --duet riseBank pairJoint pairRenew pairHandoff pairSplit pairSelective
node bench/prediction-run.mjs audit duet-fast-A --duet riseBank pairJoint pairRenew pairHandoff pairSplit pairSelective
node bench/prediction-summary.mjs duet-compare-A duet-lower-A duet-fast-A
~~~

Optional local checks use only the verified Date A cards. Keep generated files private.

~~~powershell
node bench/bass-injection.mjs --dev duet-inject-A --gain-study riseBank pairJoint
node bench/duet-audio.mjs --dev duet-recorded-A riseBank pairJoint pairRenew pairSelective
node bench/duet-audio.mjs --dev duet-fifths-A --fifths riseBank pairJoint pairRenew pairSelective
~~~

The second command imposes paired envelopes on recorded N02 sustain excerpts over N01. `bench-out/duet-recorded-A/paired.json` contains input hashes, source IDs, gains, imposed times, events and results. `other` is a signed change in the number of starts after subtracting paired timely hits and background starts. It does not classify every unmatched start as a false note. This diagnostic is separate from the reviewed M01 protocol.

The third command uses the N02 C3 and G3 excerpts to test fifths at −6, −12 and −18 dB. There are 72 mixtures with 198 imposed upper actions. Use the total `timely` count for runs of four. The `second` count covers only the first re-pick of each sequence. No command writes derivative audio.

The synthetic `handoffs.csv` breakdown examines the final pick in `rebuilds`. The `ready` column requires a timely initial bass with an accurate release, plus a timely replacement bass and upper still active at the final intervention. This diagnostic uses matched note histories after replay. The main totals include every attack regardless of earlier mistakes.

## Phase 4 bass prediction

The [bass experiment](../docs/15-phase4-bass.md) compares a single delay, a per-partial forecast and a correction for bass pitch motion. Run either command from the repository root with a fresh prefix. Keep the machine awake and other CPU-intensive work idle for both timing passes. The first command uses only synthesis. The second adds alternatives and reads the authorized Date A development cards.

~~~powershell
node bench/bass-suite.mjs bass-A
node bench/bass-suite.mjs bass-B --alternatives --dev
~~~

For a quick synthetic comparison and six interactive examples, run the following commands. Open `bench-out/bass-view-A/bass-traces.html` locally.

~~~powershell
node bench/prediction-run.mjs factors bass-factors-A --bass verifiedStrike riseBank driftBank
node bench/prediction-run.mjs proofs bass-proof-A --bass verifiedStrike riseBank driftBank
node bench/prediction-summary.mjs bass-view-A bass-factors-A bass-proof-A
node bench/motion-view.mjs bass-view-A --bass
~~~

The `factors` screen varies stiffness and pick position. The `proofs` screen pairs changes in the lower string with and without a genuine upper. Add `arrivals` to the summary inputs for groups with beating, unequal decay, harmonic changes and noise. The `entries*.csv` tables follow the second note from pitch proposal through delivery. `paired-arrivals.csv` resamples entire root and seed groups. `active.csv` covers all attacks and `cost.csv` separates timing runs and block schedules. The `--bass` switch loads earlier detector families as well. List methods explicitly.

To run only the local injection test, use the following command after preparing the Date A cards.

~~~powershell
node bench/bass-injection.mjs --dev bass-add-A verifiedStrike riseBank driftBank
node bench/bass-injection.mjs --dev bass-gain-A --gain-study verifiedStrike riseBank driftBank
~~~

The first command checks N01 sources and compares each excerpt alone to the same excerpt with a known synthetic upper. It writes hashes, settings, events and scores to `bench-out/bass-add-A/injections.json`. The optional second command repeats this at −6, 0, +6 and +12 dB of common input gain. If any version would clip, the entire seven-signal group is omitted for that gain. Compare only shared excerpt IDs. Mixture audio stays in memory. Keep all local outputs out of version control and away from blind reviewers. These paired diagnostics cannot establish the accuracy of human performances.

## Phase 4 attack confirmation

The [attack comparison](../docs/14-phase4-excitation.md) runs offline. Use fresh prefixes and leave other CPU-intensive work idle for the two timing passes. The second command includes the extra experiments and reads the authorized Date A excerpts. Run either command from the repository root.

~~~powershell
node bench/strike-suite.mjs attack-A
node bench/strike-suite.mjs attack-B --alternatives --dev
~~~

For a shorter synthetic comparison, run individual modes. The viewer uses the five modes below.

~~~powershell
node bench/prediction-run.mjs gestures motion-C --attacks phaseReset quick relativeStrike verifiedStrike
node bench/prediction-run.mjs crossings tough-C --attacks phaseReset quick relativeStrike verifiedStrike
node bench/prediction-run.mjs fixed fixed-C --attacks phaseReset quick relativeStrike verifiedStrike
node bench/prediction-run.mjs audit audit-C --attacks phaseReset quick relativeStrike verifiedStrike
node bench/prediction-run.mjs overlap overlap-C --attacks phaseReset quick relativeStrike verifiedStrike
node bench/prediction-summary.mjs review-C motion-C tough-C fixed-C audit-C overlap-C
node bench/motion-view.mjs review-C --attacks
~~~

Open `bench-out/review-C/attack-traces.html` locally. It contains synthetic traces only. `gestures.csv` counts second attacks by 30 ms and extra starts on the matched sustained and picked clips. `cleanPair` requires timely delivery of all five intended attacks across both clips without any extras. `paired-gestures.csv` keeps each bass and interval family intact during resampling. `index.json` records identical repeated rows and the number of matching `phaseReset` and `quick` event hashes. A mismatch aborts the summary. Cost rows use measured scheduling and are excluded from that identity check.

For a separate first-use diagnostic, replay the same synthetic octave clip 13 times in a new process for each method and block size. Each detector starts empty. `timing.json` records the input and decision hashes, peak block location and callback statistics. Use a different prefix when repeating.

~~~powershell
foreach ($size in 32,64) {
  foreach ($method in 'phaseReset','quick','verifiedStrike') {
    node bench/attack-timing.mjs "timing-A-$size-$method" $method $size
  }
}
~~~

## Phase 4 independent strings

Run the [motion and re-pick experiments](../docs/13-phase4-motion.md) with a fresh output prefix. The first comparison below is synthetic. The second includes additional methods and the local, unreviewed Date A excerpts.

~~~powershell
node --test --test-isolation=none bench/*.test.mjs
node bench/motion-suite.mjs motion-A
node bench/motion-suite.mjs motion-B --alternatives --dev
~~~

For a shorter comparison, run the two banks needed for the 48 kHz trace viewer.

~~~powershell
node bench/prediction-run.mjs strings notes-A --strings control combinedMotion phaseReset
node bench/prediction-run.mjs transfer seeds-A --strings control combinedMotion phaseReset
node bench/prediction-summary.mjs notes-summary notes-A seeds-A
node bench/motion-view.mjs notes-summary
~~~

Open `bench-out/notes-summary/voice-traces.html` locally. The standalone page uses synthetic note and event traces. `movement.csv` reports paired motion, `picking.csv` reports upper-only attacks, observed Off-to-On gaps and their denominators, and `paired-parents.csv` resamples alternate partners together. The `audit` mode checks new pick timings and sustained negatives. Repeat timing separately using `cost`. Use `--strings` alone as the extension flag with explicit method names. The prior detector is `control` in this comparison.

## Phase 4 simultaneous notes and picking

Run from the repository root with Node 24. Choose a new prefix for every suite. A synthetic comparison takes several minutes.

~~~powershell
node --test --test-isolation=none bench/*.test.mjs
node bench/separation-suite.mjs separation-A
node bench/separation-suite.mjs separation-B --alternatives --dev
~~~

The first suite runs the prior control, two attack decisions and two mains models. The second adds rejected alternatives and the **local Date A** diagnostic. Omit `--dev` for synthetic data only. Measured timing passes run sequentially and reverse method order. Outputs stay in ignored `bench-out/<prefix>*` directories. For a shorter investigation, choose a single mode and named methods.

~~~powershell
node bench/prediction-run.mjs overlap test-pairs --articulation reference chain fitted unique
node bench/prediction-run.mjs challenge test-timbres --articulation reference joint fitted unique
node bench/prediction-run.mjs interference test-lines --articulation reference unique lineRelease shield threeLine
node bench/prediction-summary.mjs test-report test-pairs test-timbres test-lines
~~~

Other modes are `fixed`, `stress`, `dev` and `cost`. With `--articulation` the timing screen includes shared partials, repeats, the range sweep and hum. The driver checks exclusive variants for duplicate active MIDI keys and stale releases. The summary verifies shared inputs and deterministic repeats. Read `simultaneous*.csv` for complete pairs across roots, `picking*.csv` for upper attacks excluding bass, `slices.csv` for noise and single-string controls and `development.csv` for cue navigation. The C2-specific joint column applies only to its specified pitches. See [methods, results and examples](../docs/12-phase4-separation.md).

## Phase 4 waveform prediction

Use a fresh prefix for each run. Both commands below run the synthetic experiment. Choose the second for the full comparison if the private development files are available. Run cost tests sequentially, with other heavy jobs stopped.

~~~powershell
node --test --test-isolation=none bench/*.test.mjs
node bench/phase4.mjs run4a synthetic
node bench/phase4.mjs run4b with-dev
~~~

The driver runs [the declared matrix](phase4.mjs) of configurations. Each child writes a new folder under `bench-out/`. Allow several minutes. The `-results` folder contains CSVs by input, method, pitch, level, attack offset and release order, paired differences, descriptive intervals and callback costs. The full run adds `findings.html` and the independent insertion tables in `-insert1`, `-insert2` and `-insert3`. Development replays use selected excerpts only. No uncut master is played. No files in the holdout folder are used.

For a short synthetic check, run the following instead.

~~~powershell
node bench/prediction-run.mjs fixed quick4 --extension guardedRaw guardedDelay combined softCombined
node bench/prediction-summary.mjs quick4-results quick4
~~~

The summary checks for changes to shared inputs and duplicate rows. Timings remain separate per run. `manifest.json` identifies code and audio hashes. Decompress `rows.json.gz` for individual scores. Selected compressed traces pair events with pitch, continuation, release and guard diagnostics. The 64-sample comparison simulates one sample of callback work. Only the `cost` run measures callback time. A research tracker must be recreated after a discontinuity or stop. See [results and limitations](../docs/11-phase4-prediction.md).

## Replay or score a file

~~~powershell
node bench/cli.mjs replay bench-out/run-A/audio/48000/S01-48-upper.wav bench-out/run-A/audio/48000/S01-48-upper.script.json bench-out/play-A 64 paced
node bench/cli.mjs score bench-out/run-A/audio/48000/S01-48-upper.ref.json bench-out/play-A/events.json bench-out/score-A
node bench/cli.mjs replay bench-out/run-A/audio/44100/S02-bend.wav bench-out/run-A/audio/44100/S02-bend.script.json bench-out/play-B variable ideal
~~~

`replay WAV SCRIPT OUT [32..256|variable] [ideal|paced]` uses a single rate, zero-based samples and a callback receiving only a copy of the current block, its first index and sample rate. The raw responder consumes prewritten events. It ignores expected delivery times. Reset by constructing a new responder. Each new replay has its own clock. No callback gets labels or future blocks. The ideal clock charges observation and block collection. Paced mode uses the monotonic clock, conservative sample rounding and backlog, then rounds up to an available boundary. It can busy-wait and is for short test runs. Never add this scheduling estimate to a recorded host receipt.

- **Script event** fields are `u` (latest required sample inclusive), optional `target` and `lookahead` in samples, optional onset estimate `o` and command fields below. The harness fills `seq,b,a,d` on output. Boundary times may continue past the final short block to drain the sink without padding the input. The [N03 input](fixtures/N03.events.json) can also act as a script. Its exact published result needs 24 simulated work samples per block, as set in the test.
- **Cost** entries report microseconds around the scripted callback only, total wall and process CPU including pacing, RSS samples, backlog in samples, width-budget misses and jobs later than the next callback boundary. The tap, observer, trace collection and dry ramp are outside the timed callback. `clock.json` retains per-block data. These figures do not represent a real-time plugin budget or an interface delay.
- **Reference** is a JSON object containing `id,rate,frames,notes`. Each intended note has unique `id`, sounding `key` in fractional MIDI, and `on,off` (exclusive end). Optional `lo,hi,offLo,offHi` bound uncertainty. Use `group` for chord membership and `curve` for ordered [sample, absolute MIDI] pairs on a 5 ms grid. Hold each point until the next. Use null values for uncertain pitch spans. Keep non-intended acoustic events in separate annotation fields. Excluded clips and unresolved region masks are rejected. Make explicit adjudicated scoring excerpts first.
- **Capture** is a JSON array of ordered rows. Required fields are `seq,d,type`. Use one-based `ch` for all commands except `reset`. An `on` needs integer `key` and `velocity`, an `off` needs `key`, a `bend` needs unsigned 14-bit `value`. Optional stable `id` joins On and Off. Zero-velocity On closes a note. One active note per member is assumed. Supply a measured send or receipt time as `d` in input samples. Keep hidden internals omitted or null. Preserve raw evidence separately. The scorer rejects backdating and binds a match to its original voice, including when a later pitch correction would hide a wrong start.
- **Score** with `score REF CAPTURE [OUT] [memberRange] [sent|received]`. Default member range is 48 semitones. The last argument is required for Windows sender logs. Raw wire JSON is a scheduled fixture only. Align other devices to independent loopback markers and convert to source-rate samples before scoring. The tool does not infer cross-device clock alignment, manager pitch offsets, native VST note expression or changing RPN ranges. Save settings with each capture. Full counts, deadlines, clean-first fractions, extras, joint success, chord checks, releases and voice motion appear in JSON. Median/p95 use matched starts. Null marks an undefined denominator.
- **Policy** follows the [scoring rules](../docs/02-benchmark.md#scoring-rules-to-freeze-before-collection) at the default operating point. The matcher maximizes cardinality before minimizing delay and pitch cost. Use `score(ref, rows, {window:50,tol:25})` for sensitivity. Velocity rank, detailed real-take slices, unmatched-region adjudication, isolated steady sections inside curves and paired uncertainty need reviewed recordings. The current joint metric is for one bass and one upper in the pilot. Split multi-pair performances into card excerpts. Swap counts require at least three consecutive resolvable frames. Pitch error is measured only where covered.

## Bring in isolated recordings

~~~powershell
node bench/cli.mjs inventory recordings/dev dev date-A recordings/dev/index.json
node bench/cli.mjs inventory recordings/holdout holdout date-B recordings/holdout/index.json
node bench/cli.mjs audit recordings/dev/index.json recordings/holdout/index.json
node bench/cli.mjs mix recordings/dev/parents.json bench-out/M01-dev
~~~

Inventory reads WAVs directly in the indicated directory, validates mono PCM16/24/32 or float32 and writes SHA-256 and metadata. Holdout inventory omits level diagnostics. Never run detector experiments on holdout before freeze. Inventory does not itself enforce access controls. A split audit rejects identical files or shared session/performance IDs across the supplied partitions. Preserve original performance IDs on edits and verify ancestry manually. Audio similarity cannot be inferred from checksums.

After annotation, place three distinct, isolated clean stem WAVs next to `parents.json`. Copy their inventory rows into that JSON array, retain origin IDs and hashes, add `key` (36, 48 or 55) and `on` (reviewed attack sample). Each needs at least 1.3 seconds of usable sustain from that sample. Use one partition and rate. The M01 grid applies a common headroom gain, first-100-ms RMS ratios, actual integer onset offsets and fixed 5 ms end fades. Store both parent IDs and the gain recipe. Never expose source stems to an eventual detector.

## Routing

`node bench/cli.mjs probe bench-out/route-B` generates all 16 offline variants without sending anything. Follow the [Live and Surge sheet](../docs/06-live11-surge.md) for the separate opt-in WinMM sender, raw captures, failure controls and the distinction between plug-in output and controller input. No VST3 host or audio effect is built by this suite.

## Native Phase 4 comparisons

Follow the [continuation study](../docs/20-phase4-continuation.md#reproduction) to build, verify and compare the native research modes, including the original Joint and Selective controls. Synthetic tests need no recordings. Only use `--dev`, `--remix` or the entry audit with the authorized development excerpts. These commands never read a holdout.

The [fresh session guide](../docs/21-fresh-session.md) gives the player card and the separate read-only intake check. `node bench/fresh.mjs session-B recordings/holdout` prepares a blind packet for review and never runs the detector. Use it only after permission and the session sheet are in place.

## Private P6 evaluation on Windows

Start with the [play guide](../docs/28-phase6-prototype.md), [source split](../docs/25-di-evaluation.md), [engine choice](../docs/26-fixed-tracker.md), [Phase 5](../docs/27-context.md) and [verification](../docs/30-phase6-verification.md). Use the repository root. Keep `bench-out`, recordings, Live projects and the local MG3 state private. The P6 commands use existing Python 3.13 with NumPy and the pinned local toolchain. Use fresh output names. Preserve the manifests, reference packets and original binaries under their original names.

~~~powershell
node --test --test-concurrency=2 (Get-ChildItem -Path bench -Filter *.test.mjs).FullName
python -m unittest discover -s bench -p 'test*.py' -v
.\native\build-p6.ps1 -Test -BuildName p6-verify
.\native\package-p6.ps1 -BuildName p6-verify -Tag p6-repackage
~~~

The following use the canonical local build `bench-out/p6-native`. They are independent of the one-time reserve evaluation. For the paced checks, run one plugin process at a time, on power with sleep suspended for the test duration. The full callback test takes just over three hours. Adding `--observer` also measures a pass without the per-call log and another with the plugin capture ring, for just over nine hours total. Width 0 cycles through seven block lengths. Width −1 reshuffles them at each cycle with a fixed seed. The common comparison with four fixed widths at both rates takes just over six hours. The last four commands below select the full two-rate conditions used for the private comparison, in new directories. Run the audit once they finish.

~~~powershell
node native/phase6-grid.mjs p6-grid-next
node native/phase6-load.mjs p6-loads-next
python bench/phase6_cost.py p6-cost-next --inputs p6-loads-next
python bench/phase6_cost.py p6-observer-next --observer --seconds 30 --widths 64 --inputs p6-loads-next

python bench/phase6_cost.py p6-unpaced-next --offline --observer --seconds 30
python bench/phase6_cost.py p6-performance-next --observer
python bench/phase6_budget.py p6-common-next --widths 64 32 128 256
python bench/phase6_timing.py TimeFullNext p6-unpaced-next p6-performance-next p6-common-next
~~~

For the next group the local prerequisites are the original development Session B mono intake and labels, the isolated clock host and state, Surge XT, v0.1 and the installed P6. See the [command log](../docs/24-prototype-worklog.md) for their exact paths and the selected comparison. The common cost control uses the two canonical `p6-loads` fixtures. The controls and P6 runs below are examples with new names. Do not mix re-runs with the official comparison.

~~~powershell
python bench/phase6_study.py CheckFixed 13 --exe bench-out/p6-native/replay-native.exe
python bench/phase5_context.py CheckSwitch --exe bench-out/p6-native/context-test.exe --study bench-out/p6-native/replay-native.exe
node native/receiver.mjs p6-route-next --p6
python bench/phase6_surge.py SynthCheck
python bench/phase6_capture.py Example mg3 v01 p6 p6 v01 mg3
python bench/phase6_report.py ExampleSummary Example/1mg3 Example/2v01 Example/3p6 Example/4p6 Example/5v01 Example/6mg3
python bench/phase6_passages.py ExampleSummary ExampleDetail
python bench/phase6_budget.py p6-control-next --widths 64
python bench/phase6_timing.py TimeCheck p6-cost-next p6-observer-next p6-control-next
~~~

**Reserve.** The lock, DI review, seal, read claims and comparison are one experiment per session. Use `python bench/phase6_final.py verify` only after it completes. Do not delete claims or receipts, reuse a source after an interruption or pass a reserved take into a development loader. The resumption path skips existing attempts. Reference masks remain part of the audit. The protocol tests exercise missing, interrupted and tampered cases in temporary folders using substitutes.

**Private review.** The note viewer reads only scored first passes. It checks every paired deadline total against the saved reports. After both reports exist, render into a new folder, test the controls and open its `index.html` locally. The DOM test covers the filters and event views without a browser.

~~~powershell
python bench/phase6_view.py p6-notes-next
node bench/phase6-check-view.mjs p6-notes-next
python bench/phase6_follow.py FollowNext
python -B bench/phase6_buffer.py
~~~

The last command reads the nine existing development reports only. It checks all first-pass and repeat On times against the earliest full output boundary, then estimates the effect of changing the fixed width for the two transparent trackers. See [target hardware](../docs/30-phase6-verification.md#what-changes-on-another-computer).

**Listening.** Use the original `Built/1p6`, `Controls/1mg3` and `Controls/2v01` captures. The optional renderer uses the installed Surge XT and the captured deliveries of the five development P files only. It creates a separate local session with the performance excerpts, an answer key and a hidden repeat per passage. It never starts a detector. The audio files and the sheet must remain together and private.

~~~powershell
$tools = "$env:USERPROFILE\AppData\Local\PitchtoMidiEngine\tools"
& "$tools\compiler\bin\clang++.exe" -std=c++20 -O3 -Wall -Wextra -ffp-contract=off -static "-Wl,--no-insert-timestamp" -DPME_PHASE6=1 -DNOMINMAX -DWIN32_LEAN_AND_MEAN -DUNICODE -D_UNICODE -isystem "$tools\interfaces" -I bench-out/p6-native native/phase6-listen.cpp -o bench-out/p6/listen-dual.exe -luser32
python bench/phase6_listen.py --audit-only
python bench/phase6_listen.py p6-hearing-next --two-patches
node bench/phase6-check-listen.mjs p6-hearing-next
~~~

**Live reconciliation and sensitivity to starting sample.** The first two commands depend on the two saved Paired Sets, the LiveMIDI, LiveProbe, LiveDI and SurgeDI results and their original local recordings. They do not start Live. For the no-render version of the first command use `--use-original` with the existing `LiveReconstruction` files. The placement checks use the built module, clock host, completed P6 development pass and five P references with their original private audio. They have no real-time pacing and measure the requested event offsets only. The roll check also needs the direct replay executable. The last command examines the Release objects in the canonical build using the same compiler. No reserve data.

~~~powershell
python bench/phase6_live_replay.py ReplayNext
python bench/phase6_chord.py p6-roll-next
python bench/phase6_alignment.py PositionQuick --smoke --cards P05 P02
python bench/phase6_roll.py PositionQuick RollCheck
python bench/phase6_alignment.py PositionFull
python native/p6_storage.py LayoutNext
~~~
