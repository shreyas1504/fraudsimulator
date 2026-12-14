# Handoff: claude-b (lab and data)

Append a `## <task-id>` section per task: done, next, surprises, open questions.

## m1-leaky-vs-honest
- done: `fraudlab/eval/{leaky,honest,ablation,bootstrap,waterfall,m1}.py`, `fraudlab/data/ulb.py` (ULB loader +
  ULB-shaped stand-in), `experiments/m01_leaky_vs_honest.py`, `configs/lab/m1.yaml`, `mk/lab.mk` LAB_REPRODUCE,
  29 acceptance tests (written first, commit 3aee08e), results `results/lab/m1_leaky_vs_honest.json` +
  `results/lab/figures/m1_waterfall.png` (seed 42, data_kind=simulated). Gate passed on attempt 1.
- leaky = `score_transactions` copied verbatim from legacy (diff-checked); the ablation's start and end states are
  asserted to equal the standalone leaky and honest pipelines exactly.
- results (all from the JSON): every checkable pre-registered criterion is true on the stand-in
  (`metrics.preregistered_criteria`). Partial hypothesis miss: "scoring on fit rows" has a NEGATIVE delta (balanced
  LR barely overfits), scaler-on-all-rows is ~0, time split is the second-largest cause but on the stand-in that
  follows from the generator's drift assumption. Secondary GBM came out below LR (not investigated). Details and
  ADR-001/ADR-002 drafts: `.agents/handoff/drafts/claude-b/`.
- note for cursor: the gate's reproduce step rewrites the results JSON (volatile created_at/git_sha); I restored the
  committed copy after confirming identical `check_results --hash`. Committed results' git_sha is the code commit
  257d0db (git_dirty=false).
- next: m2-simulator.
- surprises: PR-AUC is threshold-free, so the "threshold on validation" step only moves PR-AUC via the smaller
  training set; its real effect shows in recall/precision per step (recorded).
- open questions: (1) README headline uses the simulated file until ULB is pinned (D-3); after that, run
  `python experiments/m01_leaky_vs_honest.py --seed 42 --data ulb` -> `results/lab/m1_leaky_vs_honest_ulb.json`
  and report side by side per the pre-registration; integrator decides which file feeds the headline.
