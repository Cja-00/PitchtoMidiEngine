# Phase 2 · Player recording sheet

**Two dates, nine mono WAV files each.** Aim for 45–60 minutes per session including setup, checks and retakes. One continuous recording per card is ideal. If it's easier, send a single uninterrupted file per date with approximate card start times. Keep the performances independent. I will split the audio, mark attacks and releases, build mixtures and handle the scoring files.

## Before recording

1. Use the same guitar, pickup selection, guitar controls, interface, gain and pick on both dates. Use your usual clean playing pickup. Leave room for the loudest double-stop. Roughly −12 to −6 dBFS peak on the firmest playing is a useful setup guide. Turn gain down if clipping and redo the affected card.
2. Record a single **mono instrument/Hi-Z input**, preferably 48 kHz, 24-bit PCM WAV. Native mono 32-bit float WAV is fine. Keep the original files. No amp simulation, pedals, effects, limiter, noise gate, normalization, time stretch, fades or trimming. A monitored amp sound is fine if only clean DI is recorded. Use headphones for any click.
3. Check the open strings with A4 = 440 Hz. From the thickest string 6 to the thinnest string 1, expect **C2, G2, D3, A3, E4, G4** (MIDI 36, 43, 50, 57, 64, 67). Record a quick open-string check before N01 and after Z01, with a gap between strings. Note tuning changes or capo use.
4. Start each card with 2 seconds of untouched DI. Play each listed variation **three times**, with about 2 seconds between attempts. End with at least 3 seconds of room noise after the last mute. No spoken count on the DI. If a take goes wrong, pause and play another. Note which attempt to skip.
5. Use the same order on both dates. Save date A in `recordings/dev/` and fresh date B in `recordings/holdout/`. Do not audition date B through any tracker or use copies from date A. Leave date B sealed for validation. These folders are ignored by Git. The workspace is in OneDrive, so use a separate private folder if local-only storage matters.

## Play in order

Here **6/0** means string 6, fret 0. The upper octave C3 is **5/5** and the near-third-partial G3 is **4/5**. Keep other strings quiet except where instructed. Timing is approximate, and actual note timing will be marked from the recordings.

| File | One repetition of each variation | What matters |
| --- | --- | --- |
| N01.wav | Play 6/0 alone. Do soft and firm near the neck, then soft and firm near the bridge. Separately play once and gently turn the tone knob during the ring, then restore it. | Hold each about 3 s before muting. Keep the pickup selector fixed. Only the last variation changes a control. |
| N02.wav | Play 5/5 alone, mute, pause, then 4/5 alone. Do a soft pair and a firm pair. | Give each note a clean 3 s sustain before stopping. We need isolated upper notes for the mixtures. |
| N03.wav | Pick 6/0 firmly. About half a second later add 5/5 quietly. Half a second later mute only the upper, keep bass ringing for another second, then mute. Repeat with the bass stopped first. | Two different release orders, no bass re-pick. |
| N04.wav | Same as N03, using 4/5 instead of 5/5. Do both release orders. | Let the survivor ring clearly by itself. |
| N05.wav | For 6/0 + 5/5, strike together, then roll bass first, then roll upper first. Repeat those three variations with 6/0 + 4/5. | Make each roll a very short stagger, around 30 ms by feel. Hold each pair about 2 s. |
| N06.wav | Sound the 12th-fret natural harmonic on string 6, mute, pause, then pick the ordinary open 6/0 and let ring. | Light touch over the fret wire. The expected harmonic sounds as C3. |
| N07.wav | Hold 6/0 while picking 4/5 four times, about 125 ms apart (sixteenths at 120 BPM). Keep the first three short. Let the fourth ring, mute bass, then play a short single-note line. | Four distinct attacks even if there is little silence. Note the notes or frets of the closing line. |
| B01.wav | Let open string 4 ring. Pick string 3 fret 2 and bend it up a whole tone, hold, return, then add gentle vibrato. Mute both. | Keep the open string steady. If the whole tone is uncomfortable, use a smaller bend and note it. |
| Z01.wav | Record 30 s of idle DI once. Then repeat the following sequence three times. Muted pick clicks, fret scrape, a deliberate brush for sympathetic ring, one note stopped abruptly, then a note left to die naturally. | Leave gaps between noises. Note which sounds were intended notes. Do not cut the long tail. |

**If time is tight**, send date A N01–N04 first. That lets me check input quality and the isolation needed for mixing. Finish the remaining cards before recording date B. For the secondary rate check, capture an additional native 44.1 kHz N01–N05 pass when practical, in a separate folder. Do not convert the 48 kHz masters.

## Return with each date

Copy [session template](../bench/fixtures/session.txt) into the session folder as `session.txt`. Fill in what you know and flag mistakes, unexpected string noise, changes of gear, retuning and deliberate deviations. Tell me the folder path and whether the recordings may be used locally for this benchmark. No public release or model training is assumed.

For independent label review, I will flag doubtful attacks and mutes by time. Please confirm the intended playing gestures then. A second independent listener should check the pilot annotations before we treat them as validated. No per-string hardware, MIDI transcription or manual sample marking is needed from you for the initial handoff.
