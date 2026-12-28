> Reference for [SKILL.md](../SKILL.md)

# Mixing: values, measuring and looking

Starting points, not rules. Adapt them to the genre, the tempo and what the meters show.

## Contents

- Gain and order
- Bus compression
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
- A threshold cannot be copied from a recipe: lower it until you see the reduction you want (1 to 3 dB for glue).

## Comparing with and without

Louder always seems better, so match the level.

1. Warn that the sound will change for a few seconds.
2. Reset the group's held peak (click its number) and let at least one full cycle of the pattern play.
3. Bypass the plugins, reset the peak, measure the same way, and switch them back on in the same step.
4. Compensate with make-up gain. Equal peaks are not equal loudness: after compression, a slightly lower peak can
   sound just as loud. Leave the last dB to the user's ear.

The peak Live shows is the maximum since the last reset, not the current level.

## Measuring a passage

- `raw start_playback` starts from the insertion marker, **not** from `set_current_song_time`. Ask the user to click the
  bar in the Arrangement, or click it if you may control the screen, and read `raw get_transport` before trusting the
  numbers.
- Read the meters in a loop with a fixed duration, and always stop playback at the end, also after an error. Say
  before and after that you are playing.
- Each reading takes about 0.1 seconds or more, so peaks fall between readings. Compare passages of the same length
  and take the result as relative.
- `raw get_track_info` has `output_meter_left` and `output_meter_right`: reading both over a few bars shows whether a
  pan or an auto-pan moves. A ping-pong echo placed before it hides the movement.

## Looking at the screen

Live does not expose gain reduction. `live.py map --json` includes `output_meter_level` for each track with recent
Remote Scripts, but on a 0 to 1 scale, not in dB: it tells whether a track is sounding, not how loud it is. If you can see or control the user's screen:

1. Ask for access to Live only, and say why.
2. The main window is enough for the mixer and the device chain.
3. Plugin windows exist only while Live is in front. Opening them takes over the screen, so ask first.
4. Open a window with the wrench button on the device, look, and close it again.
5. A meter moves: take six to eight readings at different points of the bar, at full size.

Without screen access, ask the user to read the needle or send a screenshot.
