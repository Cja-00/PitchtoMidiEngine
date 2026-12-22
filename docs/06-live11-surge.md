# Phase 2 · Surge XT and Ableton Live 11 test sheet

**v0.1 update.** Start with the [installed VST3 and player checklist](17-v0.1.md). The [direct receiver experiment](18-v0.1-evidence.md) found that sending setup one CC per block preserved the two bends in Surge XT 1.3.4. The [Live 11.3.43 check](18-v0.1-evidence.md#live-11-routing-check) also passed using the internal source on this rig. The original Phase 2 inventory and optional controls follow.

**Selected rig.** Windows build 26200, Ableton Live 11 Intro 11.3.42 and Surge XT 1.3.4. Standalone and VST3 were found. The user accepts a dedicated virtual MIDI port as a fallback. No audio was played and no application settings were changed during the offline check.

## What I need from the player

The [latest inventory](09-phase2-review.md) adds the UR22mkII hardware input and output to the original scan described below. They do not establish a dedicated loopback path. The recording session used Input 2 through FlexASIO, shared WASAPI and a 480-sample buffer. Record the actual host settings again for the integration session.

- Tell me which **interface, ASIO driver, sample rate and buffer** you normally use. The installed driver list alone cannot identify the active audio path. Confirm when the interface and headphones are connected and we can use a new, empty Live Set for audible tests. Save other work first.
- Tell me if you have a preferred **scriptable VST3 MIDI-output audio effect** or event monitor that can play this exact test. The installed effect names do not establish that capability. MIDI Guitar reacting to a guitar recording would add a detector to this test. A MIDI clip on an instrument track alone cannot verify a plug-in's event output.
- For the fallback we need one **dedicated sender → receiver MIDI loopback pair** available to desktop programs. Suggested name `PitchMPE-Test`. If available, provide a second isolated pair named `PitchMPE-Return` for logging Live output. Tell me the actual endpoint names. The return pair is optional. No other apps should transmit to the test input. The current scan shows only the Microsoft GS Wavetable Synth output, no WinMM input. Windows MIDI Service is running, but it does not supply a visible test pair on this rig. No driver has been installed. See [Ableton's virtual bus guide](https://help.ableton.com/hc/en-us/articles/209774225-Setting-up-a-virtual-MIDI-bus).
- If you run the session independently, save [rig notes](../bench/fixtures/rig.txt), untrimmed synth WAV, screenshots of routing and MPE settings, a copy of the recorded MIDI clip or Set if possible, and any raw capture in `captures/<run>/`. Include a short account of what you heard. Otherwise I can handle the logs and scoring once we have the endpoints.

## Receiver and control

1. Start at a comfortable low monitor level. Use Surge XT in poly mode with one scene, one sine-like oscillator, short attack, no unison, modulation, effects or glide, and A4 = 440 Hz. Record patch, envelope release and bend smoothing. Enable **MPE** in the Surge header. Right-click it and set the current member range to **±48 semitones**. Recheck after patch load. Use the same sound and settings in standalone and VST3. [Surge XT manual, MPE Settings](https://surge-synthesizer.github.io/manual-xt/)
2. For an independent reference select only the test input in standalone Surge. Start recording through a calibrated loopback or DAW return, then send `base` once with the Windows tool below. Leave time for release. Close the standalone receiver before opening the same port in Live if the driver is single-client. Test the long-release version separately.
3. In an empty Live Set choose the intended driver, rate and buffer. On a new MIDI track insert the Surge XT VST3 and enable MPE Mode on the Live device as well as inside Surge. Where available, select MPE Lower Zone, manager 1 and last member channel 7. Set up a separate audio track to record the synth output without routing it back. Avoid doubling the monitored sound. [Live 11 manual §§11.5–11.6](https://www.ableton.com/en/live-manual/11/editing-mpe/) · [Zone configuration](https://help.ableton.com/hc/en-us/articles/4409113250322-MPE-Zone-Configuration)
4. **Internal source test.** With a suitable scripted audio effect on a monitored audio track, check that it exposes MIDI out and source MPE Mode. On the receiving MIDI track select the audio track and the emitting device in the two MIDI From choosers, Monitor In. Log whether the source is offered. Test legacy MPE controller events and native note-expression events separately when exposed. Repeat with source MPE Mode disabled, then enabled after a Set reload. Record any missing bus or option exactly. Use the plugin’s Test MPE button for this boundary. The Windows sender below exercises the external port route.
5. **Port fallback.** In Live's Link/Tempo/MIDI preferences enable Track and MPE on the test **input**. Select just that port on the Surge track and Monitor In. Leave Sync, Remote and echo back to the source port off. Arm and record both the MIDI and isolated synth audio. If a second pair is present, a separate monitored MIDI track can mirror the input to the MPE-enabled return output. This is evidence of Live's routing, not a tap inside Surge. Never route the return back to the source. Check live monitoring and subsequent playback separately.
6. **No-port control.** Use two hand-drawn overlapping notes and per-note pitch envelopes in Live's Note Expression editor to check that the destination can play independent curves. Use the timeline below, set the third note straight and record audio. This can check the receiver without any external equipment. It cannot force a particular member reuse or prove the audio-effect path.

## Send only after selecting and checking the test port

From the repository in PowerShell. The first two commands are offline. `bench-out/route` has already been generated locally. To regenerate in another checkout use `node bench/cli.mjs probe bench-out/route` into a new folder.

~~~powershell
.\bench\midi-port.ps1
.\bench\midi-port.ps1 -Check -ScriptPath .\bench-out\route\probe\48000\base.wire.json
~~~

The explicit send command below uses a placeholder endpoint name. Replace it with the exact dedicated **output** name. Use a fresh log path for every take. Add `-ReturnPort 'PitchMPE-Return'` only with a correctly wired, dedicated return **input**. Start recording before sending. No receiver is opened by default.

~~~powershell
.\bench\midi-port.ps1 -Send -Port 'PitchMPE-Test' -ScriptPath .\bench-out\route\probe\48000\base.wire.json -LogPath .\captures\standalone-01.json
node bench/cli.mjs score bench-out/route/probe/48000/base.ref.json captures/standalone-01.json bench-out/send-01 48 sent
~~~

With a return capture, score that file again using a fresh output folder and `48 received`. Keep all raw controller messages and compare RPN setup and range separately. Output times are Windows high-resolution call-start stamps. Return timestamps are callback observations on the same clock. PowerShell scheduling and OS queues can introduce jitter and simultaneous events may serialize. Treat the one-sample reuse gap as a requested interval. Check measured send deltas before attributing an error to the receiver. The SMF export is an exchange artifact. A DAW import may remap channels, tempo or controllers.

## What to expect

Times below are relative to first On. A 500 ms setup precedes it. The sender configures a lower zone with members 2–7, manager bend ±2 and member bends ±48. The base sequence contains 179 MIDI messages, including setup.

| Time | Expected sound |
| --- | --- |
| 0–200 ms | C4 alone, MIDI 60, 261.63 Hz. |
| 200–400 ms | Add E4, MIDI 64, 329.63 Hz. |
| 400–600 ms | E4 rises to F♯4, MIDI 66, 369.99 Hz. C4 stays still. |
| 800–1000 ms | C4 falls to B3, MIDI 59, 246.94 Hz. F♯4 stays still. |
| 1200 ms | Release the bent upper, centre its member and immediately start A4, MIDI 69, 440 Hz. No scooped attack or retuned release tail. |
| 1400–1600 ms | Lower voice returns to C4. A4 stays still. |
| 1800 / 2000 ms | Lower then upper release. Silence after the patch tail. |

First check `base` at the normal rig setting, then `oneSample`, `block64` or `block256`, `swap`, `transpose` and `prebend`. Repeat at 44.1 and 48 kHz, 64 and 256 samples, with short and long release. `mismatch` intentionally requests ±24 while retaining ±48 wire movements. Run last on an isolated receiver and restore ±48. If ignored, log that. Stop, seek and restart mid-bend in a separate test. Stop the external sender as well when testing source reset. Live transport stop alone does not stop an external source. Verify no stuck notes and a centred first attack on restart.

Compare source log, return or destination capture, recorded expression and audio. Inspect the central 100 ms of each stable pitch plateau against the direct control, with ±5 cents provisional tolerance. Timing, stale pitch, shared bend and release faults are separate outcomes. Route status stays **unverified** until audible evidence and logs exist. The [architecture probe](03-architecture.md#detector-free-probe-for-phase-2) defines remaining DI and wrapper checks.
