# 19 · macOS development handoff

**Start with native detector replay on Apple Silicon.** The playable v0.1.0 VST3 is Windows x64 only. This checkout separates replay from the plugin build. A successful Mac replay establishes that the tracker builds and can be compared. It does not establish plugin loading, working bends or playing latency.

[Reference player setup](17-v0.1.md) · [Windows measurements](18-v0.1-evidence.md) · [Engineering plan](03-architecture.md) · [Duet experiments](16-phase4-duet.md) · [Phase gates](04-roadmap.md)

## First session on a Mac

For a quick detector check, follow the [Mac tester guide](mac-testing.md). For development, clone the public source below. Install a compatible full Xcode and its command line tools, launch Xcode once for setup, then use Apple Clang, libc++ with C++20 including `<numbers>` and `<bit>`, CMake ≥3.24 and [Node 24.24.0](https://nodejs.org/dist/v24.24.0/). Use native tools. Xcode 16 or newer on a supported macOS is a proposed starting point, not a tested minimum. The replay target uses no SDK headers beyond the normal platform toolchain. No npm install or guitar recordings are needed.

~~~sh
git clone https://github.com/Cja-00/PitchtoMidiEngine.git
cd PitchtoMidiEngine
git switch -c codex/macos-vst3
git rev-parse HEAD
uname -m
sw_vers
xcodebuild -version
xcrun --sdk macosx --show-sdk-version
xcrun clang++ --version
cmake --version
node --version
node --test --test-isolation=none bench/*.test.mjs
cmake -S native -B bench-out/native -G "Unix Makefiles" \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER="$(xcrun -f clang++)" \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DPME_BUILD_VST3=OFF
cmake --build bench-out/native --parallel 3
file bench-out/native/replay-native
node native/compare.mjs mac-smoke
node native/compare.mjs mac-full trials audit decays rebuilds crossings
~~~

Use a fresh result name on each run. For an Intel Mac specify `x86_64` in a fresh build tree. Replay uses the single-config output path above. Use a separate build tree for Xcode projects. [GitHub Actions](../.github/workflows/native.yml) targets Windows x64 and native macOS arm64, then compares the smoke manifests. Check the actual logs and the revision before relying on a result.

## First hosted comparison

[Run 51003358160](https://github.com/Cja-00/PitchtoMidiEngine/actions/runs/51003358160) tested commit `3198e53`. Both platforms passed all 74 JS tests. Windows x64 passed the native host and pluginval checks. The macOS 15 arm64 runner compiled the detector with Xcode 16.4 and Apple Clang 17.0.0. The local Windows rebuild matched hosted Windows exactly on the 204 synthetic smoke cases. The strict Windows versus Mac comparison **failed on three bend traces**. All input digests and native note events including voice IDs matched. All Joint traces matched.

| Selective case in rebuilds | Rates with different bend events |
| --- | --- |
| `carry_47_19_-10` | 44.1 and 48 kHz |
| `pickHigh_47_19_-10` | 48 kHz |

Investigate the first differing sample and partial estimates before changing math or tolerances. The cause and perceptual impact are open. The [strict comparator](../native/parity.mjs) exits nonzero for any difference by default. CI uses `--regression` only on this 204-case screen. It warns for these exact [synthetic input and paired output hashes](../native/smoke-baseline.json) and fails for other differences. A green regression result allows those three known differences. Smoke manifests include raw synthetic event tuples for diagnosis. Keep the strict check for port acceptance and the full suite. No Mac plugin has been tested.

## Freeze the Windows contract

| Boundary | Keep shared | Platform work |
| --- | --- | --- |
| Analysis | [Engine](../native/engine.cpp), [messages](../native/engine.hpp), [DSP](../native/dsp.hpp), [chords](../native/chords.hpp), [attacks](../native/attacks.hpp), [bass](../native/bass.hpp), [duet](../native/duet.hpp). Fixed Joint and Selective, six voices, one mixed mono stream, no future samples. | Compile the same sources with contraction off and no fast-math. Only Windows needs binary stdin mode in [replay](../native/replay.cpp). |
| Host | [Plugin](../native/plugin.cpp) combines component, processor and controller. Mono/stereo matching float32 buses, 44.1/48 kHz, one output event bus. Analyze the mono signal or stereo mean before the 5 ms dry ramp. Bypass releases and restores dry. | Move Win32 includes, exports and editor construction behind small target-specific boundaries. Preserve callback ordering, rejection handling and transport resets. Zero dry latency excludes detector time. |
| Event delivery | Preserve 1-based members 2–7, note IDs, neutral reuse, note-off retries, pitch words, Test MPE, Panic and the optional tuning expression. Keep the one-sample delivery rule across callbacks. | Exercise host-specific mapping. Keep the probe's 47 setup CCs on separate callbacks, first note after at least 500 ms and 47 blocks. Normal guitar input assumes an already configured synth. |
| Editor | [Parameter definitions and Panel interface](../native/api.hpp), atomics, metering, six tiles, host edit gestures and command semantics. | Keep [Win32/GDI](../native/editor.hpp) on Windows. Add an Objective-C++ AppKit view, with ownership, timers and teardown on the main thread. |
| Capture | [Eight-second mono ring and 32,768 sender records](../native/capture.hpp), arm, freeze, discard and explicit save. | Replace Windows shell paths, wide strings and `_wfopen` with a Unicode-safe writer and an app-specific directory under user Application Support. Export DI.wav, sender.csv and settings.txt only on user request outside processing. Keep logs and paths private. |
| Tests | [Probe](../native/probe.mjs), [host fixture generator](../native/host-fixtures.mjs) and all their [bench modules](../bench/README.md). | [Host test](../native/host-test.cpp), [receiver](../native/receiver.cpp), [test host](../native/test-host.hpp) and timing tools use Windows loading, GUI or process APIs. Replace DLL loading with CFBundle, GUI harness with NSView and working-set measurement with platform metrics. Keep results labelled by metric. |

Preserve the factory name **PitchtoMidiEngine**, category `Fx|Tools`, ClassID words `533F163D DEEA4F17 A23FC378 EC2DF28F` and PanelID `8F07BA13 AC1D418E A43497C8 80307BCE`. Use the SDK's [INLINE_UID](https://github.com/steinbergmedia/vst3_pluginterfaces/blob/4f547e8e102b47de4a8b8aaf343c73b700786372/base/funknown.h) for each platform. Compare canonical IDs, since Windows COM byte order differs. Keep parameter IDs 0–5 in order for DryMute, Algorithm, Sensitivity, ReleaseTime, Encoding and Bypass. Preserve normalized steps and defaults, ±12 dB sensitivity and 6–46 ms grace. Test state marker `0x504d4501` and the six following int32 values in both directions. Test a synthetic Windows Set privately on Mac and reopen a Mac save on Windows.

## Choice of wrapper and GUI

**Recommendation.** Keep the direct Steinberg processor and add one small AppKit editor. This preserves the verified event path and limits the first changes to loading, packaging, views and file I/O. Keep shared view state and behaviour under test. Reassess if the editor grows or another format becomes necessary.

| Option | Maintenance and risk | Licence and performance questions |
| --- | --- | --- |
| Direct VST3 plus Win32 and AppKit | Least change to the working host path. Two views to maintain. Own reference counts, resize, accessibility, focus and lifecycle. | [Pinned interface licence](https://github.com/steinbergmedia/vst3_pluginterfaces/blob/4f547e8e102b47de4a8b8aaf343c73b700786372/LICENSE.txt) is MIT. Retain its notice. Keep painting off the callback. |
| Direct VST3 plus VSTGUI | Shared widgets without changing the event adapter. Requires porting the Windows editor, introducing another dependency and testing both views again. | [VSTGUI terms](https://github.com/steinbergmedia/vstgui/blob/develop/LICENSE) require notices and restrict endorsement. Pin the chosen revision. Compare redraw and idle CPU. |
| JUCE wrapper or JUCE GUI only | Shared UI, lifecycle helpers and additional formats. A new wrapper would need independent proof of legacy output, tuning expression, bus mapping, state and class identity. GUI-only use still adds integration cost. | [JUCE terms](https://github.com/juce-framework/JUCE/blob/master/LICENSE.md) offer AGPLv3 or commercial licensing. Obtain an explicit licensing decision before adoption. Measure callback allocations, event translation and UI cost under load. |

These are engineering estimates. No framework speed comparison has been measured. The project has no selected open-source licence.

## Proposed VST3 work after replay

1. Use the exact interface archive in [setup.ps1](../native/setup.ps1). For a new Mac checkout the following prepares only the headers and licence under the ignored build root.

~~~sh
(
  set -eu
  mkdir -p bench-out/sdk
  cd bench-out/sdk
  rev=4f547e8e102b47de4a8b8aaf343c73b700786372
  curl -fLsS "https://codeload.github.com/steinbergmedia/vst3_pluginterfaces/zip/$rev" -o headers.zip
  echo "6c7ee5e567e9c84f22a5bd037bbd58e3dc922e985e4ab27b583e7dacaef51409  headers.zip" | shasum -a 256 -c -
  mkdir pluginterfaces
  tar -xf headers.zip -C pluginterfaces --strip-components 1
  test -f pluginterfaces/vst/ivstevents.h
)
~~~

2. Extend [CMake](../native/CMakeLists.txt) with an Apple plugin branch. Today `PME_BUILD_VST3=ON` intentionally fails there. Pass `-DVST3_ROOT="$PWD/bench-out/sdk"`, keep Node-generated `probe.inc`, separate the host fixtures from the bundle and restrict Windows libraries, defines and DLL entry points to Windows. Enable OBJCXX only on Apple and use C++20 there too. Link AppKit and CoreFoundation. Implement visible C exports `bundleEntry(CFBundleRef)`, `bundleExit()` and `GetPluginFactory`. Check [Steinberg's loader example](https://github.com/steinbergmedia/vst3_public_sdk/blob/master/source/main/macmain.cpp). Avoid duplicate entry points. The full [SDK and validator](https://github.com/steinbergmedia/vst3sdk) are a separate option. Pin a compatible revision and submodules, check licences and avoid mixing interface versions.
3. First validate loading and state with a generic host view. Then implement `IPlugView` with [kPlatformTypeNSView](https://github.com/steinbergmedia/vst3_pluginterfaces/blob/4f547e8e102b47de4a8b8aaf343c73b700786372/gui/iplugview.h), attach a child to the supplied parent in logical points, test Retina, detach repeatedly, stop timers and release references. Keep the editor available for Test MPE, Panic and capture before any playing trial.
4. Build a CMake [MODULE bundle](https://cmake.org/cmake/help/latest/prop_tgt/BUNDLE.html) with [BUNDLE_EXTENSION vst3](https://cmake.org/cmake/help/latest/prop_tgt/BUNDLE_EXTENSION.html). Follow [Steinberg's format](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Locations%2BFormat/Plugin%2BFormat.html). Set a stable owner-approved reverse-DNS bundle identifier, executable name, BNDL type, short version and build number. Generate moduleinfo with matching SDK tools if used. Finish resources before signing.

~~~text
PitchtoMidiEngine.vst3/
  Contents/Info.plist
  Contents/MacOS/PitchtoMidiEngine
  Contents/Resources/Steinberg-LICENSE.txt
~~~

5. Prove arm64 first. For [Universal 2](https://developer.apple.com/documentation/apple-silicon/building-a-universal-macos-binary) build a separate Release tree with `-DCMAKE_OSX_ARCHITECTURES="arm64;x86_64"` and an explicit, tested deployment target. Ensure every dependency supports both slices. Verify with `lipo -archs`, `file` and `otool -L`. Test each slice in a matching host. Record native Intel versus Rosetta separately. Do not claim Intel support from cross-compilation alone.

## Verification and distribution gates

- **Compare replay first.** Run identical commits, Node versions, suites and order on both systems. Download and extract the Windows smoke manifest from the same Actions run. Use `node native/parity.mjs path/to/windows/native.json bench-out/mac-smoke/native.json`. Compare full runs separately. The comparison requires identical rounded input hashes, native note tuples with IDs and exact bend events. Inspect any input mismatch before attributing differences to DSP. Freeze identical synthetic PCM for diagnosis. The JS comparison omits IDs and reports pitch-only differences separately. The [historical Windows reference](18-v0.1-evidence.md#port-fidelity-and-limitations) already has bend differences against JS. Do not silently relax thresholds or retune the tracker.
- **Validate the bundle.** Run `plutil -lint` on Info.plist, inspect exports with `nm -gU`, run Steinberg validator and pluginval against the outer bundle, then test editor, state, bypass, dry parity, capture, silence, rejection and restart. Compare fixed 32/64/128/256 and variable blocks at both rates, 480/1024 probe scheduling, different onset positions, CPU tails, deadline misses and memory. Preserve failing synthetic cases locally.
- **Install locally.** Quit Live, check for duplicate IDs, then copy the complete bundle to [~/Library/Audio/Plug-Ins/VST3](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Locations%2BFormat/Plugin%2BLocations.html) without replacing an existing copy. Enable VST3 system folders and rescan. Use matching native [Live 11.1+ and VST3 architectures](https://help.ableton.com/hc/en-us/articles/4410323149074-Plug-ins-on-Mac-in-Live-11-1-and-later). A Windows module cannot be loaded on macOS.
- **Prove the route independently.** Follow [the Live test](17-v0.1.md) in a new Set. Monitor a mono audio track into the effect, then MIDI From that track and plugin to a monitored Surge XT VST3 track. Use Channel bends, MPE enabled in Live and Surge, ±48 semitones. With silent input expect 179 accepted, zero rejected and empty tiles at the end. Check receiver audio for C4 (60, 261.63 Hz) steady under E4→F♯4 (64→66, 329.63→369.99 Hz), lower to B3 (59, 246.94 Hz), centred A4 reuse (69, 440 Hz), return and silence. Compare the three negative controls in [the evidence](18-v0.1-evidence.md#receiver-experiment). Sender acceptance alone cannot prove the route.
- **Play only after routing passes.** Test all [NST pitches](17-v0.1.md#play-only-after-the-route-works) including C2 (36, 65.41 Hz), isolated bass versus genuine octave/fifth pairs, both release orders, rapid repeats, held-neighbour bends, six voices, sensitivity, release, high frets and bend headroom. Test both algorithms, Pass/Mute parity, Panic and restart. Record Core Audio settings and measured round-trip delay separately from detector timing. Keep captures local. Phase 4 and live acceptance remain open.
- **Sign last.** For local development use a locally built, appropriately signed bundle, with ad hoc signing only for isolated tests. For distribution sign nested code inside out and the finished bundle with Developer ID Application, hardened runtime and secure timestamp. Verify with `codesign --verify --strict --verbose=2`. Archive with `ditto -c -k --keepParent`, submit via `xcrun notarytool submit` with a Keychain profile and wait for acceptance. Inspect the log. [Apple's notarization guide](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) and [stapling guidance](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow) cover ticket handling. Staple and validate a supported container such as a signed DMG or PKG if offline delivery is needed. ZIP itself cannot be stapled. Test the downloaded package on a clean Mac with Gatekeeper enabled. Keep credentials out of Git and CI logs.

## Prompt for Codex on the Mac

> Read AGENTS.md, docs/03-architecture.md, docs/04-roadmap.md and docs/16 through 19. Inspect Git status and the current CI results. Work on a codex/macOS branch. First build native replay with Apple Clang and compare both trackers at both rates against the same Windows revision using the commands in docs/19-macos-port.md. Diagnose differences before modifying DSP. Then port the existing direct VST3 shell incrementally to macOS arm64, sharing the detector, processor, probe and IDs. Use AppKit for the editor and local capture export. Keep Windows working. Validate the bundle, state, dry parity and synthetic tests, then check independent bends in Live 11 and Surge XT where available. Keep recordings local. Report measured evidence, limitations and any manual checks needed. Do not publish, sign for distribution, change licences or change algorithms.
