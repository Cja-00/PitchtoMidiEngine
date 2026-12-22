# Test PitchtoMidiEngine on a Mac

**Want to play guitar through Ableton Live?** The v0.1.0 plugin runs on Windows x64 only. There is no Mac VST3 to install or scan yet. These steps test the detector offline using generated signals. You won't hear a synth, and the test does not access your microphone or guitar input.

**What we want to learn** is whether the native detector makes the same note decisions as the JavaScript reference on your Mac. The test covers Joint and Selective tracking at 44.1 and 48 kHz. Apple Silicon is the tested configuration. An Intel run is experimental.

## 1. Prepare Terminal

Open **Applications → Utilities → Terminal**. Run the following two commands.

~~~sh
uname -m
xcrun clang++ --version
~~~

On an Apple Silicon Mac expect `arm64`. If you see `x86_64` on Apple Silicon, reopen Terminal without Rosetta. On an Intel Mac, `x86_64` is correct. If the compiler is missing, run `xcode-select --install`, finish [Apple's developer tools setup](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools), then try again. Our reference run used macOS 15 and Xcode 16.4 with Apple Clang 17.

You need CMake 3.24 or newer and Node.js 24. If you already use [Homebrew](https://brew.sh/), install [CMake](https://formulae.brew.sh/formula/cmake) and [Node 24](https://formulae.brew.sh/formula/node@24) as follows. The PATH change applies to this Terminal session only.

~~~sh
brew install cmake node@24
export PATH="$(brew --prefix node@24)/bin:$PATH"
~~~

Alternatively, use the [CMake download](https://cmake.org/download/) and [Node.js 24.24.0 macOS installer](https://nodejs.org/dist/v24.24.0/node-v24.24.0.pkg). If you placed CMake.app in Applications, run `export PATH="/Applications/CMake.app/Contents/bin:$PATH"`. Check that both commands work before continuing.

~~~sh
cmake --version
node --version
~~~

## 2. Get the source and run the test

No GitHub account, DAW, VST3 SDK, npm install or recordings are needed. Run this block once in the same Terminal window. It creates a folder called `PitchtoMidiEngine` in your home folder. If you already cloned it there, skip the clone line and enter the existing folder.

~~~sh
cd "$HOME"
git clone https://github.com/Cja-00/PitchtoMidiEngine.git
cd PitchtoMidiEngine
git rev-parse --short HEAD
~~~

Run the following block from that folder. Allow several minutes. The commands stop at the first failure.

~~~sh
(
  set -e
  cmake -S native -B bench-out/native -G "Unix Makefiles" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER="$(xcrun -f clang++)" \
    -DCMAKE_OSX_ARCHITECTURES="$(uname -m)" -DPME_BUILD_VST3=OFF
  cmake --build bench-out/native --parallel 3
  node native/compare.mjs "mac-smoke-$(date +%Y%m%d-%H%M%S)"
  node --test --test-isolation=none bench/*.test.mjs
  echo "Mac detector checks completed"
)
~~~

## 3. Report what happened

Look for **Mac detector checks completed** and **74 tests passed** on v0.1.0. Each comparison line should show `starts differ 0` and `notes differ 0`. A nonzero `traces differ` count can reflect a pitch-bend difference even when the notes match. Please report it. See the [known cross-platform differences](19-macos-port.md#first-hosted-comparison).

Send the person who shared this project the short commit ID, Mac chip, macOS version, Node and compiler versions, test totals and any lines with differences. If it stops early, include the first error. Remove your username and personal paths from any output before sharing. Keep recordings and the generated `bench-out/` folder private.
