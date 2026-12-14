# m1-leaky-vs-honest: M1 leaky vs honest: why my first fraud model lied

## Owner
claude-b  (launch 1, priority 1)

## Depends on
- agent-ops
- prereg-m1-leaky-vs-honest

## Goal
Leaky pipeline = a copy of legacy/fraud_engine.py (label-copy mode, scaler fit on all rows, random split, scored on all rows, threshold picked on test). Honest pipeline = time-ordered split on `Time` (train, validation, test), scaling inside an sklearn Pipeline, threshold chosen on validation, metrics on test only, 1,000-sample bootstrap CI. Ablation adds one fix at a time. Output: leaky PR-AUC vs honest PR-AUC with CI and a waterfall of inflation by cause. Dataset: ULB (`python scripts/download_data.py verify ulb`; if absent use the documented synthetic stand-in generator with the same shape for CI and clearly label results `data_kind=simulated`; real-data results are produced locally when the file is present).

## Files allowed
Task focus:
- fraudlab/eval/{leaky,honest,bootstrap}.py
- experiments/m01_leaky_vs_honest.py
- configs/lab/m1.yaml
- results/lab/m1_leaky_vs_honest.json (+ figures)

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m1-leaky-vs-honest`):
- `fraudlab/**`
- `streaming/**`
- `pipeline/**`
- `dbt/**`
- `tests/fraudlab/**`
- `experiments/m*`
- `experiments/m*/**`
- `configs/lab/**`
- `results/lab/**`
- `mk/lab.mk`
- `docker-compose.lab.yml`
- `app/pages/lab_*`
- `app/pages/lab_*/**`
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/claude-b.md`, `.agents/handoff/drafts/claude-b/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m1_leaky_vs_honest`.
1. The honest pipeline never sees test rows during fitting: a test asserts the row-ID intersection of fit data and test data is empty, and that the scaler's fit data is the training split only.
2. The leaky PR-AUC exceeds the honest PR-AUC on the same data.
3. The ablation's per-fix parts add up to the total inflation (within a tiny float tolerance).
4. The legacy label-copy bug is reproduced in the leaky path and detected by a test (predicted_fraud == Class).
5. Bootstrap CI helper passes a synthetic known-answer test.
6. Results JSON carries provenance and data_kind; the experiment is deterministic for a seed.
7. Waterfall figure is generated from the results JSON only.

## Pre-registration
REQUIRED: `docs/preregistration/m1-leaky-vs-honest.md` (written by cursor in task `prereg-m1-leaky-vs-honest`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-001 time-based split vs random split
- ADR-002 PR-AUC / recall at fixed FPR / $ cost vs accuracy or ROC-AUC

## Results files
- `results/lab/m1_leaky_vs_honest.json` (contracts results envelope, with provenance; produced by `python experiments/m01_leaky_vs_honest.py --seed 42`)

## Gate (`make gate TASK=m1-leaky-vs-honest`)
```json
{
  "tests": [
    "tests/fraudlab/m1_leaky_vs_honest"
  ],
  "min_tests": 10,
  "regression": [
    "tests/fraudlab"
  ],
  "lint": [
    "fraudlab",
    "tests/fraudlab",
    "experiments",
    "streaming",
    "pipeline"
  ],
  "coverage": {
    "paths": [
      "fraudlab/eval"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m1_leaky_vs_honest.json"
  ],
  "reproduce": "{python} experiments/m01_leaky_vs_honest.py --seed 42",
  "commands": [
    [
      "{python}",
      "scripts/gen_readme.py",
      "--require",
      "results/lab/m1_leaky_vs_honest.json"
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
