"""Acceptance 3: the ablation's per-fix parts add up to the total inflation."""

from __future__ import annotations

import dataclasses
import itertools

from fraudlab.eval.ablation import FIXES, HONEST_SPEC, LEAKY_SPEC, run_spec


def test_ablation_parts_sum_to_total_inflation(ablation_result):
    a = ablation_result
    total = sum(s["delta"] for s in a.steps)
    assert abs(total - a.inflation) < 1e-9
    assert abs(a.inflation - (a.leaky.pr_auc - a.honest.pr_auc)) < 1e-12


def test_ablation_applies_one_fix_at_a_time_in_preregistered_order(ablation_result):
    names = [s["fix"] for s in ablation_result.steps]
    assert names == [
        "remove_label_copy",
        "score_held_out_rows_only",
        "scaler_inside_pipeline",
        "threshold_on_validation",
        "time_ordered_split",
    ]
    assert names == [f.name for f in FIXES]
    spec = LEAKY_SPEC
    for fix in FIXES:
        nxt = fix.apply(spec)
        changed = [
            f.name
            for f in dataclasses.fields(spec)
            if getattr(spec, f.name) != getattr(nxt, f.name)
        ]
        assert changed == [fix.field]
        spec = nxt
    assert spec == HONEST_SPEC


def test_ablation_endpoints_match_the_standalone_pipelines(
    small_df, ablation_result, honest_result
):
    from fraudlab.eval.leaky import run_leaky

    assert ablation_result.leaky.pr_auc == run_leaky(small_df, seed=42).pr_auc
    assert ablation_result.honest.pr_auc == honest_result.pr_auc
    assert ablation_result.steps[0]["pr_auc_before"] == ablation_result.leaky.pr_auc
    assert ablation_result.steps[-1]["pr_auc_after"] == ablation_result.honest.pr_auc


def test_steps_chain(ablation_result):
    steps = ablation_result.steps
    for a, b in itertools.pairwise(steps):
        assert a["pr_auc_after"] == b["pr_auc_before"]


def test_run_spec_honest_never_fits_on_eval_rows(small_df):
    r = run_spec(small_df, HONEST_SPEC, seed=42)
    assert not set(r.fit_row_ids) & set(r.eval_row_ids)
    assert not set(r.scaler_fit_row_ids) & set(r.eval_row_ids)
