> Reference for [SKILL.md](../SKILL.md)

# Tracks, clips, notes and Arrangement

## Before writing

- Time is in **quarter notes** (beats): in 4/4 a bar is 4, and bar N starts at `(N - 1) * 4`.
- Before adding parts to existing music, read one of the user's clips with `raw get_clip_notes` and copy its swing,
  velocity range and note map instead of a perfect grid.
- Drum maps change with the instrument. Check them in a clip that already sounds; do not assume General MIDI.
- Ask for the key and tempo, or infer them from the set. Do not mix in other sound sources when the user works with
  an instrument of their own.

## A new track with a clip

```bash
python3 SKILL/scripts/live.py new-track "Dub Stab"
python3 SKILL/scripts/live.py load "Dub Stab" Drift --category instruments
python3 SKILL/scripts/live.py load "Dub Stab" Echo --category audio_effects
python3 SKILL/scripts/live.py clip "Dub Stab" 0 --bars 4 --name "Fm offbeat" --notes notes.json
python3 SKILL/scripts/live.py raw fire_clip '{"track_index": 4, "clip_index": 0}'
```

`notes.json` is a list; `velocity` is optional, and `--notes -` reads it from stdin:

```json
[{"pitch": 53, "start_time": 0.5, "duration": 0.25, "velocity": 96}]
```

- `load` needs the exact name or a `uri` from `live.py find`. Devices load with their initial sound: if the user
  asks for a character ("stab", "pad"), shape the envelope and filter with `set`.
- `clip` refuses an occupied slot and checks the notes after writing.
- `raw add_notes_to_clip` **adds** notes. To replace them, run `clear_notes_from_clip` first, with permission if
  they are not yours.
- Ask before launching a clip if the user is in the middle of listening.
- Humanize with intent: vary velocity between strong and weak hits and leave gaps.

## Arrangement

Move to the Arrangement when the user approves how the Session view sounds, not before.

1. Write the section map with start and length in beats, and confirm the total: `beats * 60 / BPM` seconds.
2. `raw switch_to_arrangement_view`.
3. One `raw duplicate_session_clip_to_arrangement` per repetition (`track_index`, `clip_index`,
   `destination_time`). A 16-beat clip in a 64-beat section needs four copies.
4. One `raw create_locator` per section, with `name` and `time` in beats. Playback must be stopped: ask first if the
   set is playing. If it fails, check that the Arrangement view is active, move the cursor with
   `set_current_song_time` (`time`) and retry.
5. Verify with `raw get_arrangement_clips`: no unexpected gaps or overlaps. For audio, `live.py clips` says it directly.
6. Clips launched in Session keep playing over the Arrangement. No command changes that: ask the user to press
   **Back to Arrangement**.

Limits:
- Copying **overwrites** what is in that range, and keeps the length of the clip: it does not stretch to fill it.
- The user may have edited the notes in the Arrangement, not in the Session clip. Before copying again from Session,
  read them with `raw get_session_snapshot '{"include_notes": true, "include_params": false}'` (`arrangement_clips` of
  each track), or those edits are lost.
- A new MIDI track is armed, and an armed track does not play its Arrangement clips. Disarm it with
  `raw set_track_mixer` (`arm: false`).
- Arrangement clips and locators cannot be deleted. To silence a range, copy an empty clip over it, and say so.
- The script cannot draw automation. Build risers from clips with rising velocity, or see
  [automation.md](automation.md).

## Long audio files

`raw create_audio_clip` imports a WAV, but what Live does next can change it. Check the clips after the import, and again
after copying them to the Arrangement:

```bash
python3 SKILL/scripts/live.py clips                  # every audio clip, in Session and in the Arrangement
python3 SKILL/scripts/live.py clips --track "Groove"
```

- **"Warp on, plays at 125.0 % of its speed".** Live can switch Warp and Loop on, at a wrong tempo, some seconds after the
  import, so read again at the end. That is right for a loop, and wrong for a whole song. No command changes Warp or Loop: the
  user switches them off in the clip view.
- **"starts 0.232 s into the file".** Live can also leave the start late after the import, or an Arrangement clip can be cut at
  its left edge. In the Session clip, the user puts Start at 0. Copy it to the Arrangement only after that.
- **The start marker can be wrong and not be listed.** When only the marker was dragged, the script still reads 0, in Session
  and in the copies. Before copying, look at **Start** in the clip view: it must be 0.
- **"a new copy to the Arrangement would end 0.5 s early".** With Warp off, a Session clip can keep the length that it had with
  Warp, and its copies take that length. Copy it, and then drag the right edge of the copy: Live stops by itself at the end of
  the file. The Session clip is still listed afterwards.
- **"ends 0.5 s before the file does"** is that same cut, in a copy that is already there.
- **"no clip at 33.1.1 – 34.1.1"** lists the places where no track has a clip. Muted tracks do not count.

`clips` reads the length of WAV files only; for other formats it cannot tell if the end is cut. With Warp or Loop on, it does
not check the start and the end. A clip cut on purpose is also listed: compare with what the user wanted.

Copying a clip a few milliseconds shorter over an older one leaves a sliver of the old one at the end. If that part is
silent it does no harm; otherwise ask the user to delete it.

## Moving everything

To move the whole song earlier, for example to remove the silence before it, the user selects that time in the Arrangement and
chooses **Edit > Delete Time**. All the tracks move together, and so do the distances between clips. Dragging clips one by one
loses them.

- Locators inside the deleted range disappear: write down their names first, and create them again.
- If the time removed is not a whole number of bars, the music no longer falls on the bars of the grid. Say it before.
- Afterwards, run `live.py clips`, and tell the user the new end of the song, which is the length to export.
