#!/bin/bash
# Validate the extracted archive, including the host test on this CPU.
set -euo pipefail
build="$PWD/bench-out/mac"
cd "$1"
zip=$(basename "$2")
shasum -a 256 -c "$zip.sha256"
scratch=$(mktemp -d "$build/verify.XXXXXXXX")
ditto -x -k "$zip" "$scratch"
cd "$scratch"
bundle="$PWD/PitchtoMidiEngine.vst3"
bin="$bundle/Contents/MacOS/PitchtoMidiEngine"
test -s "$bundle/Contents/Resources/Steinberg-LICENSE.txt"
plutil -lint "$bundle/Contents/Info.plist"
codesign --verify --strict --verbose=2 "$bundle"
lipo -archs "$bin"
lipo -verify_arch arm64 x86_64 "$bin"
otool -L "$bin"
"$build/host-test" "$bundle" "$build/host-fixtures.bin"
curl -fsSL --retry 3 https://github.com/Tracktion/pluginval/releases/download/v2.0.0-beta3/pluginval_macOS.zip -o validator.zip
echo 'd13c260110e9a1d375e9130e79d20439dcdc9f7d0cfcad74a29197dd78d84ac3  validator.zip' | shasum -a 256 -c -
ditto -x -k validator.zip validator
validator=$(find validator -type f -path '*/Contents/MacOS/pluginval' -print -quit)
test -x "$validator"
"$validator" validate "$bundle" --strictness-level 10 --skip-gui-tests \
  --sample-rates 44100,48000 --block-sizes 32,64,128,256 --random-seed 0x504d45 2>&1 | tee validation.log
grep -q '^SUCCESS' validation.log
