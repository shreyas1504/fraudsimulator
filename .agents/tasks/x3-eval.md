# x3-eval: X3 pre-registered evaluation and adaptive attacker

## Owner
claude-a  (launch 1, priority 5)

## Depends on
- x2-firewall
- x2b-intent-v2
- prereg-x3-eval

## Goal
Run the pre-registered evaluation: catch rate per attack type per layer (ablation heatmap), catch rate at the fixed friction budget (north star: <= 2 human confirmations per 1,000 benign agent payments), false blocks on benign, confirmations per 1K payments, p99 latency; a search-based adaptive attacker (LLM variant optional, outputs cached in the repo) with the evasion-vs-budget curve before and after hardening. Provides the AgentPay-Bench scoring script (agentguard/bench/score.py) and the benchmark generator.

## Files allowed
Task focus:
- agentguard/bench/** (score.py, taxonomy.py, generate.py)
- agentguard/sim/attacks/adaptive.py
- experiments/x3_eval.py
- experiments/x3_adaptive.py
- configs/agentguard/eval.yaml
- results/agentguard/** (JSON + figures)

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x3-eval`):
- `agentguard/**`
- `tests/agentguard/**`
- `experiments/x*`
- `experiments/x*/**`
- `configs/agentguard/**`
- `results/agentguard/**`
- `mk/product.mk`
- `app/pages/agent_*`
- `app/pages/agent_*/**`
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/claude-a.md`, `.agents/handoff/drafts/claude-a/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x3_eval`.
1. Results JSON (envelope + provenance) exist for: per-attack per-layer catch rates, north-star at the friction budget, false-block rate, confirmations per 1K, p99 latency, evasion-vs-budget before and after hardening.
2. The threshold bookkeeping follows docs/preregistration/x3-eval.md exactly (same metric definitions, same bootstrap CI, same friction-budget calibration on a separate calibration split); misses are reported as misses.
3. Determinism: two runs of `make reproduce` entries for X3 give identical results hashes.
4. The adaptive attacker respects its budget and constraints (property test); evasion rate is non-decreasing in budget; hardening reduces evasion at a fixed budget (or the result is recorded as a miss).
5. Ablation: the full firewall's macro-average catch rate is compared to each single layer and to the named baselines (approve-all, amount-threshold rule).
6. AgentPay-Bench scoring script reproduces the published numbers from the released dataset on a fresh clone (test runs it on a regenerated bench).
7. Heatmap and curve figures are generated from the results JSON only (a test regenerates them from JSON).
8. No API key is needed; any LLM-attacker outputs are cached files under configs/agentguard/llm_cache/ and replayed.

## Pre-registration
REQUIRED: `docs/preregistration/x3-eval.md` (written by cursor in task `prereg-x3-eval`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- ADR-021 agent payment firewall vs other frontier options (evidence section)
- ADR-025 free-infrastructure-only policy (evidence)

## Results files
- `results/agentguard/x3_eval.json` (contracts results envelope, with provenance; produced by `python experiments/x3_eval.py --seed 42 && python experiments/x3_adaptive.py --seed 42`)
- `results/agentguard/x3_adaptive.json` (contracts results envelope, with provenance; produced by `python experiments/x3_eval.py --seed 42 && python experiments/x3_adaptive.py --seed 42`)

## Gate (`make gate TASK=x3-eval`)
```json
{
  "tests": [
    "tests/agentguard/x3_eval"
  ],
  "min_tests": 15,
  "regression": [
    "tests/agentguard"
  ],
  "lint": [
    "agentguard",
    "tests/agentguard",
    "experiments"
  ],
  "coverage": {
    "paths": [
      "agentguard/bench",
      "agentguard/sim/attacks/adaptive.py"
    ],
    "min": 80
  },
  "results": [
    "results/agentguard/x3_eval.json",
    "results/agentguard/x3_adaptive.json"
  ],
  "reproduce": "{python} experiments/x3_eval.py --seed 42 && {python} experiments/x3_adaptive.py --seed 42",
  "commands": [
    [
      "{python}",
      "scripts/gen_readme.py",
      "--require",
      "results/agentguard/x3_eval.json",
      "results/agentguard/x3_adaptive.json"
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
