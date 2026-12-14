# x4-bench-release: X4 AgentPay-Bench v1.0 packaging, scoring docs, contribution guide

## Owner
cursor  (launch 1, priority 20)

## Depends on
- x3-eval
- x4-arena

## Goal
Package the frozen v1.0 benchmark (dataset files, generator, scoring script, taxonomy mapping, dataset card, CITATION.cff, attack-pack contribution guide). Publishing to Hugging Face Datasets and Zenodo needs the owner's accounts: prepare everything, log the exact publish steps in .agents/DECISIONS_NEEDED.md.

## Files allowed
Task focus:
- docs/bench/**
- CITATION.cff
- scripts/package_bench.py
- tests/root/x4_bench_release/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/x4-bench-release`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/x4_bench_release`.
1. Scoring script reproduces the published numbers from the packaged dataset on a fresh clone (test).
2. Dataset card and CC-BY notice present; checksums recorded.
3. Contribution guide's example attack pack validates.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=x4-bench-release`)
```json
{
  "tests": [
    "tests/root/x4_bench_release"
  ],
  "min_tests": 6,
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
