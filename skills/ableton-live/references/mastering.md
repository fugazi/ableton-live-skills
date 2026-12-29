> Reference for [SKILL.md](../SKILL.md)

# Premaster and master

Starting points, not a recipe. This workflow was followed from start to finish on one electronic track, in Live 12.4 on
macOS. Adapt the numbers to the music, and let the user judge the sound.

## Contents

- Premaster for an engineer
- Exporting
- DC offset
- Mastering in Live
- Measuring the file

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
- Set the level going into each analog model first. Reach the loudness in small steps shared between saturation and
  limiter, and watch the limiter's gain reduction in the loudest section: a few dB at most.
- A true peak limiter with its ceiling near -1 dB leaves room for the conversion to MP3 or AAC.
- Match the level before comparing. A master 8 dB louder always seems better: lower it by the difference in LUFS.
- Before the export, undo what you did to compare: solo, mute and faders.

To reuse the chain, the user groups the devices and saves the rack with the disk icon in its title bar: the script can do
neither. Its values fit one song. In the next one, set again the input gain, the threshold, the drive and the limiter
input, in that order.

## Measuring the file

A section measured in Live is not the loudness of the song. Measure the exported file, whole. With ffmpeg installed:

```bash
ffmpeg -hide_banner -nostats -i "master.wav" -af ebur128=peak=true:framelog=quiet -f null -
```

It prints integrated loudness (LUFS), range (LRA) and true peak. Also check:

- **Sections**: all should rise by a similar amount. If the quiet ones rise much more, the master has lost dynamics.
- **Mono**: the loudness lost when both channels are added. More than 1 or 2 dB deserves a look at the wide tracks.
- **Tone**: the balance by bands against the premaster. A change nobody decided deserves an explanation.
- **Ending**: the tail fades to silence and is not cut.

Report what was measured and what was estimated, and ask the user to listen on more than one system.
