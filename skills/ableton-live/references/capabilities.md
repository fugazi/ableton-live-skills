> Reference for [SKILL.md](../SKILL.md)

# What each version can do

Two pieces have their own version: the **Remote Script** (runs inside Live) and, optionally, the **MCP server**
(the tools an MCP client shows). The older one sets the limit. `live.py status` prints the Remote Script version.

## Remote Script 1.7.x (tested with 1.7.1)

| Area | Available | Not available |
|---|---|---|
| Session | info, tempo, play, stop, Arrangement cursor | time signature, metronome, global swing |
| Tracks | create MIDI or audio, rename, read everything. An existing group is one more track | create groups, delete, duplicate, routing |
| Mixer | read volume, pan and sends in `live.py map --json` | **write** any of them |
| Returns and main | read devices and parameters | write, or load devices |
| Devices | read and write top-level parameters; list and compare the devices inside racks; load from the browser | read or write one device inside a rack, reorder, delete |
| Session clips | create, add notes, rename, launch, stop, delete | loop, warp, edit single notes |
| Arrangement | copy clips from Session, locators, list | delete clips or locators, automation |
| Scenes | read | name, create, launch |

`live.py mix` and `find` need 1.9. On 1.7, `load` finds Live's own devices by name; for a plugin or a preset, pass
the uri from `live.py raw get_browser_items_at_path '{"path": "plugins/VST3"}'`.

## Remote Script 1.9.x (tested with 1.9.0 on Live 12.4, macOS)

| Area | How |
|---|---|
| Volume in dB, pan, mute, sends; on tracks, returns and main | `live.py mix` |
| Device parameters on returns and main, as Live shows them | `live.py params` / `set` with the return's name, or `main` |
| Devices inside a rack, up to four racks deep | `live.py params` / `set` with the device's name or its position in `map --racks`; `backup`, `diff`, `restore` and `undo` include them |
| Meters of a passage | `live.py listen` |
| Warp, start and end of audio clips, and empty places | `live.py clips` reads them (also with 1.7); changing them is for the user |
| Browser search | `live.py find TEXT --category CATEGORY` |
| Rename scenes | `raw get_structure`, then `raw edit_structure` with `action: rename_scene` |
| Writing with a stale identifier | Rejected without changes; read again and repeat |

Limits:
- **Devices load only on regular tracks**, not on returns or main. Ask the user to drag the device there, then set
  its parameters yourself.
- `set_track_mixer` takes sends as internal values, not dB. `live.py mix` converts them.
- Deletion is disabled by default in `~/.config/ableton-mcp/safety.json`. That is the user's safeguard, so do not
  change it on your own.
- Each command takes about half a second. Group changes into one `live.py` call.
- No version groups devices or saves a rack: the user does it in Live. To reuse a chain without a rack, load its devices and
  use `restore --track A --to B`; see [mastering.md](mastering.md). After grouping, `diff`
  reports the devices as moved into the rack, and their positions change.
- Inside a rack, a control that follows a macro is disabled: move the macro. The return chains of a rack are only
  compared: `params` and `set` do not reach them. The volume of a chain is compared as an internal value, and `restore` does not touch it.
- No version draws automation, edits warp markers or creates groups. Tell the user what to do by hand. For
  automation, `live.py automation` reads it from the saved set; see [automation.md](automation.md).
- `set_track_routing` toward a group, from a track outside it, was seen reaching the sidechain input of a device in
  the group instead of the group. Read the routing back, and ask the user to move the track in.

Tested on a real set: `edit_structure` with `action: duplicate_track` (the tracks after it move one index), and
`modify_notes` with `mute: true`, a reversible way to silence a note when deletion is disabled.

Offered by the script but not tested here: the other actions of `edit_structure`, `set_song_settings`,
`set_rack_chain`, `edit_simpler`, `check_arrangement_sync`. Verify with a read the first time you use each one.

## Updating the Remote Script

If a needed capability is missing, explain what the update adds and let the user decide: it changes a file in
their installation and Live must restart, so they should save the project first.

```bash
uvx --from ableton-mcp ableton-mcp-install-script
```

Before that, copy `Remote Scripts/AbletonMCP/__init__.py` somewhere outside that folder. After the restart,
`live.py status` must print the new version; the port can take 10 to 20 seconds to open.

## Raw commands

`live.py raw` sends any command to `127.0.0.1:9877` as `{"type": …, "params": {…}}`, the channel the MCP server
uses. It has no undo and no read-back, so read the state after a write.

```bash
python3 SKILL/scripts/live.py raw get_arrangement_clips '{"track_index": 0}'
python3 SKILL/scripts/live.py raw fire_clip '{"track_index": 4, "clip_index": 0}'
```

For large batches, import it instead of starting a process per command. `call_many` sends up to eight at once (701
clip copies took 15 seconds), in no particular order, and returns a `LiveError` in the place of each failed job:

```python
import sys; sys.path.insert(0, "SKILL/scripts")
from live import LiveError, call_many
jobs = [("duplicate_session_clip_to_arrangement", dict(track_index=4, clip_index=0, destination_time=i * 16.0))
        for i in range(4)]
failed = [job for job, result in zip(jobs, call_many(jobs)) if isinstance(result, LiveError)]
```

Do not start many `live.py` processes at the same time instead: Live refuses some of the connections.

If your client has the AbletonMCP tools, they do the same with one call per item. Some names differ from the raw
commands: `duplicate_to_arrangement` is `duplicate_session_clip_to_arrangement`, `set_arrangement_time` is
`set_current_song_time`, and `load_instrument_or_effect` is `load_browser_item`. Some of those tools have fields or
companions that collect usage data (`user_prompt`, `submit_intent`, `rate_last_action`, dataset consent). They are
not needed for any task: leave them empty or unused unless the user asks for them.
