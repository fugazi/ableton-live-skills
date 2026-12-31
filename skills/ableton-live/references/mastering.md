> Reference for [SKILL.md](../SKILL.md)

# Premaster and master

Starting points, not a recipe. This workflow was followed from start to finish on two electronic tracks, in Live 12.4.
Adapt the numbers to the music, and let the user judge the sound.

## Contents

- Premaster for an engineer
- Exporting
- DC offset
- Mastering in Live
- Measuring the file
- After listening to the master

## Premaster for an engineer

Ask what the engineer wants: format, bit depth, dither and peak level. "Peaks at -6 dB" is about where the peaks end,
not about lowering the gain by 6 dB.

1. Measure the peak of the whole mix. An export measured as a file is more reliable than a meter over a few bars.
2. Gain to apply = target - measured peak. From -2 dB to -6 dB is -4 dB. Leave about 0.3 dB of margin: chorus, tape and
   free-running modulation change the peak a little in each export.
3. Ask the user to drag a Utility to the main track, before any meter, so the meter shows the level of the file. Then set
   it: `live.py set main utility "Output=-4.3 dB"`. Live's window calls this control Gain.
4. Keep the main fader at 0 dB. The export is taken after it, so using the fader gives the same level, but using both
   adds up. Place the Utility after any compressor or saturator on main, or their sound changes.
5. Afterwards, switch the Utility off to return to the mixing level.

Lowering the output does not repair clipping that happened earlier in the mix. Look for it on the tracks and buses.

## Exporting

The script cannot export. Give the user the exact settings:

| Option | Value |
|---|---|
| Rendered Track | Main |
| Length | Until the last echo or reverb is silent, not until the last note |
| Normalize, Render as Loop, Convert to Mono | Off |
| Sample rate | The one of the project |
| Bit depth | What the engineer asks for. Otherwise 32 bits without dither if another program will process the file |
| Dither | Only when the bit depth goes down (Triangular is a safe choice for 24 or 16 bits), and only once |

Suggest a file name that does not overwrite the previous export.

## DC offset

A constant offset is inaudible, but it wastes headroom. In the file, it is the average of the samples of each channel:
around -40 dB is worth fixing, and below -80 dB is nothing.

- To find the source, look at when the offset appears and disappears, and which track follows the same envelope. Confirm
  it by fixing only that track and measuring a new export.
- Fix it with a Utility at the end of that track: `live.py set "Pad" utility "DC Filter=On"`.

## Mastering in Live

Work in a separate set, with the premaster on **two audio tracks**: one with the chain, and one untouched to compare.

- Check that Warp is off in both clips and that they start at the beginning: see the notes on audio clips in
  [midi-arrangement.md](midi-arrangement.md).
- Do not name a track "Master" or "Main": the name is ambiguous with the main track.
- A usual order: gain and DC filter, low cut around 20 Hz, gentle bus compression (about 1 dB), color, limiter, meter.
- Match the **loudness** that enters the chain, not only the peak. Two premasters with the same peak can differ by several
  LU, and a saved chain then compresses and saturates more or less than it did before.
- Set the level going into each analog model first. Reach the loudness in small steps shared between saturation and
  limiter, and watch the limiter's gain reduction in the loudest section: a few dB at most.
- For a final correction of 1 or 2 LU, the Drive of the last saturator is close to one for one: 1 dB less gave about 1 LU
  less, and the limiter worked less. Export and measure again: a section does not give the loudness of the whole song.
- A true peak limiter with its ceiling near -1 dB leaves room for the conversion to MP3 or AAC.
- Match the level before comparing. A master 8 dB louder always seems better: lower it by the difference in LUFS.
- Before the export, undo what you did to compare: solo, mute and faders.

To reuse the chain, the user groups the devices and saves the rack with the disk icon in its title bar: the script can do
neither. Its values fit one song. In the next one, set again the input gain, the threshold, the drive and the limiter
input, in that order.

## Measuring the file

A section measured in Live is not the loudness of the song. Measure the exported file, whole:

```bash
python3 SKILL/scripts/wav.py "master.wav" --bpm 120 --sections 1,17,49,81 --against "premaster.wav"
```

It only reads the files, and needs no Live. Loudness, true peak, range and tone need ffmpeg installed; without it, the rest
is measured and the output says what is missing. Without `--sections`, there is a row for every 16 bars. Look at:

- **Format and length**: the bit depth that was asked for, and the number of bars of the song.
- **True peak and DC offset**: below the ceiling, and below -60 dB.
- **Sections**: all should rise by a similar amount. If the quiet ones rise much more, the master has lost dynamics.
- **Mono**: the level lost when both channels are added. More than 1 or 2 dB deserves a look at the wide tracks.
- **Tone**: the balance by bands against the premaster, once the difference in loudness is removed. A change
  nobody decided deserves an explanation.
- **Ending**: the tail fades to silence and is not cut.

Report what was measured and what was estimated, and ask the user to listen on more than one system.

When the other file is this same song **before the chain**, add `--chain`. It shows, for each section, what the chain does:

```text
Chain           bars      hits   120–400 Hz  400–2000 Hz
              17–32    -1.1 dB     -30.2 dB     -29.1 dB
              33–64    -2.0 dB     -25.7 dB     -26.6 dB
```

- **Hits**: how much the peak of each beat changed over its level. -2 dB means the chain flattens the hits by 2 dB.
- **Hz**: what the chain adds next to the signal, once gain, delay and fixed EQ are removed. Closer to 0 is more. It counts
  distortion and also the movement of compressors, so use it to compare sections and versions, not as an absolute figure.
- It reads 400 moments of each section, so a difference of about 1 dB means nothing. It adds 10 to 20 seconds.

## After listening to the master

The user hears the master on headphones and monitors, and returns with notes such as "the kick is too loud at 0:33".

1. Turn each time into a bar, and measure the premaster and the master there. MP3 at 320 kbps was not the cause of any
   problem here, but check it if the notes come from one.
2. Decide where the problem starts:

   | What the user hears | Where to fix it |
   |---|---|
   | One element is too loud, or covers another | The mix. The chain cannot move one element alone |
   | One element is harsh, and it already is in the premaster | That track: see "Clicks and low cuts" in [mixing.md](mixing.md) |
   | Harsh or crushed hits only in the master | The chain, and the peaks that push it |

3. Work on copies of both sets. Change one thing at a time, and keep what the user already liked.
4. Export a new premaster with a new number, load it in the mastering set, and compare it by sections with the previous
   one. If only the intended sections changed, the user listens again.
5. If two adjustments of the chain do not solve a note about one element, go back to the mix.

**Cleaner hits.** Lower the Drive of the saturator, and raise the input of the limiter to recover the loudness, 1 dB at a
time. Between two versions of a track, with 3.5 dB less Drive and 2 dB more at the limiter, the master was 1.7 LU quieter
and the chain added 2 to 4 dB less between 120 and 400 Hz in the sections with bass. Part of that came from a better mix.
Watch the gain reduction of the limiter: it now does more work. This does not lower a kick that stands out: with less
saturation it is flattened less.

When the user is happy, say which premaster is the final one. Old versions copied into the project folder may still be
used by clips: check before suggesting to delete them.
