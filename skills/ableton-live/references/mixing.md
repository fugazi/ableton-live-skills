> Reference for [SKILL.md](../SKILL.md)

# Mixing: values, measuring and looking

Starting points, not rules. Adapt them to the genre, the tempo and what the meters show.

## Contents

- Gain and order
- Bus compression
- An element that stands out
- Clicks and low cuts
- Comparing with and without
- Measuring a passage
- Looking at the screen

## Gain and order

- Analog models change color with input level. Aim for group peaks near -6 dBFS before adjusting them. On the
  Studer A800, 0 VU equals -12 dBFS.
- For more saturation at the same volume, raise Input and lower Output by the same amount. Whatever comes next gets
  a different signal: check the compressor's gain reduction again.
- Usual order on a drum bus: color (tape), glue (compressor), tone (EQ).
- Before repeating a process on the bus, check what the tracks already have. Two boosts at 60 Hz add up.

## Bus compression

- Release follows the tempo: a quarter note lasts `60000 / BPM` ms (120 BPM is 500 ms). If recovery takes longer,
  the compressor never lets go.
- A slow attack (10 to 30 ms) keeps the punch. A sidechain filter at 100 to 150 Hz stops kick and bass from moving
  the whole group.
- **Level before a compressor.** Lowering the signal that enters it also lowers its reduction, so the output barely moves:
  at 4:1, 1 dB less at the input was 0.3 dB less in the mix. To change the level of the group, use the compressor's Output.
- A threshold cannot be copied from a recipe: lower it until you see the reduction you want (1 to 3 dB for glue).

## An element that stands out

A part can seem louder in one section without being louder. A kick measured the same through a whole track, but alone it
rose 13.8 dB over the gap between hits, and 8.4 dB once the bass came in. The user heard it "too loud" only in the first.

- Compare its level in both sections before lowering it everywhere, and then compare the hit with what is left between hits.
- If only the context changes, automate its fader for that section, with a slow ramp back: 1.5 dB less than in the
  rest of the song was enough there. See [automation.md](automation.md).
- A sidechain that listens before the fader (Pre FX or Post FX) keeps pumping the same after a fader move. One set to
  Post Mixer does not.

## Clicks and low cuts

- A sample that starts abruptly makes a click, and saturation turns it into something crisp. In Simpler, moving the
  volume Attack from 0 to 1 ms took about 9 dB from 1–3 kHz in a kick and left its body as it was.
- Any device change on a track that feeds a sidechain also changes what the sidechain hears.
- A low cut turns the phase around its frequency, so kick and bass add up in another way. Raising one from 28 to 35 Hz on
  a kick tuned to 55 Hz took 0.4 dB from its note, but in the next export the peaks with the bass were 0.6 dB higher.
  Measure the sum, not only the track.

## Comparing with and without

Louder always seems better, so match the level.

1. Warn that the sound will change for a few seconds.
2. Reset the group's held peak (click its number) and let at least one full cycle of the pattern play.
3. Bypass the plugins, reset the peak, measure the same way, and switch them back on in the same step.
4. Compensate with make-up gain. Equal peaks are not equal loudness: after compression, a slightly lower peak can
   sound just as loud. Leave the last dB to the user's ear.

The peak Live shows is the maximum since the last reset, not the current level.

## Measuring a passage

```bash
python3 SKILL/scripts/live.py listen --at 17 --bars 8
```

It plays, checks that it started at bar 17, reads the meters of every track, and stops, also after an error. If Live is
already playing, it only reads (without `--at`) and leaves it playing. Say before and after that you are playing.

- Live starts from the **insertion marker**. `set_current_song_time` and `jump_to_cue` move the playhead, but almost never
  the marker, so do not rely on them. Ask the user to click that bar in an **empty** part of the Arrangement, or do it if
  you may control the screen. To start at bar 1, `raw stop_playback` with Live already stopped is enough. A click on the title of a clip selects the clip and may not move the marker.
- Each reading takes about 0.1 seconds or more, so peaks fall between readings. Compare passages of the same length
  and take the result as relative.
- Different averages on the left and right show whether a pan or an auto-pan moves. A ping-pong echo placed before it
  hides the movement.
- By hand, with `raw start_playback` and `raw stop_playback`: stop once. A second stop sends the playhead
  and the marker back to 1.1.1.

## Looking at the screen

Live does not expose gain reduction. `live.py map --json` includes `output_meter_level` for each track with recent
Remote Scripts, but on a 0 to 1 scale, not in dB: it tells whether a track is sounding, not how loud it is. If you can
see or control the user's screen:

1. Ask for access to Live only, and say why.
2. The main window is enough for the mixer and the device chain.
3. Plugin windows exist only while Live is in front. Opening them takes over the screen, so ask first.
4. Open a window with the wrench button on the device, look, and close it again.
5. A meter moves: take six to eight readings at different points of the bar, at full size.

6. Do not judge a needle by eye when it moves little. Compare its position with its rest position in the same image: one dB
   can be only a few pixels, and "it does not move" was in fact 0.5 to 0.9 dB.
7. Live's Limiter shows its gain reduction in the device view of the main window, so it needs no plugin window.

Without screen access, ask the user to read the needle or send a screenshot.
