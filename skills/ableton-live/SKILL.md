---
name: ableton-live
description: 'Controls an open Ableton Live set from any AI agent that can run shell commands: creates tracks, sounds and MIDI clips, builds the arrangement, and helps to mix and master, setting devices, plugins and the mixer in real units (dB, Hz, ms, ratio), and verifies, compares or undoes every change. Use when the user mentions Ableton, Live, AbletonMCP, their set, a track, clip, drum bus, rack, return or master, or a plugin (compressor, EQ, reverb, synth, VST3, UAD) and wants to create, analyze, improve, arrange, mix, master, compare or undo something in the session, even if they do not name this skill. Also use when AbletonMCP fails or does not connect. Not for other DAWs, or for theory or buying advice without a set to work on. Keywords: Ableton Live, AbletonMCP, mixing, mastering, remaster, sound design, MIDI, pista, mezcla, máster, arreglo, compresor.'
license: MIT
---

# Ableton Live

The set belongs to a real person and is often playing while you work. A good result means every control
landed where it should, that was checked, and nothing else changed.

`SKILL` below is the folder that contains this file. The scripts need only Python 3.9+, with no packages and
no MCP client. On Windows, use `python` or `py -3` if `python3` is not available.

## When to Use

- Set or read plugin and device parameters, also inside racks, volume, pan, sends, mute and solo.
- Analyze a part and propose improvements, or take a track from the first idea to the mix and the master.
- Build a device chain, a bus, a new track with an instrument, a MIDI clip, or an Arrangement from clips.
- Save, compare or restore the parameters of a set, or undo a change made here.
- Read the automation of a saved set, and plan or verify a curve.
- Measure an exported WAV (loudness, true peak, tone, sections), or compare it with another one or with a whole release.
- Remaster or lengthen a track when only its stereo file is left.
- Diagnose why AbletonMCP does not answer.

Do not use it for other DAWs, or for advice that needs no open set. It needs a shell on the same computer as
Live, so it cannot work from a web chat or a remote sandbox.

## Core Process

### 1. Look first

```bash
python3 SKILL/scripts/live.py status    # Remote Script version, tempo, playing or stopped
python3 SKILL/scripts/live.py map       # tracks, devices, clips, returns and main; `map --racks` lists what racks hold
python3 SKILL/scripts/live.py mix       # levels, pan and sends of every track; `mix kick` for one (1.9+)
```

`status`, `map`, `params`, `find`, `clips`, `diff`, and `mix` without values only read.

- Resolve tracks and devices **by name in every session**. Indices start at 0 and shift when something is
  added or moved. A number inside a name is not the index: "2 Bass" may be index 1.
- Check that the open set is the one the user means. After a restart, Live may open an empty one.
- The Remote Script version decides what is possible. Read [capabilities.md](references/capabilities.md)
  before promising anything about routing, scenes, returns or deletion.
- No connection: go to [troubleshooting.md](references/troubleshooting.md).

### 2. Choose the route

| Task | Use |
|---|---|
| "Analyze this", "what would you improve?", or making a whole track | Propose before changing: [workflow.md](references/workflow.md) |
| Plugin or device parameters | `live.py params` / `set` (step 3) |
| Volume, pan, sends, mute, solo; also returns and main | `live.py mix` (script 1.9+) |
| A device inside a rack (1.9+) | The same commands, with its name or the position that `map --racks` shows, such as `0/0/2` |
| Save, compare, go back | `live.py backup` / `diff` / `restore` / `undo` |
| New track, instrument or effect, MIDI clip | `live.py new-track` / `find` / `load` / `clip`; read [midi-arrangement.md](references/midi-arrangement.md) |
| Copy the values of a chain to another track or set | `live.py restore FILE --track A --to B`; see "Reusing a chain" in [mastering.md](references/mastering.md) |
| Audio clips that start late, end early, leave gaps or have Warp on | `live.py clips`; see "Long audio files" in [midi-arrangement.md](references/midi-arrangement.md) |
| Scenes, Arrangement, locators, anything else | `live.py raw COMMAND JSON`, or the AbletonMCP tools if your client has them |
| Automation | `live.py automation FILE.als` reads it; to draw or verify it, read [automation.md](references/automation.md) |
| Mix, bus and gain decisions; reading meters | [mixing.md](references/mixing.md) |
| Measure a passage in Live | `live.py listen --at BAR --bars N` (1.9+); it plays and stops, so warn first: [mixing.md](references/mixing.md) |
| Measure or compare exported files | `wav.py FILE --bpm N`, with `--against OTHER.wav`; `--chain` shows what a master does to the hits. Live can be closed |
| Final files of a release | `wav.py FILE --same APPROVED.wav`, and `wav.py *.wav --album`: "Delivering without an engineer" in [mastering.md](references/mastering.md) |
| Remaster or lengthen a stereo file, without the project | [remastering.md](references/remastering.md) |
| Notes after hearing the master ("the kick is too loud at 0:33") | "After listening to the master" in [mastering.md](references/mastering.md) |
| Premaster, mastering, export settings | [mastering.md](references/mastering.md) |
| Something Live does not expose (gain reduction, levels in dB, hidden plugin knobs) | The plugin window; see "Looking at the screen" in [mixing.md](references/mixing.md) |

Prefer these commands over mouse clicks: they are faster, exact and reversible.

### 3. Set parameters

Live exposes most plugin controls as a unitless number from 0 to 1, and the relation to dB or Hz is often not
linear. On the Studer A800, Input 0.5 is 0 dB, but 0.25 is -6 and 0.75 is +12. **Never guess the conversion**:
a guessed value looks right and sounds wrong.

1. **Back up** before changing more than one device: `live.py backup`.
2. **Read**: `live.py params "Drum Bus" ssl`; add `--ranges` to see what each control accepts. With script 1.9 this
   works for any device: Live's own, Max for Live and plugins. If it says "no scale" or "no units", or a control you
   need is missing, read [device-parameters.md](references/device-parameters.md).
3. **Dry-run, then write**, in real units:
   ```bash
   python3 SKILL/scripts/live.py set "Drum Bus" ssl "Ratio=4:1" "Attack=30 ms" "Thresh=-6 dB" --dry-run
   python3 SKILL/scripts/live.py mix kick vol=-6 pan=10L B=-12 --dry-run     # B is return B
   ```
   Without `--dry-run` it writes, reads back and stores the previous values for `live.py undo`. Lower outputs
   before raising inputs, so the level does not jump while the set is playing.

When the user asks for an effect ("more color", "let it breathe") instead of numbers, choose concrete values,
give the reason, apply them, and name the knob to turn for more or less.

### 4. Verify

Each level catches failures the previous one cannot see:

1. **Read back.** `set` and `mix` already do it. It confirms what Live believes.
2. **The plugin window.** It confirms what the plugin applies. A plugin has been seen at factory settings while
   Live returned the new values. If they differ, repeat `set` with `--nudge`, which moves each control before
   setting it, and look again.
3. **The meter.** Thresholds, saturation and gain depend on the signal, so no number is right until you see the
   gain reduction or the level with the music playing.

Do level 1 always, level 2 at least once per third-party plugin, and level 3 for dynamics or level. When you
cannot do one, say so in the summary.

### 5. Respect the session

- Change only what was asked. Report other problems (a peak over 0 dB, a duplicated plugin) without fixing them.
- Warn before anything that will sound odd: bypassing plugins, stopping playback, launching clips. If you switch
  something off to compare, switch it back on in the same step.
- Ask before deleting tracks, clips, scenes or notes you did not create, and before copying to the Arrangement
  over an occupied range, because it overwrites.
- You cannot hear. Report what was measured and leave the sonic judgment to the user.
- Nothing here saves the project. Remind the user: Cmd+S on macOS, Ctrl+S on Windows.

### 6. Close with a summary

In the user's language, with the units they see on screen and never internal values such as 0.5625:

1. What was done, and the reminder to save.
2. What changed per device, and what was already right.
3. What was measured, and any step that could not be verified.
4. Two or three things to listen for, each with the knob that corrects it.

## References

- [workflow.md](references/workflow.md): when to propose, working on a copy, the stages of a track.
- [capabilities.md](references/capabilities.md): what each Remote Script version can do, limits, raw commands.
- [device-parameters.md](references/device-parameters.md): value formats, measuring any device, known traps.
- [midi-arrangement.md](references/midi-arrangement.md): tracks, notes, clips, Arrangement and locators.
- [automation.md](references/automation.md): reading it from the saved set, drawing it, verifying each point.
- [mixing.md](references/mixing.md): gain staging, bus compression, fair A/B, meters and plugin windows.
- [mastering.md](references/mastering.md): premaster level, export settings, DC offset, mastering chain, measuring the file,
  delivering a release, and what to do after hearing the master.
- [remastering.md](references/remastering.md): a new master, or a longer version, from a stereo file.
- [troubleshooting.md](references/troubleshooting.md): symptoms, causes and fixes.
