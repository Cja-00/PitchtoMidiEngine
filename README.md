# Pitch to MIDI Engine

PitchtoMidiEngine tracks up to six independently bending MPE voices from one clean, mixed electric guitar DI. It supports New Standard Tuning down to C2 (MIDI 36, 65.41 Hz).

## [Integrate Clarity 0.5.0 and Focus 0.6.0](integration/README.md)

**Start with Clarity as the reference.** Compare the corrected Focus player on the same input. Focus reduced false upper notes during synthetic changes to a ringing bass and improved some chord transitions. It also missed more quiet G3 entries in a controlled test. The nine original development takes showed no general increase in attack speed.

| Need | Start here |
| --- | --- |
| Start from another guitar-to-MIDI project | [Handoff prompt for the receiving project](HANDOFF.md) |
| Embed one tracker in a C++20 project | [Build and event contract](integration/README.md) · [CMake target](integration/CMakeLists.txt) · [minimal example](integration/example.cpp) |
| Rebuild both Windows x64 VST3s | [Reproducible build](integration/build-windows.ps1) · [0.5.0 hashes](integration/0.5.0.json) · [0.6.0 hashes](integration/0.6.0.json) |
| Choose what to port and test | [Handoff and regression records](docs/45-integration.md) · [Clarity evidence](docs/39-v0.5-validation.md) · [Focus evidence](docs/43-v0.6-verification.md) |
| Understand the external comparison | [MIDI Guitar 3 and Clarity](docs/41-v0.5-vs-midi-guitar.md) · [benchmark protocol](docs/02-benchmark.md) |

The versioned source layers assemble into complete trees without private data. Use the integration build for these versions. The older commands below target the original 0.1.0 wrapper. Player guides describe the original Windows rig. No recordings, Live Sets, commercial plug-ins, private presets or new binary releases are included.

## Original 0.1.0 player and Mac prerelease

**[Testing on a Mac? Start here](docs/mac-testing.md)** · [Windows player guide](docs/17-v0.1.md) · [Mac development handoff](docs/19-macos-port.md) · [Build evidence](docs/18-v0.1-evidence.md) · [CI](.github/workflows/native.yml)

**[Download the Mac VST3 prerelease](https://github.com/Cja-00/PitchtoMidiEngine/releases/download/v0.1.0-mac.1/PitchtoMidiEngine-0.1.0-macOS-Universal.zip)** for Apple Silicon and Intel. Targets macOS 13 or newer. The test bundle is ad hoc signed and has no Apple notarization. Follow the [Ableton setup guide](docs/mac-testing.md) to route the guitar effect into Surge XT. The Mac Live and guitar checks still need a player.

### Reproduce 0.1.0 on Windows x64

Use a clean, short, ASCII checkout path, Git, PowerShell 7 (tested with 7.7.0), Windows `curl.exe` and `tar.exe`, and [Node.js 24.24.0](https://nodejs.org/dist/v24.24.0/) on PATH. Run from the root. No npm packages, DAW, installed VST3 or private files are required for these tests.

~~~powershell
node --version
.\native\setup.ps1
.\native\build.ps1 -Test
node --test --test-isolation=none bench/*.test.mjs
node native/compare.mjs smoke
node native/compare.mjs reference trials audit decays rebuilds crossings
node native/timing.mjs timing
~~~

[Setup](native/setup.ps1) downloads and SHA-256 checks [CMake 4.5.2](https://github.com/Kitware/CMake/releases/tag/v4.5.2), [LLVM-MinGW 20261215 UCRT x64](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261215) with Clang 23.1.8 and MinGW Make, and [Steinberg pluginterfaces 4f547e8](https://github.com/steinbergmedia/vst3_pluginterfaces/tree/4f547e8e102b47de4a8b8aaf343c73b700786372). The default tools directory is `%USERPROFILE%\AppData\Local\PitchtoMidiEngine\tools`. For a fresh install pass the same absolute `-Tools` directory to setup, build and package. Use a new checkout when changing compilers. CMake caches the toolchain.

The C++20 plugin requires the full source tree. Node generates the Test MPE schedule and host fixtures using [bench/](bench/README.md). There is no Node dependency at plugin runtime. Find the complete bundle at `bench-out/native/PitchtoMidiEngine.vst3`. Each comparison or timing run needs a fresh name under `bench-out/`. The five-suite comparison reports bend differences separately and fails on note differences. Timing checks event consistency across block sizes. Offline timing cannot establish live latency.

- For a new installation, quit Live and run `.\native\install.ps1`. It refuses to overwrite an existing bundle. Follow the [Live and Surge instructions](docs/17-v0.1.md).
- Optional direct receiver check with Surge XT 1.3.4 x64 installed at its [standard location](native/receiver.mjs) under Common Program Files — run `node native/receiver.mjs surge` against the build. See [expected controls](docs/18-v0.1-evidence.md#receiver-experiment). No Live Set is included.
- Optional Windows package and validator check — after setup run `.\native\package.ps1` in a fresh checkout. It rebuilds, runs CTest, stages only the module and notices, verifies the ZIP extraction and checks the unpacked VST3 with [pluginval 2.0.0-beta3](https://github.com/Tracktion/pluginval/releases/tag/v2.0.0-beta3), strictness 10 without GUI tests. Only a passing run writes the SHA-256 sidecar. Keep the ZIP local.

## Source and releases

Keep recordings, captures, session sheets, Sets, toolchains and generated files outside Git. Historical research summaries describe private experiments. Reproduction of those experiments requires separate local permission and inputs. Synthetic regression uses only the committed generators, two invented JSON fixtures and blank forms. No project licence has been selected.

Use `MAJOR.MINOR.PATCH` in [CMake](native/CMakeLists.txt) and the [factory](native/plugin.cpp). Preserve class, parameter and state identifiers. Keep binary packages local unless distribution is separately approved. A GitHub Release in this repository would be public. For an approved release, tag the exact tested commit `vMAJOR.MINOR.PATCH`. Attach only the tested ZIP and checksum, list the commit, toolchain, target, signing status, checks and limitations. Never replace a published asset with a different build under the same version.

The [Mac prerelease](https://github.com/Cja-00/PitchtoMidiEngine/releases/tag/v0.1.0-mac.1) is approved for public testing. The [Mac build workflow](.github/workflows/mac-vst3.yml) checks the same zipped VST3 on Apple Silicon and Intel. See the [build commands](docs/19-macos-port.md#build-the-mac-vst3). The Windows ZIP remains local and unsigned. Each Windows bundle includes the Steinberg MIT, LLVM and MinGW runtime and winpthreads notices from the pinned archives. Each Mac bundle includes the Steinberg notice. Keep these notices with the bundles. Toolchains, pluginval, Surge XT and Live are separate dependencies and are excluded from distribution.

CI runs synthetic tests, native host and pluginval checks and a cross-platform replay comparison. The regression job flags [three known Selective bend differences](docs/19-macos-port.md#first-hosted-comparison) and rejects new discrepancies. Native regression uploads short-lived synthetic manifests. An optional manual input enables a seven-day Windows test artifact. The separate Mac job ad hoc signs and archives a test ZIP. No workflow publishes releases or uploads recordings.

## Earlier development history

**PitchtoMidiEngine v0.1.0** is a Windows x64 VST3 prototype for a clean mixed guitar DI. [Start with the Live 11 and Surge XT check](docs/17-v0.1.md). The [build and test record](docs/18-v0.1-evidence.md) covers the native tracker, direct receiver results and limitations. The scripted phrase passed the [Live 11 independent bend test](docs/18-v0.1-evidence.md#live-11-routing-check). Guitar tracking and playing latency still need player evaluation.

The [roadmap](docs/04-roadmap.md) traces the Phase 6 player experiments back through [tracking both strings through decay](docs/16-phase4-duet.md), the [bass prediction study](docs/15-phase4-bass.md), [attack experiments](docs/14-phase4-excitation.md), [independent string experiments](docs/13-phase4-motion.md), [separation and noise trials](docs/12-phase4-separation.md), [waveform experiments](docs/11-phase4-prediction.md), [fixed controls](docs/10-fixed-comparison.md) and the [Phase 2 handoff](docs/09-phase2-review.md).

- [Benchmark commands and data formats](bench/README.md)
- [NST recording sheet](docs/05-nst-recordings.md)
- [Live 11 and Surge XT test](docs/06-live11-surge.md)
- [Research](docs/01-research.md) · [Scoring protocol](docs/02-benchmark.md) · [Architecture](docs/03-architecture.md) · [Roadmap](docs/04-roadmap.md)
