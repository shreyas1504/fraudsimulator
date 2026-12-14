#!/usr/bin/env bash
# Pre-commit entry points. Works from any git worktree: prefers that worktree's .venv,
# then the main checkout's .venv, then python3.
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
COMMON="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)"
PY=python3
for cand in "$ROOT/.venv/bin/python" "$COMMON/.venv/bin/python"; do
  if [ -x "$cand" ]; then PY="$cand"; break; fi
done
cd "$ROOT"
case "${1:-}" in
  ruff-check)  shift; exec "$PY" -m ruff check --no-cache --force-exclude "$@" ;;
  ruff-format) shift; exec "$PY" -m ruff format --check --no-cache --force-exclude "$@" ;;
  ownership)   exec "$PY" scripts/check_ownership.py --staged ;;
  doctor)      exec "$PY" scripts/doctor.py ;;
  *) echo "unknown hook '$1'" >&2; exit 2 ;;
esac
