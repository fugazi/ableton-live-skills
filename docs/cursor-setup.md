# Setup: Cursor

Complete [step 1 of Getting started](getting-started.md) first. Cursor reads
[Agent Skills](https://cursor.com/docs/context/skills) directly; there is no need to convert the skill to a rule.

## Option A: skills CLI

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --agent cursor
```

Add `--global` to have it in every project.

## Option B: copy the skill

From your project's folder:

```bash
git clone https://github.com/fugazi/ableton-live-skills.git /path/to/ableton-live-skills
mkdir -p .agents/skills
cp -R /path/to/ableton-live-skills/skills/ableton-live .agents/skills/
```

## Use it

Open the agent, not the plain chat, and ask about your set. If Cursor runs commands in a sandbox and the script says
"No connection", allow that command to run outside it: it must reach Live on `127.0.0.1:9877`.
