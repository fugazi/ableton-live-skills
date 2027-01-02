# Getting started

Three pieces work together:

```text
your AI agent  →  live.py (this skill)  →  AbletonMCP's Remote Script  →  Ableton Live
```

They must all be on the same computer.

## 1. Install AbletonMCP's Remote Script

The Remote Script is a small add-on that runs inside Live. It belongs to a separate project,
[AbletonMCP](https://github.com/ahujasid/ableton-mcp); its README has the current instructions. In short:

1. Save your project.
2. Install [uv](https://docs.astral.sh/uv/) and run:
   ```bash
   uvx --from ableton-mcp ableton-mcp-install-script
   ```
3. Restart Live.
4. Open **Settings > Link, Tempo & MIDI**. In a free **Control Surface** row choose **AbletonMCP**, and leave Input and
   Output on **None**.

You do not need to configure AbletonMCP's MCP server for this skill. If you already use it, both can run together.

## 2. Install the skill

Follow the guide for your tool: [Claude Code](claude-code-setup.md), [Cursor](cursor-setup.md),
[GitHub Copilot](copilot-setup.md) or [others](other-agents-setup.md).

## 3. Check the connection

With Live open, from the skill's folder:

```bash
python3 scripts/live.py status
```

You should see something like `Remote Script 1.9.0 · 120 BPM · 4/4 · 5 tracks · 2 returns · stopped`. If not, see
[troubleshooting](../skills/ableton-live/references/troubleshooting.md).

On Windows, use `python` or `py -3` instead of `python3`.

## 4. First request

Open a set you do not mind changing and ask: "What tracks and devices are in my Ableton set?" Then try one small
change, and "undo the last change".

## Permissions

Your agent will probably ask before running `live.py`. Reading commands (`status`, `map`, `params`, `find`, `clips`,
`automation`, `diff`, `mix` without values, and everything in `wav.py`) change nothing in the set. `listen` only
plays and stops. The rest do change it: read what it proposes, or ask for `--dry-run` first.

Agents that run commands in a sandbox may need permission to reach `127.0.0.1:9877` and to write in
`~/.ableton-live-skill/`, where scales, backups and undo data are kept.

## Settings

| Variable | Purpose | Default |
|---|---|---|
| `ABLETON_LIVE_PORT` | Port of the Remote Script | `9877` |
| `ABLETON_LIVE_SKILL_HOME` | Folder for scales, backups and undo data | `~/.ableton-live-skill` |
