# Play guitar through a synth in Ableton Live on Mac

[Download the Mac plugin ZIP](https://github.com/Cja-00/PitchtoMidiEngine/releases/download/v0.1.0-mac.1/PitchtoMidiEngine-0.1.0-macOS-Universal.zip) · [Release notes and checksum](https://github.com/Cja-00/PitchtoMidiEngine/releases/tag/v0.1.0-mac.1)

This is a **test build**. The packaged plugin passed [automated checks on both Mac architectures](19-macos-port.md#mac-test-build-1). We need your help checking Live routing, independent bends and playing feel on a real rig.

Use a Mac with Apple Silicon or Intel, macOS 13 or newer, Ableton Live 11.1 or later and [Surge XT](https://surge-synth-team.org/surge-xt/#downloads) with its VST3 installed. The plugin listens to the guitar and sends notes to Surge. Surge makes the synth sound. No developer tools, MIDI port or GitHub account required.

## Install

1. Quit Live. Double-click the downloaded ZIP to extract **PitchtoMidiEngine.vst3**. Keep the bundle intact.
2. In Finder press **Shift–Command–G**, paste `~/Library/Audio/Plug-Ins/VST3/` and press Return. If needed, open `~/Library/Audio/Plug-Ins/` and create the **VST3** folder.
3. Drag **PitchtoMidiEngine.vst3** into that folder. Keep just one copy on Live's scan paths. Reopen Live, go to **Preferences → Plug-Ins**, enable **Use VST3 Plug-In System Folders** and click **Rescan**. Search for **PitchtoMidiEngine**. [Ableton's Mac guide](https://help.ableton.com/hc/en-us/articles/209068929-Using-AU-and-VST-plug-ins-on-macOS)

**If macOS blocks the scan**, this test build is ad hoc signed and has no Apple Developer ID or notarization. Check the source and ZIP checksum before trusting it. Review [Apple's guidance](https://support.apple.com/en-us/102445) for the specific item in **System Settings → Privacy & Security**. Only use an item-specific approval if offered and you trust this build, then rescan. If there is no option or a damage or malware warning appears, stop and report the exact message. Leave system protections enabled.

## Connect two tracks

Use a blank Live Set and start at low volume. Plug the guitar directly into the instrument input on your audio interface. In Live choose that interface, **44.1 or 48 kHz**, and try a **128-sample** buffer.

| Track | Settings |
| --- | --- |
| Audio track named **Guitar** | Choose the guitar's **mono** input. Set Monitor to **In**. Add **PitchtoMidiEngine**. Choose **Mute** for DI monitoring, **Joint**, **Channel bends**, **+0 dB** and **16 ms**. |
| MIDI track named **Synth** | Add **Surge XT VST3**, select a simple polyphonic patch and set Monitor to **In**. Set the two **MIDI From** menus to **Guitar** and **PitchtoMidiEngine**. |

Right-click the Surge device's title bar in Live and enable **MPE Mode**. Enable it on the guitar effect too if offered. Inside Surge, enable MPE and set the member pitch-bend range to **±48 semitones**. [Live MPE instructions](https://www.ableton.com/en/live-manual/11/editing-mpe/)

## Check sound before playing

1. Mute the strings, leave both tracks monitored and click **Test MPE** once. Listen for two notes bending independently, a new note starting in tune and then silence. Expect **179 sent, 0 rejected** with empty voice tiles at the end. Counts alone do not prove the synth received the bends.
2. Play one note, then let a low note ring while bending a higher one. Try **Pass** to hear the dry guitar too. **Panic** releases the plugin's notes while Live is processing.
3. If silent, check that Surge responds to a drawn MIDI note. If Test MPE works but playing does not, check the guitar input meter and mono input choice. If the effect is absent from MIDI From, send a screenshot of the two menus.

Please report Mac model, macOS and Live versions, buffer size, whether Test MPE bent the notes separately, and how playing felt. Recording is optional. **Arm capture → Freeze capture → Save capture** stores up to eight seconds of dry guitar and sender data locally under `~/Library/Application Support/PitchtoMidiEngine/Captures/`. Keep recordings private.

To uninstall, quit Live and move only **PitchtoMidiEngine.vst3** out of the VST3 folder.

---

## Optional developer test

The steps below test the detector offline using generated signals. Skip them for playing in Live. The test covers Joint and Selective tracking at 44.1 and 48 kHz.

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
