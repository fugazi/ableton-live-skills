> Reference for [SKILL.md](../SKILL.md)

# Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| "No connection on port 9877" | Live is closed or AbletonMCP is not active | Settings > Link, Tempo & MIDI > Control Surface: AbletonMCP. Input and Output: None |
| No connection right after opening Live | Still loading | Wait 10 to 20 seconds and repeat `live.py status` |
| Still no connection | The Remote Script is not installed | `AbletonMCP/__init__.py` must exist in the User Library's Remote Scripts folder; restart Live |
| No connection, but Live works | The agent runs in a sandbox, a container or another computer | Allow local network access to `127.0.0.1:9877`, or run the agent on the computer with Live |
| "needs Remote Script 1.9 or later" | Old Remote Script | Use an alternative from [capabilities.md](capabilities.md), or offer the update |
| "did not answer" | A dialog is open in Live | Ask the user to close it. Read again before repeating: the action may have finished |
| Read-back is right, but the plugin window did not change | The plugin did not get the change | Repeat with `--nudge` and look again |
| "No scale for…" | Device not measured, with Remote Script 1.7 | Update the script, measure with `plugin_scale.py`, or use `--raw` with a visual check |
| "The plugin gives Live no units" | Usually its AU version | Load the VST3 version, or measure it with `plugin_scale.py` |
| `params` lists only `Device On` | Live hides the controls of large plugins | Press **Configure** on the device and click the controls in the plugin window |
| "is ambiguous" | Several tracks or devices contain that text | Use the full name, or the position from `live.py map --racks` |
| "The set changed" on undo | The track or device was moved, renamed or deleted | Nothing was written. Set the values by hand from the file in `~/.ableton-live-skill/undo/` |
| "Connection reset by peer" | Too many `live.py` processes at once | Run them one after another, or use `call_many`; see [capabilities.md](capabilities.md) |
| `diff` or `mix` shows a change nobody made | The control has automation and the playhead moved | See [automation.md](automation.md) |
| The song starts late, or a part is missing, after importing audio | Warp, the start marker or the end of a clip | `live.py clips`; see "Long audio files" in [midi-arrangement.md](midi-arrangement.md) |
| "needs the same devices, in the same order" | `restore --to` a track with another chain | Load or move the devices, or ask the user to delete the ones that are left over |
| Arrangement clips are silent | The track is armed, or Session clips are playing over it | Disarm it; ask the user to press Back to Arrangement |
| `clang++` not found | Command Line Tools missing | The user can run `xcode-select --install` |

After a failure in the middle of a batch, do not repeat all of it: read the state and complete only what is missing.
Repeating `add_notes_to_clip` or creating tracks again duplicates content.
