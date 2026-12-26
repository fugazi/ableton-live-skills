# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
