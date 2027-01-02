# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.7.1] - 2027-01-01

### Changed

- **`clips` warns before a copy comes out short.** After switching Warp off, a Session clip can keep its old length, and the
  copies to the Arrangement take it.
- `clips` shows the speed at which a clip with Warp plays its file, and its last line counts the clips with Warp on and the
  empty places. Before, it could say "Nothing to check" with a song played at the wrong tempo.

### Fixed

- Version 0.7.0 said that `clips` finds any late start. It finds the ones that Live leaves after an import and clips cut at their
  left edge, but not a start marker dragged by hand. `clips` and the guide now ask to look at Start in the clip view.

`restore --to` and `clips` were run on a real Live 12.4 with an empty set. `restore --to` copied a chain of two Live devices and
one plugin: every parameter was equal afterwards, nothing else changed, and `undo` went back. The plugin window was not checked.
The new warnings of `clips` were checked with the values read in that test and with data saved from real sets.

## [0.7.0] - 2027-01-01

### Added

- **Guide to remaster and lengthen a track from a stereo file**, without its project: an approved sketch first, what to compare
  before joining two parts, breaks made with the chords of the groove, and how to build it in Live.
- **`live.py clips`** lists the audio clips of Session and Arrangement, and finds the ones that start late, end before their
  file, lost their file or have Warp on, and the places where nothing plays.
- **`live.py restore --track A --to B`** copies the values of a chain to another track, also in another set. It refuses if the
  devices are not the same.
- **`wav.py --same`** says whether a final file holds the same audio as the approved one, and if not, where it changes.
- **`wav.py --album`** compares the files of a release: loudness of the whole and of the full sections, true peak, range, mono,
  tone, silence and format.
- Mastering guide: delivering without an engineer, and reusing a chain without saving a rack.
- Arrangement guide: moving the whole song with Delete Time.

### Changed

- `wav.py` takes several files with `--album`.

### Fixed

- The guide said that only Live's window shows a late start marker. The script reads it, and `clips` reports it.
- The guide did not say that audio clips copied to the Arrangement can end early.

`--album` was run on the real masters of a release, and `--same` on one of them and altered copies of it. `clips` was checked
with data saved from real sets. `restore --to` was tested only on the simulated Live.

## [0.6.0] - 2026-12-30

### Added

- **`wav.py --chain`** compares a master with its premaster and shows, for each section, how much the hits are flattened and
  how much the chain adds next to the signal in two bands. It needs neither ffmpeg nor packages.
- **What to do after listening to the master**: finding whether a note starts in the mix or in the chain, going back to the
  mix, and trading saturation for limiting to clean the hits.
- Mixing guide: an element that stands out only because of what surrounds it, clicks at the start of a sample, and how a
  low cut changes the sum of kick and bass.
- Importing long audio: checking the start marker on the screen, and the sliver left by an older clip.

`--chain` was checked against an independent calculation on the masters of a real track: they agree within about 1 dB.

## [0.5.0] - 2026-12-29

### Added

- **Devices inside racks**: `params`, `set` and `undo` reach them by name or by position (`0/0/2`), and `map --racks` lists
  them. Writing needs Remote Script 1.9.
- **`wav.py`** measures an exported WAV: format, loudness, true peak, range, tone by bands, DC offset, mono, start and end,
  with a row for each section in bars. `--against` compares it with another file. Loudness and tone need ffmpeg.
- **`live.py listen`** plays a passage, checks that it started at the expected bar, reads the meters of every track and
  stops, also when it is interrupted. It never stops a playback that it did not start.
- Guides: the loudness that enters a mastering chain, the level before a compressor, late automatic Warp, and reading
  needles and Live's Limiter.

### Changed

- `map` names the devices that each rack holds.
- `set` explains when a macro controls the parameter, instead of passing on Live's error.

### Fixed

- **`diff` answered "0 changes", and `restore` did nothing, when the change was inside a rack.** The backup held those
  devices, but they were not compared. Backups made with earlier versions work.

## [0.4.0] - 2026-12-28

### Added

- **`diff` sees the whole mixer and the structure**: volume, pan, sends, mute, solo, and tracks or devices that were added,
  moved or removed. Before, it could answer "0 changes" after a new device or a fader move. Existing backups work.
- **Working method for the agent**: when to propose and when to act, trying ideas on a copy, and the stages of a track.
- **Mastering guide**: premaster level, export settings, DC offset, a mastering set, and measuring the exported file.
- `restore` lists what it does not restore: the mixer, tracks and devices.

### Changed

- The READMEs are rewritten around making a track, from the first sound to the master, and how the agent works with you.
- The skill and plugin descriptions include arrangement, mixing and mastering.
- `diff` counts every difference it lists, not only parameters, and says "not in the same place" for parameters of a
  device that moved.

### Fixed

- A track named "Master" or "Main" was taken for the main track, so a change could land in the wrong place. The name is now
  rejected as ambiguous, with the way to choose each one.
- The guides did not mention that an imported song can arrive with Warp on and its ends cut, that devices already on the main
  track can be adjusted, or that the script cannot group devices or save racks.

The new `diff` was checked with the simulated Live and against backups of a real set, not with every kind of change on a
real Live.

## [0.3.0] - 2026-12-27

### Added

- **`live.py automation FILE.als`**: lists the Arrangement automation of a saved set, with bar, minute and value. It only
  reads the file and does not need Live.
- **Automation guide**: agreeing on a curve, drawing it, and verifying each point with the playhead.
- How to measure a passage, and what was confirmed on a real set: duplicating tracks, muting notes, and large batches
  with `call_many`.

### Fixed

- The guides did not say that `diff` and `mix` read automated controls at the playhead, which can look like a change.
- The guides did not mention two reasons for a silent Arrangement: an armed track, and Session clips playing over it.

## [0.2.0] - 2026-12-25

### Added

- **`live.py learn`**: measures what every control of a device shows, through Live, and puts each one back. Works with
  any instrument, effect or plugin.
- **Scales** for 55 of Live's own devices and 43 plugins.
- **`params --ranges`** shows what each control accepts.

### Changed

- With Remote Script 1.9, Live's own text always decides: a scale only makes `set` faster, and one that no longer matches
  the device is ignored.
- Live's own devices are recognized after a rename or a preset.
- One connection is reused for a whole command, and large jobs use up to eight.

### Fixed

- `undo` and `restore` could write to a neighboring control in devices that add controls when a switch is on, such as
  Sampler. Every write now checks the identity of the control, and `backup` and `diff` compare by name.
- `set` could give up on controls that round on screen or move in whole steps.
- `load` stopped when a plugin was installed in several formats. It now picks VST3.
- Ratios can be written as `4:1` even where Live shows `4.00 : 1`.

## [0.1.0] - 2026-12-25

First version.

### Added

- **`ableton-live` skill** in the open Agent Skills format, independent of vendor, model and MCP client.
- **`live.py`**: status, map, parameters in real units, mixer, browser search, tracks, devices, MIDI clips, undo,
  backup, diff, restore and raw commands. Python standard library only.
- **`plugin_scale.py`**: measures the values a VST3 plugin shows, without touching the set (macOS).
- **Measured scales** for UADx Studer A800, SSL G Bus Compressor and Pultec EQP-1A.
- **Claude Code plugin and marketplace**, and setup guides for Claude Code, Cursor, GitHub Copilot and other agents.
- **Tests** against a simulated Live, and a structural linter, both run by GitHub Actions.
