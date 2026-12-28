> Reference for [SKILL.md](../SKILL.md)

# Automation: read, draw and verify

The Remote Script has no automation commands. Reading comes from the saved set, drawing happens on the screen, and
verifying uses the playhead. Tested with Live 12.4 on macOS and Remote Script 1.9.0, except where noted.

## Contents

- Read what exists
- Agree on the curve
- Draw it
- Verify it
- Comparing parameters in a set with automation

## Read what exists

```bash
python3 SKILL/scripts/live.py automation "My Set.als" --track chord
```

```text
My Set.als · saved 2026-01-10 18:30 · 120 BPM
Chord › Dub Chord › Filter/SimplerFilter/Freq
    start 500 → bar 33 (1:04) 500 → bar 57 (1:52) 750 → bar 65 (2:08) 500
```

- It reads the **last save**, not what is open: ask the user to save first, and check the date it prints.
- It never writes. Do not edit an `.als` yourself: a damaged file loses the project.
- `bar 57.5` is halfway through bar 57. Two points at the same place are a jump.
- Volume and sends are in dB. The rest is what the file stores, which is not always what Live shows: a feedback of
  0.68 is 68 %, and a macro goes from 0 to 127.
- Devices show the name they have in the set, and controls of Live's own devices their internal name.
- It lists Arrangement automation only. Envelopes inside clips, and the shape of a curved segment, are not shown.
- If the time signature changes during the song it gives beats instead of bars.

## Agree on the curve

- Read the map of the song first and propose the few places where movement helps. "None is needed" is a valid answer.
- Give each point as bar, minute and value in Live's units, with a reason. Add the value to use if it is too much.
- Return to the original value after the gesture, or the rest of the song keeps the change.
- Put the return where it cannot be heard: after the part stops, or once the echo has faded.
- One curve at a time. Let the user listen before the next one.

## Draw it

By default the user draws it: show automation (`A` key), choose the device and the parameter in the track header,
click the line to add a point, and drag it to the value.

If your client can control the screen, you can draw it, **only when the user has authorized it**:

1. Ask the user to save, copy the `.als` to a folder outside the project, and run `live.py backup`.
2. Stop playback, with a warning. Show automation and make the track visible.
3. Choose the device and then the parameter in the two menus of the track header. Look at the screen after each click:
   a tool may report an error although the menu opened.
4. Click the line once per point, before moving any of them. A new point takes the current value and snaps to the
   grid, so check the grid; zoom in from the View menu if it is too coarse.
5. Drag each point vertically and read the value Live shows beside it. **Keep each drag under 20 pixels**: Live
   accelerates long ones, and a 40-pixel drag overshot to the maximum.
6. If one pixel is too big a step, make the track taller by dragging the lower edge of its header. Accept the nearest
   value and report the real one (753 Hz, not 750).
7. Put the view and the cursor back, and give up control of the screen.

Nothing is saved yet: the user listens, then saves or presses undo until the line is flat.

## Verify it

With playback stopped, moving the playhead makes each automated control take its value at that point:

```bash
python3 SKILL/scripts/live.py raw set_current_song_time '{"time": 224}'    # bar 57 in 4/4: (57 - 1) * 4
python3 SKILL/scripts/live.py params Chord "Dub Chord"                     # wait 0.3 s first
```

Check the start of the song, every point, the middle of a ramp, and a bar after the return. After the user saves,
`live.py automation` confirms the exact points.

To check the level, play the same number of bars before and after the change, and compare the track and the main
meters; see "Measuring a passage" in [mixing.md](mixing.md).

## Comparing parameters in a set with automation

- `diff` and `mix` read the value **at the playhead**. A control with automation can appear as changed only because
  the playhead moved. Return it to the place where the backup was made, or check `live.py automation`, before
  reporting a change.
- For the same reason, do not `restore` or `set` a control that has automation without telling the user: in Live a
  manual change overrides its automation until they re-enable it. This was not tested here.
