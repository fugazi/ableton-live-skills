# Setup: other agents

Complete [step 1 of Getting started](getting-started.md) first. The agent needs a terminal on the computer where Live
is open.

## Agents that support skills

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --global
```

The command detects the agents you have and asks where to install. To choose one, add `--agent`:

| Agent | `--agent` | Folder in a project |
|---|---|---|
| Codex | `codex` | `.agents/skills/` |
| Gemini CLI | `gemini-cli` | `.agents/skills/` |
| OpenCode | `opencode` | `.agents/skills/` |
| Windsurf | `windsurf` | `.agents/skills/` |
| Antigravity | `antigravity` | `.agents/skills/` |
| Roo Code | `roo` | `.agents/skills/` |

The full list is in the [skills CLI documentation](https://github.com/vercel-labs/skills/blob/main/docs/agents.md). To
install by hand, copy `skills/ableton-live/` into the folder of your agent.

## Agents without skills support

Clone the repository and add this to the file your agent reads at startup (`AGENTS.md` or similar):

```markdown
For anything about Ableton Live, read /path/to/ableton-live-skills/skills/ableton-live/SKILL.md and follow it.
```

## Local models

Any model that can call a shell tool can use the scripts. Small models do better with concrete requests ("set the Drum
Bus compressor ratio to 4:1") than with open ones ("make it warmer").
