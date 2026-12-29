# 28 · Play PitchtoMidiEngine P6

**Private Windows x64 prototype 0.2.0** · Live 11 Intro · Surge XT · one clean, mixed, mono electric guitar DI. Use the P6 device. The older PitchtoMidiEngine and its projects are separate.

## Quick start

Open **PitchtoMidiEngine P6.als** in `%USERPROFILE%\Music\PitchtoMidiEngine P6 Project`. The plugin is already installed on this rig. This Set keeps the original Surge XT device and its internal channel-bend route. Nothing is armed for recording. Choose the Set named exactly **PitchtoMidiEngine P6**. The two “Check” Sets are diagnostics with a silent Master and no physical DI input. “Paired” Sets hold the internal MIDI and post-Surge recordings from the tests. Keep those for inspection.

1. Start with monitoring low. Select **44.1 or 48 kHz** in the existing driver. Keep a known stable buffer. On this rig Live showed **FlexASIO, 48 kHz, 480 samples, 74.7 ms overall I/O** before guitar tracking. That may feel slow. If a supported interface offers a stable smaller buffer, start by trying 128 samples, then compare 64. Revert on crackles. The prototype cannot remove the interface delay. Turn down any direct hardware monitor if dry guitar masks the synth.
2. In the P6 player Set, check track 1 **DI** uses your mono guitar input, previously UR22mkII input 2. Both DI and Surge use Monitor **In**. Leave transport stopped. Use **DI Mute**, **Ensemble**, **+0 dB**, **16 ms**, **Channel bends**. Start without a noise gate, drive or time effects before the detector.
3. With strings damped, press **Test MPE** once. This temporarily replaces detection with the three-second routing probe. The upper pitch should rise alone, then the lower should dip alone. A new upper should sound straight, followed by the lower returning. Look for 179 sent, zero rejected, empty tiles and a quiet tail. The tiles show the starting MIDI key during a bend. If a note sticks, keep monitoring enabled and press **Panic**. If it persists, lower monitoring and stop the receiver.
4. Start playing only after the probe works. For silence, first check the DI meter, then the MIDI From choices, then the receiver. A correct sender count alone cannot establish sound or bend range.

| String | 6 | 5 | 4 | 3 | 2 | 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| New Standard Tuning | C2 | G2 | D3 | A3 | E4 | G4 |
| MIDI at A4 = 69 | 36 | 43 | 50 | 57 | 64 | 67 |
| Hz at A4 = 440 Hz | 65.41 | 98.00 | 146.83 | 220.00 | 329.63 | 392.00 |

If Live uses different octave labels, follow the MIDI numbers. A short period of **Pass** adds the unprocessed guitar at unity after a 5 ms ramp. **Mute** removes only the dry component. Analysis runs first in both settings. Device or host bypass can stop processing entirely. Dampen the strings before changing tracker, encoding or bypass. These changes, a stop or a seek trigger cleanup when the host continues to process events. Starting transport by itself need not interrupt a monitored note.

## Moving to the intended faster rig

Start with the same plugin, unprocessed input level, sample rate, Surge XT sound and ±48 range. Recheck the selected input and output. An input number or driver saved on this laptop may refer to a different socket or device. Keep the strings muted and the output low until **Test MPE** sounds as expected.

At 48 kHz try a stable 128 samples, then 64, and 32 if it stays clean under your normal project load. Compare with one setting changed at a time. Check the driver's reported input and output delays, actual round trip if available, and any audio dropouts. Use the smallest setting that stays reliable. No need to duplicate this laptop's 480-sample FlexASIO setting. Its reported 74.7 ms belongs to this setup.

P6 analyses the mix on one audio thread. Faster single-thread processing can provide more headroom for small buffers. A faster machine still has to wait for pitch evidence. A missed bass re-pick or a wrong low C can recur. [Which measurements carry over](30-phase6-verification.md#what-changes-on-another-computer).

## Five-minute play check

* Hold a sustained note, swell, then damp it abruptly. Repeat low and high. Listen for early fade, an audible second attack or a tail that keeps going.
* Ring C2 alone. Add a quiet C3 (48, 130.81 Hz), then try G3 (55, 196.00 Hz). Try both mute orders and re-pick each string separately. Does the bass keep sounding on the first ID?
* Play a slow roll, a short strum and a simultaneous Cmaj7. Repeat with a held note under the next gesture. Listen for the missing low member and for partials sounding as new notes.
* Alternate fast picking, string skips and rests. Then hold one string beside a bend and return. Try Pass and Mute. Stop during a bend, restart, and check that the next pitch is straight.
* With the strings quiet, compare **Joint (v0.1)** on the same passages. Check attack immediacy, false starts, usable sustain and independent motion separately. Use the setting that feels most controllable. Preserve the player Set by saving changes under a new name.

## Local listening checks

Before looking at the scores, open **`bench-out/p6-hearing/index.html`** in a local browser. Start at low level, hear each DI reference and rate the four unnamed versions before revealing their identities. Each group includes an exact concealed repeat. The first six trials cover all passages. The next six repeat them with the other Surge XT envelope and a new order. Allow about 12½ minutes to play all the clips once. Mark late, stray, missing or cut notes, then pick a favourite or a tie.

**Review or copy my ratings** lets you keep your notes before closing the page. It does not save them automatically. These excerpts can expose cuts and doubled starts but cannot tell you how a live attack feels.

After listening, use `bench-out/p6-review/index.html` to inspect individual misses and extras by file and deadline. For the broken Cmaj7 open `bench-out/p6-chord/index.html`. Compare the same 7.08 s of DI, direct output and Live output. Check which pitches actually started when the low voice changed. Keep the linked WAVs beside their pages. See [delivery results](29-paired-results.md) and [host checks](30-phase6-verification.md).

## If the low note or a quiet attack goes missing

Raising **Sensitivity** lowers the onset threshold. Try a single 3 dB step for a consistently weak instrument. Raising it can trigger handling noise and cannot extend the pitch range. **Release** changes dropout grace from 6 to 46 ms. More grace can blur a fast mute. The gate is one part of the decision. A lost waveform estimate can end a loud note.

This build kept all three isolated sustainer notes across every [tested start position](30-phase6-verification.md#sensitivity-to-attack-placement), with delays on damping. It can merge repeated bass strikes, replace part of a rolled chord with a low C, pull a held high note flat or leave a note sounding after a string fades. Releasing the two members of a real octave independently is still difficult. Keep **Panic** in reach and check both stopping and starting before relying on either tracker.

## Rebuild the route in an empty Set

Use the P6 **audio effect** on the DI audio track. Enable Live's MPE Mode on the device where offered. On the destination MIDI track load Surge XT VST3, enable Live MPE Mode and the synth's own MPE mode, use a polyphonic short-release sound and verify **±48 semitones** on members after changing patches. Use **MIDI From → DI → PitchtoMidiEngine P6**. The member channels are 2–7, with manager on 1. No virtual port is required on the internal route. Leave **Channel bends** selected. The probe sends the configuration one controller per block. Normal guitar detection relies on the receiver already being set appropriately.

For the pitch targets see the [routing table](17-v0.1.md#run-test-mpe). For the earlier receiver evidence see [18](18-v0.1-evidence.md). Use the optional eight-second local ring only if you want it. **Arm capture** records pre-switch mono DI and sender events into memory. **Freeze capture** stops the ring. Save writes local private files under `%LOCALAPPDATA%\PitchtoMidiEngine\Captures`. Discard releases it. No capture is needed for playing.

## Install, verify and roll back

The private archive is `bench-out/p6-package/PitchtoMidiEngine-P6-0.2.0-Windows-x64.zip`. It contains one complete `PitchtoMidiEngine P6.vst3` directory with its x64 module and four notices. No guitar audio, presets, DAW Sets, captures, controller state, dependencies to download at runtime or vendor plugins are included. Keep it local.

* With the DAW closed, run `.\native\install-p6.ps1` from this checkout for the first install. It checks the unpacked validated package and refuses to replace an existing P6. The default destination is `%LOCALAPPDATA%\Programs\Common\VST3`. For manual installation, extract the entire directory into a folder already scanned for VST3. Avoid duplicates. Leave `PitchtoMidiEngine.vst3` untouched.
* Start Live and search Plug-ins for **PitchtoMidiEngine P6**. Keep system scanning for Surge and the existing custom folder. Rescan if necessary. The new class ID and state are distinct. Adding the device to a new track starts in **Pass**. Set **Mute** for synth only.
* To roll back, first save any work under a new name. Close Live and move only the whole **PitchtoMidiEngine P6.vst3** folder out of all scanned locations. Reopen your unchanged v0.1 Set. A saved P6 Set still needs its own plugin. The P6 Joint setting is a tracker fallback only.

## Rebuild locally

Run from the project root with the [pinned local tools](18-v0.1-evidence.md), Python, Node and the verified validator at `bench-out/toolchain/pluginval.exe`. The legacy CMake default remains off for P6. The new scripts explicitly select the separate project.

~~~powershell
.\native\build-p6.ps1 -Test -BuildName p6-repro
.\native\package-p6.ps1 -BuildName p6-repro -Tag p6-local-check
Get-FileHash -Algorithm SHA256 bench-out\p6-local-check\*.zip
~~~

Choose fresh names for repeat builds. The tested module SHA-256 is `fa7d4c215edd49354e0c850b8c4f58f259e112d7e2420afdb30e962ef9f75dd8`. ZIP SHA-256 is `cd597db30b71b0e45d0fe16cb9316de51214ea291226bdfe4c6526b74a196d66`. Two separate build directories produced byte-identical ZIPs. The validator passed strictness 10 headless. Native host tests include the Windows editor, state recall and sample-accurate control changes. Validation does not establish the timing of a physical instrument or sound card.
