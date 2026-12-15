# resolve-reqs-4: Resolve REQ-9 and REQ-12: dated pre-registration amendments, pinned data, real-data rerun tasks

## Owner
cursor  (launch 2, priority 25)

## Depends on
- agent-ops

## Goal
REQ-9 (amendment A1 of the m5-queue pre-registration, with a checker for dated amendments), REQ-12 (rerun tasks for claude-b on the real ULB and PaySim data, a stated PaySim rule in m3-leaderboard amendment A1, the data visible to the clean gate worktree, data/manifest.json pinned).

## Files allowed
Task focus:
- scripts/check_prereg.py
- scripts/merge_queue.py
- scripts/board_spec.py
- scripts/build_board.py
- data/manifest.json
- docs/preregistration/m5-queue.md
- docs/preregistration/m3-leaderboard.md
- tests/root/test_resolve_reqs_4.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/resolve-reqs-4`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_resolve_reqs_4.py`.
1. check_prereg accepts a dated amendment (authorised by, reason, results seen, changes, unchanged) placed after Result and rejects incomplete, undated or misplaced ones; an amendment is not counted as moving the goalposts.
2. The m5-queue amendment fixes the new validity check and says what was seen before it; the m3-leaderboard amendment fixes the PaySim rule before any real run.
3. Four claude-b tasks exist (m5-queue-rerun, m1-real-ulb, m3-real-data, m4-real-data), write new results files for real data, and depend on this task.
4. The merge queue's clean gate worktree sees data/raw by symlink when the main checkout has it, and nothing otherwise.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=resolve-reqs-4`)
```json
{
  "tests": [
    "tests/root/test_resolve_reqs_4.py"
  ],
  "min_tests": 30,
  "lint": [
    "scripts",
    "contracts",
    "app",
    "api",
    "tests/root"
  ],
  "regression": [
    "tests/root"
  ]
}
```

## Definition of done
- Acceptance tests were written first, are listed in this card, and all pass.
- `make gate TASK=<id>` is green on the final commit (ruff, task tests, regression, >= 80% coverage on the task's modules).
- Runs end to end through its public entry point (`make` target, Dagster asset, API route or app page), not only a notebook.
- Deterministic: two runs with the same seed give identical results hashes.
- Every number written anywhere comes from a results JSON with provenance (see contracts/results.py).
- ADR draft and lab-notebook entry saved under .agents/handoff/drafts/<worker>/ (the integrator finalizes them into docs/).
- PR is open from agent/<worker>/<task>, `scripts/agent_done <id>` succeeded, and a `## <id>` handoff section exists.
