#!/usr/bin/env bash
# Outer loop for a headless worker: fresh context per run, state recovered from the board.
#
#   scripts/run_agent.sh <claude-a|claude-b|cursor> [--max-runs N] [--max-hours H]
#
# Each iteration: honor .agents/STOP, ask agent_next for work (exit on idle), then run ONE
# headless agent session on .agents/PROMPT_<role>.md with a single-task suffix. Caps: runs
# (default 6), wall-clock hours (default 4), consecutive failed runs (default 3).
#
# Env:
#   AGENT_CMD   command that receives the prompt on stdin. Default for claude roles:
#               claude -p --dangerously-skip-permissions --no-session-persistence
#               (check `claude --help` for your installed version). For `cursor` there is no
#               known headless CLI, so AGENT_CMD must be set or you re-prompt "continue" by hand.
#   AGENT_NEXT  override for the agent_next command (tests).
#   AGENT_WAIT  seconds agent_next may wait for this worker's own PRs to merge (default 600).
#
# Run it inside a devcontainer or throwaway VM, never with access to credentials you care about.
set -uo pipefail

ROLE="${1:-}"
shift || true
MAX_RUNS=6
MAX_HOURS=4
MAX_FAILS=3
while [ $# -gt 0 ]; do
  case "$1" in
    --max-runs) MAX_RUNS="$2"; shift 2 ;;
    --max-hours) MAX_HOURS="$2"; shift 2 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
case "$ROLE" in
  cursor|claude-a|claude-b) ;;
  *) echo "usage: $0 <cursor|claude-a|claude-b> [--max-runs N] [--max-hours H]" >&2; exit 2 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMMON="$(cd "$(git rev-parse --git-common-dir 2>/dev/null)/.." 2>/dev/null && pwd || echo "$ROOT")"
PROMPT="$ROOT/.agents/PROMPT_${ROLE}.md"
NEXT="${AGENT_NEXT:-$ROOT/scripts/agent_next}"
export AGENT_ROLE="$ROLE"

if [ -z "${AGENT_CMD:-}" ]; then
  if [ "$ROLE" = "cursor" ]; then
    echo "run_agent: no headless Cursor CLI found; set AGENT_CMD or paste the prompt and say 'continue'." >&2
    exit 2
  fi
  AGENT_CMD="claude -p --dangerously-skip-permissions --no-session-persistence"
fi
[ -f "$PROMPT" ] || { echo "run_agent: missing $PROMPT" >&2; exit 2; }

SUFFIX=$'\n\nRUN MODE: single task. Complete exactly ONE task (claim, tests first, gate, PR, agent_done, handoff note), print the stop summary, then exit. The outer loop restarts you with a fresh context.\n'
LOGDIR="$ROOT/.agents/logs"
mkdir -p "$LOGDIR"
START=$(date +%s)
runs=0
fails=0

stop_requested() { [ -e "$ROOT/.agents/STOP" ] || [ -e "$COMMON/.agents/STOP" ]; }

while true; do
  if stop_requested; then echo "run_agent[$ROLE]: .agents/STOP present; exiting"; break; fi
  if [ "$runs" -ge "$MAX_RUNS" ]; then echo "run_agent[$ROLE]: run cap ($MAX_RUNS) reached"; break; fi
  if [ $(( $(date +%s) - START )) -ge $(( MAX_HOURS * 3600 )) ]; then
    echo "run_agent[$ROLE]: time cap (${MAX_HOURS}h) reached"; break
  fi
  nxt="$($NEXT "$ROLE" --wait "${AGENT_WAIT:-600}" 2>/dev/null | tail -n1)"
  case "$nxt" in
    idle) echo "run_agent[$ROLE]: idle; exiting"; break ;;
    stop) echo "run_agent[$ROLE]: stop requested; exiting"; break ;;
    "") echo "run_agent[$ROLE]: agent_next printed nothing; exiting" >&2; break ;;
  esac
  runs=$((runs + 1))
  log="$LOGDIR/${ROLE}-$(date +%Y%m%dT%H%M%S)-run${runs}.log"
  echo "run_agent[$ROLE]: run $runs/$MAX_RUNS, next task: $nxt (log: ${log#"$ROOT/"})"
  if { cat "$PROMPT"; printf '%s' "$SUFFIX"; } | $AGENT_CMD >"$log" 2>&1; then
    fails=0
  else
    fails=$((fails + 1))
    echo "run_agent[$ROLE]: run failed ($fails/$MAX_FAILS), see $log" >&2
    if [ "$fails" -ge "$MAX_FAILS" ]; then echo "run_agent[$ROLE]: too many failures; exiting" >&2; break; fi
  fi
done
echo "run_agent[$ROLE]: done after $runs run(s)"
