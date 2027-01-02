> Reference for [SKILL.md](../SKILL.md)

# Remastering and lengthening a stereo file

For a finished track with no project left: only a stereo WAV, to be mastered again, lengthened, or both. The method comes
from one release: five electronic tracks at a fixed tempo, of about 5 minutes each, lengthened to about 6. With live playing, or a
tempo that moves, the joins need more care than what is written here.

## Contents

- What a stereo file allows
- Before proposing
- A sketch before touching Live
- Joining two parts
- A break from the groove itself
- Building it in Live
- Checking and delivering

## What a stereo file allows

- Level, tone, width and dynamics change for everything at once. A kick cannot go down alone; a low shelf also moves the bass.
- Each **section** can have its own level and EQ, which solves most complaints: an intro too dark next to the groove, or a
  groove that enters too loud.
- Clipping and limiting already in the file stay there. Ask for the cleanest source: an earlier export, a version before the
  limiter, the file inside an old project. Compare two candidates with `wav.py A --same B`: a file named "-6 dB" can be the
  same master, only quieter.
- Stem separation helps in short passages, such as taking the chords down in a few bars. Ask the user to listen for artifacts.

## Before proposing

1. Measure the file: `wav.py "track.wav" --bpm N`. Level, true peak, mono, DC offset, silence at both ends.
2. Confirm the tempo over the whole file, not over the first bars. An error of 0.01 BPM is 25 ms after five minutes.
3. Write the real section map in bars. Note the bars that cannot be repeated: fills, a missing kick before a change, the
   cymbal that announces a section, a last hit.
4. Propose the new structure with bars and minutes, which bars of the original each part comes from, and the chain. Wait for
   the answer.

## A sketch before touching Live

Build the new structure as one WAV outside Live, without any processing, and let the user hear it. Joins are cheap to redo
there, and the user judges only the structure. Write it as a new file: never over the source.

When it is approved, cut it in sections, with the joins already inside the files. Live then only needs a few clips, one per
section, and nothing to edit by hand.

## Joining two parts

Measuring 50 ms around the join finds clicks, and nothing else. Before joining bar A with bar B, compare the bars around it:

- **Every beat has its kick.** A fill of the original, left in the middle of the new groove, sounds like a mistake.
- **No transition sounds slip in**: risers, cymbals, tails of a previous section.
- **Kicks land on the grid** on both sides. In one of the files the second groove was half a beat away from the first one.
- **Level by bands** is within about 1 dB. A step of 2 dB, next to a missing kick, was heard as a jump.
- **Notes, brightness and rhythm of the chords** match. Two parts can share every note and still sound like two songs, when
  the chords of one are much darker, or play another rhythm.

Then join the lows and the highs at different speeds:

- Highs: crossfade for about 2 bars, so a change of cymbals or reverb is not noticed.
- Lows: join them fast, in the gap just before a kick. Two basses or two kicks that overlap for bars cancel or add up.
- If both parts are the same audio at both sides, a few milliseconds are enough.

Move the join by whole phrases, of 8 or 16 bars, before trying to hide a bad one with a longer fade.

## A break from the groove itself

To add a break, or a way out of a groove, use **the chords of that groove without the kick**, at the same level and
brightness. Two other ways were rejected by ear:

- Closing a filter over the groove until it disappears: the change of tone was heard as a change of key.
- Jumping to the intro, which seemed to share the chords: "as if another song started".

What worked: a firm last kick on the first beat of the break, the same chords going on without it, cymbals that go down over
the next bars, and the atmosphere of the intro coming in from below.

Find those chords in bars of the groove where the kick is absent, or separate them from the kick.

## Building it in Live

1. Ask the user to create and save a new project. Keep the original on its own muted track, to compare.
2. Import the sections, and check every clip: see "Long audio files" in [midi-arrangement.md](midi-arrangement.md).
   ```bash
   python3 SKILL/scripts/live.py clips
   ```
   Expect Warp off, no late starts, no cut ends, and no empty space between sections. Look also at Start in the clip view,
   because a marker moved by hand is not listed.
3. Use one track for the grooves and another for the quiet parts, and send both to a track with the chain. Then the user can
   lower the groove without touching the rest.
4. **Start the sound at 1.1.1**, with no silence before it. To move the whole song, see "Moving everything" in
   [midi-arrangement.md](midi-arrangement.md).
5. In the other tracks of the release, load the same devices and copy their values:
   `live.py restore chain.json --track "Chain" --to "Chain"`. Then adjust what depends on the song: see "Reusing a chain" in
   [mastering.md](mastering.md).

The jump from a quiet intro to the groove is part of the music. Make it smaller only if the user wants that, with the level
of each section, and not with more compression.

## Checking and delivering

- Export a test, measure it by sections, and give the user the minutes of every join to listen to. The user decides.
- When a test is approved, keep it: it is what the final export is compared with.
- Go on with "Delivering without an engineer" in [mastering.md](mastering.md).
- Sketches and rejected tests take gigabytes. Offer to move them to the trash at the end, after checking that no clip uses
  them, Session view included.
