# m3-leaderboard: M3 model zoo and cross-dataset leaderboard

## Owner
claude-b  (launch 3, priority 11)

## Depends on
- m2-simulator
- prereg-m3-leaderboard

## Goal
LogReg, Random Forest, XGBoost, LightGBM, Isolation Forest behind contracts.detector.Detector, ranked on ULB, PaySim and the simulator by PR-AUC, recall at 1% FPR and $ cost with bootstrap CIs, Holm-corrected paired bootstrap tests, Kendall's tau rank stability.

## Files allowed
Task focus:
- fraudlab/models/zoo.py
- fraudlab/eval/leaderboard.py
- experiments/m03_leaderboard.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m3-leaderboard`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m3_leaderboard`.
1. Every model passes contracts.detector.check_detector_contract.
2. The bootstrap CI test passes on synthetic data with a known answer; Holm correction matches a hand-computed example.
3. The rank table is generated for all three datasets (ULB and PaySim parts skip cleanly with a message when the files are absent; the simulator part always runs).

## Pre-registration
REQUIRED: `docs/preregistration/m3-leaderboard.md` (written by cursor in task `prereg-m3-leaderboard`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-005 gradient-boosted trees vs deep learning for tabular

## Results files
- `results/lab/m3_leaderboard.json` (contracts results envelope, with provenance; produced by `python experiments/m03_leaderboard.py --seed 42`)

## Gate (`make gate TASK=m3-leaderboard`)
```json
{
  "tests": [
    "tests/fraudlab/m3_leaderboard"
  ],
  "min_tests": 12,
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
      "fraudlab/models",
      "fraudlab/eval/leaderboard.py"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m3_leaderboard.json"
  ],
  "reproduce": "{python} experiments/m03_leaderboard.py --seed 42"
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
