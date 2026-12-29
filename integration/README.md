# Integrating the guitar tracker

Use **0.5.0 Clarity** for the initial port. Run the other project's current implementation unmodified beside it. Once input, timing and channel behaviour agree, compare **0.6.0 Focus** from the corrected player build. The [results and failure cases](../docs/45-integration.md) explain why both are worth keeping.

Both versions accept one clean mixed electric guitar DI. No training, model files, recordings, live host or commercial plug-ins are needed to build the detector. The historical player kits and private data are outside Git.

## Build a standalone detector

From this repository's root, use a 64-bit C++20 toolchain, CMake 3.24+ and Python 3.10+ with its standard library. These commands assume a working CMake generator and compiler. On the original Windows toolchain, use the PowerShell setup below first.

~~~sh
cmake -S integration -B build-clarity "-DPME_ENGINE_VERSION=0.5.0" -DCMAKE_BUILD_TYPE=Release
cmake --build build-clarity --config Release --parallel 3
ctest --test-dir build-clarity -C Release -V

cmake -S integration -B build-focus "-DPME_ENGINE_VERSION=0.6.0" -DCMAKE_BUILD_TYPE=Release
cmake --build build-focus --config Release --parallel 3
ctest --test-dir build-focus -C Release -V
~~~

The [example](example.cpp) feeds C2 and silence at both rates. The second test checks **reproduction**, including one musical failure per rate in the [Windows reference](pairs.json). For strict musical scoring run `python -B integration/pairs.py build-focus/hold-test` with the actual executable path, adding `.exe` on Windows and `Release/` for a multi-config build. It reports every failing row and exits nonzero for the known late release. Pass `--seconds 300` to exercise the longer separate stability test. Other compilers or architectures may change exact numbers. Inspect differences before adopting a new baseline.

### Embed in a CMake project

Pin a checkout of this repository under your own source tree. Select **one** version in each build. The [CMake target](CMakeLists.txt) exports the verified sources during configuration. Only the detector links into the parent. Python runs at configure time.

~~~cmake
set(PME_ENGINE_VERSION "0.5.0" CACHE STRING "Tracker under test")
add_subdirectory(vendor/PitchtoMidiEngine/integration)
target_link_libraries(your_audio_target PRIVATE PitchToMidi::detector)
~~~

Both exports define `pitch::Engine` and related types, with different layouts. Avoid linking the two libraries into the same program. For a same-process comparison, use the 0.6.0 export with `options.rapid = pitch::clarityDefault` or `pitch::focusDefault` in **separate** engine instances, or compare in separate processes. Retain the independent 0.5.0 export as the control. Its stream matched the Clarity setting inside Focus on the [tested performances](../docs/43-v0.6-verification.md#the-original-performances).

### Other build systems

~~~sh
python -B integration/export.py 0.5.0 --out build-clarity-src
python -B integration/export.py 0.6.0 --out build-focus-src
~~~

For each chosen tree, compile **only `engine.cpp`** with C++20, preserve the adjacent headers and include `engine.hpp`. Disable fast math and floating-point contraction as in the CMake target. Keep test hosts, replay, VST3 wrapper and editor outside your detector target. Do not mix the versioned headers with the base headers in `native/`. The flat export includes wrapper sources for inspection. Building the wrapper still needs the full repository for Node-generated fixtures and the VST3 headers.

[export.py](export.py) applies the existing version transformations in order and checks each file before writing. It refuses to replace modified exports. Use a separate directory for local edits. The [Clarity manifest](0.5.0.json) and [Focus manifest](0.6.0.json) pin the original staged files. Only the checkout prefix in generated CMake paths is normalized to `@REPO@/` for hashing. Use `--check` to verify generation in memory. The original lab staging and packaging scripts depend on private receipts and remain available to audit the experiments.

## Streaming contract

~~~cpp
#include "engine.hpp"

// Allocate and prepare away from the audio callback. Keep one instance per DI.
pitch::Engine engine;
pitch::Options options;
options.model = pitch::Model::Coupled;
engine.prepare(48000);

// For each finite mono sample in chronological order
pitch::Batch events{};
engine.push(sample, options, events);
// Check events.overflow, then process events.e[0..events.n) in order.
~~~

- **Select the player explicitly.** A plain `Options{}` uses `Model::Legacy`. Set `Coupled` and leave the version's default `rapid` flags intact. The player starts at +0 dB sensitivity (threshold 0.002) and 16 ms release grace. Actual release timing also depends on the evidence. No extra input normalization, AGC, guitar-string channels, labels or future samples.
- **Input.** Use 44,100 or 48,000 Hz. Advance by one sample per call and preserve state across blocks. Match the wrapper's finite mono input and analysis clamp to ±4. Tap the detector before the 5 ms dry ramp. Pass means unity and Mute silences dry output only. Host bypass has its own lifecycle.
- **Delivery.** A batch returned while observing source index `u` can first request `u + 1`. The wrapper holds the batch until the next sample, including the first sample of the next callback. Keep same-sample ordering. Report actual receipt or charge block collection, processing and scheduling. Never backdate a confirmed note to an estimated pick.
- **Events.** A fresh batch holds up to 64 messages. Channels are one-based. Six member channels 2–7 use a lower-zone manager on 1. Set the receiver's member range to ±48 semitones. VST3 channel numbers are zero-based. Maintain stable IDs through bends, and retire them on Off. Convert velocity from amplitude separately from confidence.
- **Recovery.** Track successfully delivered notes outside the engine. On a discontinuity, sample-rate or tracker change, queue loss or overflow, stop pending delivery, release any sounding voices, centre bends and reset safely. `reset()` clears internal tracking without sending Offs. Repeat `prepare` when the sample rate changes. The generated `plugin.cpp` is the reference for transport, failed writes and dry switching. Keep file I/O, logging, allocations, locks and unbounded queues off the audio thread.

| Message | `value` | `amount` | Order and meaning |
| --- | --- | --- | --- |
| Bend | 0–16383, centre 8192 | 0 | Establish the member pitch before On. Preserve updates and centre after Off. |
| On | MIDI key | Velocity 1–127 | Start a new ID. A re-pick ends the previous ID first. |
| Off | MIDI key | 0 | Close the matching channel, key and ID. |
| Control | Controller | Controller value | Used by the wrapper's setup probe. Handle separately from detected notes. |

The [replay protocol](../native/replay.cpp) uses little-endian int32 fields for sample rate, frame count, mode **13** and block width (0 for variable, otherwise 1–256), then float64 mono samples on the tested Windows host. Each JSON line returns events as `[u, kind, channel, value, amount, id]` with kind 0/1/2/3 in On/Off/Bend/Control order. Use the versioned executable with no experiment environment overrides. These are observation indices. For scheduled comparisons use the [benchmark clock](../docs/02-benchmark.md#replay-and-timing).

## Windows x64 VST3

Use PowerShell 7, Python, Node 24.24.0 and the [pinned tools](../native/setup.ps1). The setup script downloads CMake, LLVM-MinGW and Steinberg interfaces. Skip setup when the toolchain is already installed.

~~~powershell
./native/setup.ps1
$tools = Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'
$env:Path = "$tools\compiler\bin;$tools\cmake\bin;$env:Path"
$env:CMAKE_GENERATOR = 'MinGW Makefiles'
$env:CXX = 'clang++.exe'
./integration/build-windows.ps1 -Tools $tools
~~~

[build-windows.ps1](build-windows.ps1) runs the host and control tests and checks each module against the historical SHA-256. Outputs are under `bench-out/integration/<version>/build/`. Use `-Version 0.6.0` for one. This does not install, scan, sign, package or publish the plug-ins. Keep the entire VST3 bundle with its notices for local testing. Rebuilding with a different compiler can change the hash. Do not assume a new binary is the tested player.

The two VST3 class IDs and state versions are distinct. The wrapper exposes Clarity / Articulate in 0.5 and Focus / Clarity in 0.6. Keep those identities for recall of old sessions. A new product needs its own identities and an explicit migration plan. The existing Mac prerelease belongs to 0.1.0 only.

## More checks

The Python benchmark tests use NumPy (tested with Python 3.13.7 and NumPy 2.3.3). The JavaScript suite uses Node built-ins. None of these commands need the original recordings.

~~~sh
python -B -m unittest discover -s bench -p "test_*.py"
node --test --test-isolation=none bench/*.test.mjs
node bench/v06_check_home.mjs
~~~

See [handoff notes and test evidence](../docs/45-integration.md) for interpretation. No project license has been selected. Confirm rights before distributing an integration, and check separate terms for external plug-ins, SDKs, recordings and any models.
