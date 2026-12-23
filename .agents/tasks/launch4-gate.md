# launch4-gate: LAUNCH 4 gate: write-up, model card, datasheet, threat model, postmortem, tag v4.0

## Owner
cursor  (launch 4, priority 34)

## Depends on
- launch3-gate
- m7-app
- m7-serving

## Goal
GitHub Pages write-up (mkdocs), model card, simulator datasheet, threat model, lab notebook, glossary, one simulated incident with blameless postmortem, resume bullets, 3-minute video script. Zenodo DOI and video upload are owner steps logged in DECISIONS_NEEDED.

## Files allowed
Task focus:
- site/**
- docs/**
- mkdocs.yml
- api/incident.py
- api/monitor.py
- results/serving/m7_incident.json
- scripts/gen_site.py
- scripts/site_hooks.py
- scripts/check_links.py
- scripts/launch_gate.py
- scripts/gen_readme.py
- Makefile
- .github/workflows/**
- CHANGELOG.md
- README.md

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/launch4-gate`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/launch4`.
1. mkdocs build --strict succeeds.
2. Link check passes.
3. scripts/launch_gate.py --launch 4 passes.
4. The simulated incident is replayed through /score from a fixed seed; the postmortem's numbers trace to its results file.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files
- `results/serving/m7_incident.json` (contracts results envelope, with provenance; produced by `python -m api.incident --seed 42`)

## Gate (`make gate TASK=launch4-gate`)
```json
{
  "tests": [
    "tests/root/launch4"
  ],
  "min_tests": 3,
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
      "api/incident.py",
      "api/monitor.py",
      "scripts/gen_site.py",
      "scripts/check_links.py"
    ],
    "min": 80
  },
  "results": [
    "results/serving/m7_incident.json"
  ],
  "reproduce": "{python} -m api.incident --seed 42"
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
