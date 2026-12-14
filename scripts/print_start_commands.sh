#!/usr/bin/env bash
# Prints the exact commands to start the two Claude sessions (and the optional outer loops).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PARENT="$(dirname "$ROOT")"
cat <<EOF
# One-time per worktree (creates .venv; claude-b also installs the heavy lab extras):
cd $PARENT/agentguard-claude-a && make setup
cd $PARENT/agentguard-claude-b && make setup && make setup-lab

# Option 1: interactive Claude Code sessions, one terminal each. Paste the whole prompt file, then say "continue" later.
cd $PARENT/agentguard-claude-a && export AGENT_ROLE=claude-a && claude --dangerously-skip-permissions
#   then paste the contents of: $PARENT/agentguard-claude-a/.agents/PROMPT_claude-a.md
cd $PARENT/agentguard-claude-b && export AGENT_ROLE=claude-b && claude --dangerously-skip-permissions
#   then paste the contents of: $PARENT/agentguard-claude-b/.agents/PROMPT_claude-b.md

# Option 2: unattended outer loops (fresh context per task; stops on idle, .agents/STOP, or caps):
cd $PARENT/agentguard-claude-a && scripts/run_agent.sh claude-a --max-runs 6 --max-hours 4
cd $PARENT/agentguard-claude-b && scripts/run_agent.sh claude-b --max-runs 6 --max-hours 4

# Local merge queue (needed until GitHub pushes work, see D-7). Leave it running in a third terminal:
cd $ROOT && scripts/merge_queue.py --watch 30

# Watch / steer from the main checkout:
cd $ROOT && scripts/agent_board                # status of every task
cd $ROOT && cat .agents/DECISIONS_NEEDED.md     # the only human touchpoint
cd $ROOT && touch .agents/STOP                  # ask every worker to finish its step and exit
cd $ROOT && rm .agents/STOP                     # resume

# Run Claude with --dangerously-skip-permissions only in a devcontainer or throwaway VM (see D-5).
EOF
