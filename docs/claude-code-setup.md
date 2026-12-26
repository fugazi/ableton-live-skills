# Setup: Claude Code

Complete [step 1 of Getting started](getting-started.md) first. Use only one of these options: two copies of the
same skill compete with each other.

## Option A (recommended): plugin

Inside Claude Code:

```text
/plugin marketplace add fugazi/ableton-live-skills
/plugin install ableton-live@fugazi-music-production
```

Or from a terminal:

```bash
claude plugin marketplace add fugazi/ableton-live-skills
claude plugin install ableton-live@fugazi-music-production
```

Start a new session afterwards. The skill loads when you mention your set, or with `/ableton-live:ableton-live`.

Update and remove:

```bash
claude plugin marketplace update fugazi-music-production
claude plugin update ableton-live@fugazi-music-production
claude plugin uninstall ableton-live@fugazi-music-production
```

## Option B: copy the skill

```bash
git clone https://github.com/fugazi/ableton-live-skills.git
mkdir -p ~/.claude/skills
cp -R ableton-live-skills/skills/ableton-live ~/.claude/skills/
```

Use `.claude/skills/` inside a project to limit it to that project.

## Option C: try it without installing

```bash
claude --plugin-dir /path/to/ableton-live-skills
```
