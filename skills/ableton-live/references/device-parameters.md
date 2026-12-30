> Reference for [SKILL.md](../SKILL.md)

# Parameter values

## Which route applies

| Device | Remote Script 1.9+ | Remote Script 1.7 |
|---|---|---|
| Live's own devices | Works at once, in the units on screen | Works for devices with an included scale |
| Max for Live devices | Works at once | `--raw` only |
| VST3 plugins | Works at once for every control Live exposes | Needs a scale; otherwise `--raw` |
| Plugins that give Live no units, often AU versions | Needs a scale; otherwise `--raw` | Needs a scale; otherwise `--raw` |

A **scale** records what a control shows at each position. With 1.9 it is optional: it makes `set` land at once instead
of searching, and lets `params --ranges` list what each control accepts. Live's own text has the last word, so an
outdated scale cannot cause a wrong value. The exception is a plugin that gives Live no text: Live then shows the
internal number (`0.05` for 5 %), only the scale knows the units, and the result must be checked in the plugin window.
`load` picks the VST3 version when there are several.

Scales are included for Live's main instruments, audio effects and MIDI effects, and for a set of plugins: see
`assets/scales/`. Those you measure are stored in `~/.ableton-live-skill/scales/` and take priority. They are found by
device name. Live's own devices are also recognized after a rename or a preset; for a renamed plugin, pass the original
name: `--scale "UADx SSL G Bus Compressor"`.

## How to write values

- With the unit on screen (`-3 dB`, `150 Hz`, `1.2 kHz`, `300 ms`, `0.3 s`) or the control's own label (`4:1`, `Repro`,
  `Off`, `1/8`). `params DEVICE --ranges` shows what each control accepts.
- A number without a unit uses the control's unit: `Make Up=2` is 2 dB.
- Selectors accept only their positions.
- Some controls round on screen ("45 %"), and Live cannot convert those by itself. Without a scale, `set` finds the
  value by writing and reading: a short audible movement, so avoid it while the set is playing.
- With 1.7, a device without a scale shows its limits as `[min..max]`. Use `--raw` and confirm on screen.
- `Device On` is always parameter 0: 1 is active, 0 is bypassed.

## Measuring a device

**Through Live** (`learn`, script 1.9+): any device or plugin, macOS or Windows. About a minute for 50 controls, and several for large synths.

```bash
python3 SKILL/scripts/live.py learn "Bass" "Auto Filter"
```

- It moves every control and then puts each one back, so it refuses to run while the set is playing. Ask first when the
  device belongs to the user's mix, or load a second copy on a new muted track and measure that one.
- If it is interrupted, `live.py undo` restores the values.
- For a renamed device or a preset, add `--name "Original Name"`.

**Outside Live** (`plugin_scale.py`): VST3 on macOS, with clang. The set is not touched. The plugin really loads, so it
may ask for its license or open a notice.

```bash
python3 SKILL/scripts/plugin_scale.py --list pultec
python3 SKILL/scripts/plugin_scale.py /Library/Audio/Plug-Ins/VST3/uaudio_pultec_eqp-1a.vst3
```

- "incomplete measurement": repeat with `-j 6` to spread the parameters over more processes.
- "No readable scale": the plugin gives no text for those controls. Use `--raw` and confirm in its window.

## Inside a rack

`map` names what a rack holds, and `map --racks` lists each device with its position: `1/0/2` is device 2, in chain 0, of
the rack at position 1. Use that position or the name. When an outer device has the same name, the name means the outer one.

- Before changing a macro, read the devices inside: one macro can move several controls, and its range can be narrower than
  that of the control.
- `learn` works outside racks only. Load the device on another track and measure it there: the scale also serves inside.
- Backups made with version 0.4 or earlier already hold the devices inside racks, so `diff` and `restore` work with them.

## Traps

- **Parameters that move others.** With Auto Cal on in the Studer A800, changing tape, speed or EQ recalibrates
  Bias and the EQs. Set the controls that rule first, and read everything again at the end.
- **An unexpected line in `diff`.** Usually the case above, or the user moving the set at the same time. Do not
  revert it without asking.
- **Plugins with many parameters (Neutron or Diva, for example).** Live exposes only `Device On` until the user adds
  controls: open the device in Live, press **Configure**, and click each control in the plugin window. After that
  they work like any other. `backup` and `diff` do not cover the rest: say so.
- **`diff` compares, `restore` only writes parameters.** `diff` also shows volume, pan, sends, mute, solo, tracks and the
  order of devices. `restore` lists what it left untouched, to change by hand or with `mix`.
- **Controls that appear and disappear.** In Sampler, `Osc On` adds 23 controls and moves all the others. Every write
  checks that it reaches the right control, and `diff` compares by name. Read `params` again after such a switch.
- **More than 128 parameters.** Live gives text only for the first 128 of a device. The rest work with a scale or `--raw`.
- **A control whose unit depends on a mode** (a delay in ms or in 1/16, for example). Set the mode first, in a separate
  call, and then the value.
- **"Unsupported or ambiguous display unit".** Live cannot convert some controls from text, such as the Output of Utility.
  `set` then looks for the value by itself. If you write with `raw`, send `value`, not `display_value`.
- **Automation.** If a parameter returns to another value by itself, check whether it is automated.
