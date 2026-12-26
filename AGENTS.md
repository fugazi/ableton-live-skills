# AGENTS.md

Rules for agents that **edit this repository**. To use the skill, read
[skills/ableton-live/SKILL.md](skills/ableton-live/SKILL.md) instead.

## Layout

```text
skills/ableton-live/   # the skill: SKILL.md, references/, scripts/, assets/scales/
docs/                  # setup guide per tool
tests/                 # unit tests against a simulated Live
evals/                 # behavior cases for agents (they need a real set open)
scripts/               # lint-skills.mjs, structural linter
.claude-plugin/        # Claude Code plugin and marketplace metadata (optional adapter)
```

## Checks

```bash
node scripts/lint-skills.mjs             # 0 errors required
python3 -m unittest discover -s tests    # needs neither Live nor packages
```

## Rules

- **Tool-agnostic.** Nothing in `skills/` may depend on a vendor, model or MCP client. Vendor details go in `docs/`.
- **Standard library only**, Python 3.9 compatible, on macOS, Windows and Linux. Pass `encoding="utf-8"` to file calls.
- **Every write is read back.** A new command that changes the set must verify the result and, when possible, be undoable.
- **Never test on someone's open set.** Use the simulated Live; for real tests, ask for an empty set.
- **State what was tested.** If a feature was not run on a real Live, the documentation says so.
- **No private data.** No set names, user paths, emails, `.als` files or captures of a real project.
- `description` in single quotes, at most 1024 characters. `SKILL.md` has *When to Use*, *Core Process* and *References*.
- References are kebab-case, at most 300 lines, and start with a link back to `SKILL.md`.
- A release changes `version` in `.claude-plugin/plugin.json` and adds the same version to `CHANGELOG.md`.
