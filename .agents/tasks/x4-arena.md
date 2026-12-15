# x4-arena: X4 Agent Checkout Arena (runs the real firewall in-process)

## Owner
cursor  (launch 1, priority 20)

## Depends on
- x2-firewall
- x3-eval
- app-shell

## Goal
Landing page: type an intent, watch the agent shop step by step, toggle an attack (e.g. inject a hidden prompt into a merchant page), watch the four layers light up with the decision, reason trace and a short verified memo. REAL firewall, in-memory state store, no backend, no replay. Cold start under 15 s. Wake-up message for sleeping free hosts.

## Files allowed
Task focus:
- app/Home.py
- app/pages/agent_arena.py (integrator override of the A glob)
- app/shell/**
- docs/arena.md

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/x4-arena`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/x4_arena`.
1. AppTest: every one of the 7 attacks can be toggled. Six yield a non-approve decision with the expected layer lit, for every variant. Hijacked credentials is the X3 miss (catch rate 0.008): the page must say 'not caught' and quote the rate from results/agentguard/x3_eval.json, never fake a catch.
2. Benign flow approves.
3. The page imports agentguard and calls Firewall.check (a test patches check and sees it called: no replay).
4. No network access and no API key needed (test runs with sockets disabled).
5. Cold start (import + first decision) measured and recorded in results/arena_coldstart.json.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files
- `results/arena_coldstart.json` (contracts results envelope, with provenance; produced by `python scripts/arena_coldstart.py --keep-if-same`)

## Gate (`make gate TASK=x4-arena`)
```json
{
  "tests": [
    "tests/root/x4_arena"
  ],
  "min_tests": 10,
  "lint": [
    "scripts",
    "contracts",
    "app",
    "api",
    "tests/root"
  ],
  "regression": [
    "tests/root"
  ],
  "coverage": {
    "paths": [
      "app/shell/arena.py"
    ],
    "min": 80
  },
  "results": [
    "results/arena_coldstart.json"
  ],
  "reproduce": "{python} scripts/arena_coldstart.py --keep-if-same"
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
