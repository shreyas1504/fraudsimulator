# m6-memos: M6 SHAP facts packet and verified memos

## Owner
claude-b  (launch 3, priority 17)

## Depends on
- m3-leaderboard
- prereg-m6-memos

## Goal
SHAP top-k contributions become a structured facts packet; the memo is written only from that packet (LLM optional, template fallback default); a rule-based verifier (number and feature matching, optional LLM judge) flags unbacked claims. Report the ungrounded-claim rate before and after the verifier. The verifier must be reusable by AgentGuard's intent layer (X6).

## Files allowed
Task focus:
- fraudlab/explain/{shap_facts,memo,verifier}.py
- experiments/m06_memos.py
- configs/lab/llm_cache/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m6-memos`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m6_memos`.
1. The verifier catches 100% of planted false claims in a test set.
2. Memos without an API key fall back to the template; no key is ever required.

## Pre-registration
REQUIRED: `docs/preregistration/m6-memos.md` (written by cursor in task `prereg-m6-memos`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-009 grounded facts packet + verifier vs free-form LLM or RAG

## Results files
- `results/lab/m6_memos.json` (contracts results envelope, with provenance; produced by `python experiments/m06_memos.py --seed 42`)

## Gate (`make gate TASK=m6-memos`)
```json
{
  "tests": [
    "tests/fraudlab/m6_memos"
  ],
  "min_tests": 8,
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
      "fraudlab/explain"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m6_memos.json"
  ],
  "reproduce": "{python} experiments/m06_memos.py --seed 42"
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
