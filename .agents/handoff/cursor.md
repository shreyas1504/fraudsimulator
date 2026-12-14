# Handoff: cursor (integrator)

Append a `## <task-id>` section per task: done, next, surprises, open questions.

## p0-product-brief
- done: PRD with the pre-registered north star (macro catch rate >= 0.90, CI lower bound >= 0.85, at <= 2 confirmations per 1,000 benign payments; false-block <= 0.1%; p99 < 50 ms), Apache-2.0 + CC-BY-4.0, duplicate `.gitignore ` and committed `__pycache__` removed, `agentguard/` and `fraudlab/` split, old demo preserved in `legacy/`, remote rename instructions in docs/RENAME.md (not executed).
- next: m0-foundation.
- surprises: none.
- open questions: D-1 (remote rename).

## m0-foundation
- done: pyproject extras (product, lab, app, dev) with every planned library, Makefile, ruff, pytest (importlib mode), coverage, pre-commit, CI (lint-test, doctor-reproduce with `env -i`, ownership, gate), `scripts/download_data.py` with size/rows/sha256 verification and no credentials, `make doctor`, docs/PLAN.md copy.
- next: agent-ops.
- surprises: Redpanda (BSL) and redis > 7.2 (RSAL/SSPL) are non-free, so `make doctor` rejects them; the streaming task uses `apache/kafka` (see D-2). Kaggle needs a login, so dataset sha256 pins are a human step (D-3).
- open questions: D-2, D-3.

## agent-ops
- done: contracts (5 JSON Schemas, typed stubs, hash lock, results envelope with provenance), board (48 tasks, generated from scripts/board_spec.py), task cards, worker prompts, scripts agent_next / agent_claim / agent_done / agent_block / agent_board, check_ownership, run_gate (evidence JSON, 3 attempts, 90 minutes), check_results, check_prereg, run_agent.sh, worktrees, pre-commit hooks.
- design notes: status is one file per task under `.agents/status/` (no merge conflicts); `done` counts only when it is on main; the gate record must match HEAD or only bookkeeping files may have changed since it; blocked tasks keep WIP on their own branch and record the block on a clean `-blocked` branch.
- next: prereg-m1-leaky-vs-honest, prereg-x2-firewall, prereg-x3-eval, then app-shell and readme-numbers.
- open questions: D-5, D-6.
