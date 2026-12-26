# Contributing

Issues and pull requests are welcome, in English or Spanish.

## Add a plugin scale

A scale tells the skill what a plugin shows at each position. With the plugin loaded on a muted track of an empty set
and playback stopped (Remote Script 1.9 or later):

```bash
python3 skills/ableton-live/scripts/live.py learn "Track" "Plugin" -o skills/ableton-live/assets/scales/plugins
```

Or without Live, on macOS:

```bash
python3 skills/ableton-live/scripts/plugin_scale.py --list "plugin name"
python3 skills/ableton-live/scripts/plugin_scale.py /path/to/Plugin.vst3 -o skills/ableton-live/assets/scales/plugins
```

Compare at least three values with the plugin's window and say so in the pull request. A scale holds only parameter
names and the values shown: do not add presets, manuals or images.

## Report a problem

Include the output of `live.py status`, your operating system, the Live version and the exact command. Track names can
reveal unreleased work: remove them if you prefer.

## Change the code

1. Read [AGENTS.md](AGENTS.md).
2. Add or adjust a test in `tests/`.
3. Run both checks:
   ```bash
   node scripts/lint-skills.mjs
   python3 -m unittest discover -s tests
   ```
4. Add a line to `CHANGELOG.md`, and say what you tested on a real Live, if anything.
