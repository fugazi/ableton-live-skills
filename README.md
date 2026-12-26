<div align="center">

# Ableton Live Skills

**Let your AI agent work inside your Ableton Live set, in real units, with every change checked and reversible.**

[Español](README.es.md) · [Getting started](docs/getting-started.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

</div>

---

Ask for "a glue compressor at 4:1 with 30 ms of attack" and the agent sets 4:1 and 30 ms, reads them back, and tells
you what to listen for. It does not guess that 30 ms is "0.42".

This repository is **tool-agnostic**: one skill in the open [Agent Skills](https://agentskills.io) format, plus plain
Python scripts. It works with Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI, OpenCode, Windsurf and any other
agent that can **run shell commands on the computer where Live is open**.

## What it does

| Area | Examples |
|---|---|
| Parameters in real units | `"Ratio=4:1" "Attack=30 ms" "Thresh=-6 dB"` on native devices and plugins |
| Mixer | Volume in dB, pan, sends, mute and solo, on tracks, returns and main |
| Building | New tracks, instruments, effects, MIDI clips with notes, Arrangement from clips |
| Safety | Dry run, read-back after every write, `undo`, `backup`, `diff`, `restore` |
| Plugin measuring (macOS) | Learns what a VST3 shows at each position, without touching your set |

What it cannot do: hear your music, draw automation, edit warp markers, create groups, or load devices on returns or
main. It does not save your project either; that is always up to you.

## Requirements

- Ableton Live 11 or 12 with the Remote Script of [AbletonMCP](https://github.com/ahujasid/ableton-mcp), by
  Siddharth Ahuja (MIT). Version 1.9 or later is recommended.
- Python 3.9 or later. No packages.
- An AI agent with access to a terminal. Web chats and remote sandboxes cannot reach Live.

New to this? [Getting started](docs/getting-started.md) goes step by step, including AbletonMCP.

## Install

**Any agent**, with the [skills CLI](https://github.com/vercel-labs/skills) (needs Node.js):

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --global
```

**Claude Code**, as a plugin:

```text
/plugin marketplace add fugazi/ableton-live-skills
/plugin install ableton-live@fugazi-music-production
```

**By hand**: copy `skills/ableton-live/` into your agent's skills folder.

| Tool | Guide |
|---|---|
| Claude Code | [docs/claude-code-setup.md](docs/claude-code-setup.md) |
| Cursor | [docs/cursor-setup.md](docs/cursor-setup.md) |
| GitHub Copilot | [docs/copilot-setup.md](docs/copilot-setup.md) |
| Codex, Gemini CLI, OpenCode, Windsurf and others | [docs/other-agents-setup.md](docs/other-agents-setup.md) |

## Try it

With a set open, ask your agent in any language:

- "What does the compressor on my drum bus have right now?"
- "Lower send B on the kick to -12 dB."
- "Create a track with Drift and a 4-bar offbeat stab in F minor, with Echo at 45 % feedback."
- "Undo the last change."

Or use the script directly:

```bash
python3 skills/ableton-live/scripts/live.py status
python3 skills/ableton-live/scripts/live.py map
python3 skills/ableton-live/scripts/live.py set "Drum Bus" compressor "Ratio=4:1" --dry-run
```

## What has been tested

| Setup | Status |
|---|---|
| Live 12.4 on macOS, Remote Script 1.9.0 | All commands tested on real sets |
| Live 12.4 on macOS, Remote Script 1.7.1 | Reading, parameters, undo and backup tested on a real set |
| Python scripts on macOS, Linux and Windows | Covered by automated tests with a simulated Live |
| Live on Windows, Live 11 | Should work; not tested. Reports are welcome |
| Measuring VST3 plugins | macOS only |

This is version 0.x: commands may still change. Save your project before letting any agent work on it.

## Privacy

The scripts talk only to `127.0.0.1` and send nothing to the internet. Your AI agent does send what it reads (track,
clip and device names, parameter values) to its own model provider, like anything else in a conversation. AbletonMCP
is a separate project: its MCP server, which this skill does not need or start, has its own telemetry settings.

## Contributing

Measured scales for more plugins and reports from Windows are the most useful contributions. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License and trademarks

[MIT](LICENSE). This is an unofficial project, not affiliated with or endorsed by Ableton AG, Universal Audio, Solid
State Logic, Pulse Techniques, Studer or any other brand mentioned. All trademarks belong to their owners and are used
only to identify compatible products. No third-party code, presets or samples are included.
