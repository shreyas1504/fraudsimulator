# prereg-m1-leaky-vs-honest: Pre-register m1-leaky-vs-honest

## Owner
cursor  (launch 1, priority 3)

## Depends on
- agent-ops

## Goal
Write docs/preregistration/m1-leaky-vs-honest.md (hypothesis, metrics, success threshold, data and split, method, baselines, what counts as a miss, limitations, result placeholder) BEFORE claude-b runs the experiment. The person setting the goalposts is not the one measuring them.

## Files allowed
Task focus:
- docs/preregistration/m1-leaky-vs-honest.md

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/prereg-m1-leaky-vs-honest`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in (none: file check only).
1. `python scripts/check_prereg.py docs/preregistration/m1-leaky-vs-honest.md` passes (all sections, numeric threshold).
2. Thresholds cite the PRD north star or a stated prior; none are chosen after seeing results.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=prereg-m1-leaky-vs-honest`)
```json
{
  "commands": [
    [
      "{python}",
      "scripts/check_prereg.py",
      "docs/preregistration/m1-leaky-vs-honest.md"
    ]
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
