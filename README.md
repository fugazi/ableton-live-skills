<div align="center">

# Ableton Live Skills

**Make a track with your AI agent inside your own Ableton Live set: from the first sound to the arrangement, the mix and
the master.**

[Español](README.es.md) · [Getting started](docs/getting-started.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

</div>

---

This skill turns your AI agent into a studio partner that works in the set you have open. It reads your tracks, proposes
ideas with concrete values, applies the ones you approve, checks each change and tells you what to listen for.

You make the musical decisions. The agent does the measuring, the setting up and the double-checking.

- **It speaks your units.** Ask for a compressor at 4:1 with 30 ms of attack and you get 4:1 and 30 ms, not "0.42".
- **It checks its work.** Every value is read back from Live after it is written.
- **You can go back.** Dry runs, undo, and backups that show what changed in the set.

It works with Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI, OpenCode and any other agent that can
**run commands on the computer where Live is open**. It is one skill in the open [Agent Skills](https://agentskills.io)
format, plus plain Python scripts.

## From the first sound to the master

| Stage | What the agent does with you | Ask for something like |
|---|---|---|
| **1. Sounds and ideas** | Creates tracks, loads instruments and effects, writes MIDI clips and shapes the sound | "Create an offbeat dub stab in F minor with Drift, and Echo at 45 % feedback" |
| **2. Improving a part** | Analyzes a track, proposes changes with reasons, and prepares a copy to compare with the original | "Analyze the pad and tell me what you would improve" |
| **3. Arrangement** | Plans the sections with bars and minutes, then builds them from your clips and adds locators | "Propose a 7-minute structure with these clips" |
| **4. Movement** | Reads the automation of the saved set, suggests curves, and guides you to draw and verify them | "The break feels static. Which automation would help?" |
| **5. Mix** | Reviews levels, buses, compression, sends and space, one decision at a time | "Review the drum bus and leave 1 to 2 dB of compression" |
| **6. Premaster** | Sets the level an engineer asks for, gives you the export settings, and looks for problems in the file | "The engineer wants peaks at -6 dB. Get the set ready" |
| **7. Master** | Helps you build and adjust a mastering chain, compare at equal volume, and measure the exported file | "Prepare a master around -14 LUFS and compare it with the mix" |
| **8. Release** | Checks that each final file is the version you approved, and compares all the tracks of an EP or album | "These are the five masters. Do they fit together?" |

Is there only a stereo file left, and no project? It can also help you to remaster it, or to make a longer version.

Start at any stage. You can also use it only for quick jobs: "lower send B on the kick to -12 dB", "which values does this
plugin accept?", "what changed since the backup?" or "undo the last change".

## How it works with you

1. **Look.** It reads the open set before saying anything.
2. **Propose.** It explains what already works, what it would change, with which values and why. Nothing has changed yet.
3. **Try it on a copy.** When a part you like is at stake, it duplicates the track and leaves the original untouched.
4. **Compare.** You listen to both at a similar level and decide. Louder should not win only because it is louder.
5. **Verify.** It reads the values back, compares the set with the backup and reports what it could not check.
6. **Close.** You get a short summary, two or three things to listen for, and the knob that corrects each one.

For a small, precise request it skips the proposal and just does it.

## What is included

| Area | Details |
|---|---|
| Devices | Live's own, Max for Live and plugins, also inside racks, in dB, Hz, ms, ratios and percentages |
| Known devices | Measured scales for 55 Live devices and 43 plugins. The agent can learn others |
| Mixer | Volume, pan, sends, mute and solo, on tracks, returns and main |
| Building | Tracks, instruments, effects, MIDI clips with notes, Arrangement and locators |
| Measuring | Exported WAV files: loudness, true peak, tone, mono and sections, also against another file or as an album, and what a master does to the hits. Track meters in Live |
| Audio clips | Finds clips with a late start, a cut end or Warp on, and empty places in the Arrangement |
| Safety | `--dry-run`, read-back, `undo`, `backup`, `restore`, and `diff` for parameters, mixer, tracks and devices |
| Guides for the agent | Working method, MIDI and arrangement, automation, mixing, mastering, remastering a stereo file, and solving problems |

## What stays in your hands

- **Listening.** The agent cannot hear. It works with numbers and with what you tell it.
- **A few steps in Live.** Drawing automation, changing Warp, grouping devices, saving racks, exporting, and dragging
  devices to returns or to the main track. The agent tells you exactly what to do, and can adjust those devices afterwards.
- **Large plugins.** Live hides their controls until you press **Configure** on the device and click the ones you want. If a
  plugin gives no units, which happens more in AU, use its VST3 version.
- **Saving.** Nothing here saves your project. Save it before you start and whenever you like a change.

## Requirements

- Ableton Live 11 or 12 with the Remote Script of [AbletonMCP](https://github.com/ahujasid/ableton-mcp), by
  Siddharth Ahuja (MIT). Version 1.9 or later is recommended.
- Python 3.9 or later. No packages.
- Optional: [ffmpeg](https://ffmpeg.org), to measure loudness, true peak and tone in exported files.
- An AI agent with access to a terminal. Web chats and remote sandboxes cannot reach Live.

New to this? [Getting started](docs/getting-started.md) goes step by step, including AbletonMCP.

## Install

**Claude Code**, as a plugin:

```text
/plugin marketplace add fugazi/ableton-live-skills
/plugin install ableton-live@fugazi-music-production
```

**Any agent**, with the [skills CLI](https://github.com/vercel-labs/skills) (needs Node.js):

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --global
```

**By hand**: copy `skills/ableton-live/` into your agent's skills folder.

Guides for each tool: [Claude Code](docs/claude-code-setup.md), [Cursor](docs/cursor-setup.md),
[GitHub Copilot](docs/copilot-setup.md), and [Codex, Gemini CLI, OpenCode and others](docs/other-agents-setup.md).

## Your first session

Open a set and ask, in any language:

1. "What tracks and devices are in my set?"
2. "Analyze the bass and tell me what you would improve, without changing anything."
3. "Do it on a copy so I can compare."
4. "I prefer the original. What else would you try?"

## Using the script directly

The agent uses two scripts: `live.py` for the open set and `wav.py` for exported files. You can use them too:

```bash
python3 skills/ableton-live/scripts/live.py status
python3 skills/ableton-live/scripts/live.py map
python3 skills/ableton-live/scripts/live.py params "Drum Bus" compressor --ranges
python3 skills/ableton-live/scripts/live.py set "Drum Bus" compressor "Ratio=4:1" --dry-run
python3 skills/ableton-live/scripts/live.py backup before.json
python3 skills/ableton-live/scripts/live.py diff before.json
python3 skills/ableton-live/scripts/live.py learn "Drum Bus" compressor
python3 skills/ableton-live/scripts/wav.py master.wav --bpm 120 --against premaster.wav --chain
python3 skills/ableton-live/scripts/wav.py final.wav --same approved.wav
python3 skills/ableton-live/scripts/wav.py masters/*.wav --album
```

`params --ranges` lists what each control accepts. `learn` measures a device that has no scale yet: it moves the
controls for a minute or more and then puts them back, so do not run it while recording or performing. For every
command, use `live.py --help` and `wav.py --help`.

This is version 0.x: commands may still change.

## Privacy

The scripts talk only to `127.0.0.1` and send nothing to the internet. Your AI agent does send what it reads (track,
clip and device names, parameter values) to its own model provider, like anything else in a conversation. AbletonMCP
is a separate project: its MCP server, which this skill does not need or start, has its own telemetry settings.

## Contributing

Measured scales for more plugins, and ideas from your own way of producing, are the most useful contributions. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License and trademarks

[MIT](LICENSE). This is an unofficial project, not affiliated with or endorsed by any brand mentioned in
it. All trademarks belong to their respective owners and are used only to identify compatible products. No third-party
code, presets or samples are included.
