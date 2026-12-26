# Setup: GitHub Copilot

Complete [step 1 of Getting started](getting-started.md) first. This works with Copilot in **agent mode** in VS Code
and with Copilot CLI, which run commands on your computer. The Copilot cloud agent runs on GitHub's servers and cannot
reach Live.

## Option A: skills CLI

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --agent github-copilot
```

Add `--global` to have it in every project.

## Option B: copy the skill

From your project's folder:

```bash
git clone https://github.com/fugazi/ableton-live-skills.git /path/to/ableton-live-skills
mkdir -p .github/skills
cp -R /path/to/ableton-live-skills/skills/ableton-live .github/skills/
```

## Use it

Ask about your set in agent mode and approve the `live.py` commands. More about skills in the
[Copilot documentation](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills).
