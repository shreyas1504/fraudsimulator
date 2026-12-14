# Renaming the project to `agentguard`

The **local project** is already renamed: package name `agentguard`, new README, two packages
(`agentguard/` product, `fraudlab/` evidence). The old FraudSimulator code is preserved in
`legacy/` and is the starting point of the "Why my first fraud model lied" experiment (M1).

The **remote** (GitHub) rename is intentionally *not* run by any agent. Run it yourself:

```bash
# 1. Rename the GitHub repository (GitHub redirects the old URL automatically)
gh repo rename agentguard --repo shreyas1504/fraudsimulator --yes

# 2. Point the local checkout (and the worktrees share it) at the new URL
git remote set-url origin https://github.com/shreyas1504/agentguard.git
git fetch origin
```

Optional, purely cosmetic: rename the local folder.

```bash
cd ~/Desktop && mv fraudsimulator agentguard
# then repair worktrees (paths are stored absolutely):
cd agentguard && git worktree repair ../agentguard-claude-a ../agentguard-claude-b
```

If you rename the folder, restart the Cursor chat in the new path and update
`.agents/PROMPT_*.md` (they use paths relative to the repo, except the one `cd` line printed by
`scripts/print_start_commands.sh`).
