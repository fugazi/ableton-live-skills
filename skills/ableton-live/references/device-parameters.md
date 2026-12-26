> Reference for [SKILL.md](../SKILL.md)

# Parameter values

## Included scales

In `assets/scales/`: UADx Studer A800, SSL G Bus Compressor and Pultec EQP-1A. Scales you measure are stored in
`~/.ableton-live-skill/scales/` and take priority.

`live.py` finds the scale by device name. If the user renamed the device, pass the original name:
`--scale "UADx SSL G Bus Compressor"`.

## How to write values

- With a unit (`-3 dB`, `150 Hz`, `1.2 kHz`, `300 ms`, `0.3 s`) or the plugin's own label (`4:1`, `Repro`, `Off`).
- With a measured scale, a number without a unit uses the control's unit: `Make Up=2` is 2 dB.
- Selectors accept only their positions; the error lists them.
- Values between two measured points are interpolated, within about a tenth.

## Measuring a plugin

`plugin_scale.py` loads the VST3 in separate processes and records the text it shows at each position. Live is not
touched. macOS only, with clang. The plugin really loads, so it may ask for its license or open a notice.

```bash
python3 SKILL/scripts/plugin_scale.py --list pultec
python3 SKILL/scripts/plugin_scale.py /Library/Audio/Plug-Ins/VST3/uaudio_pultec_eqp-1a.vst3
```

- "incomplete measurement": repeat with `-j 6` to spread the parameters over more processes.
- "No readable scale": the plugin gives no text for those controls. Use `--raw` and confirm in its window.
- AU or VST2 only, or Windows: it cannot be measured. With script 1.9 use the text Live shows; otherwise try values
  with `--raw`, read the window, and note the pairs you find.

## Live's own devices, and plugins without a scale

- With Remote Script 1.9, `params` shows Live's text and `set` accepts the same: `"Feedback=30 %"`,
  `"L Time=250 ms"`. The unit is required, and selectors are written as on screen (`Smoothing=Fade`).
- Live cannot convert controls that round on screen ("45 %", "2 kHz"). `set` then finds the value by writing and
  reading, an audible sweep of a few seconds: avoid it while the set is playing. Report the final value.
- Allow 3 to 6 seconds per parameter, and split long lists into several calls.
- With 1.7, ranges vary by device and appear as `[min..max]`. Use `--raw` and confirm on screen.
- `Device On` is always parameter 0: 1 is active, 0 is bypassed.

## Traps

- **Parameters that move others.** With Auto Cal on in the Studer A800, changing tape, speed or EQ recalibrates
  Bias and the EQs. Set the controls that rule first, and read everything again at the end.
- **An unexpected line in `diff`.** Usually the case above, or the user moving the set at the same time. Do not
  revert it without asking.
- **Plugins with hundreds of parameters (Neutron, for example).** Live exposes only `Device On` and those the user
  configured. `backup` and `diff` do not cover the rest: say so, and check them in the plugin window.
- **Automation.** If a parameter returns to another value by itself, check whether it is automated.
