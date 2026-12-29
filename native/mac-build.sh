#!/bin/bash
# From the repo root on macOS. No global installs, DAW access or signing keys.
set -euo pipefail
build="$PWD/bench-out/mac"
sdk="$PWD/bench-out/mac-sdk"
rev=4f547e8e102b47de4a8b8aaf343c73b700786372
mkdir -p "$sdk"
if [[ ! -d "$sdk/pluginterfaces" ]]; then
  curl -fsSL --retry 3 "https://codeload.github.com/steinbergmedia/vst3_pluginterfaces/zip/$rev" -o "$sdk/headers.zip"
  echo "6c7ee5e567e9c84f22a5bd037bbd58e3dc922e985e4ab27b583e7dacaef51409  $sdk/headers.zip" | shasum -a 256 -c -
  mkdir "$sdk/pluginterfaces"
  tar -xf "$sdk/headers.zip" --strip-components 1 -C "$sdk/pluginterfaces"
fi
cmake -S native -B "$build" -G 'Unix Makefiles' -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES='arm64;x86_64' -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 \
  -DPME_BUILD_VST3=ON -DVST3_ROOT="$sdk"
cmake --build "$build" --parallel 3
ctest --test-dir "$build" --output-on-failure
version=$(awk '/^[[:space:]]*project\(PitchtoMidiEngine VERSION / {print $3}' native/CMakeLists.txt)
zip="PitchtoMidiEngine-$version-macOS-Universal.zip"
cd "$build"
ditto -c -k --keepParent PitchtoMidiEngine.vst3 "$zip"
shasum -a 256 "$zip" > "$zip.sha256"
