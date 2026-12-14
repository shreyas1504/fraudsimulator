"""Acceptance 2 and 4: the legacy label-copy bug is reproduced, and leaky beats honest."""

from __future__ import annotations

import numpy as np

from fraudlab.eval.leaky import has_label_copy, run_leaky, score_transactions


def test_legacy_label_copy_bug_is_reproduced(small_df):
    out, cm = score_transactions(small_df.copy())
    assert cm is None
    assert (out["predicted_fraud"] == out["Class"]).all()
    assert has_label_copy(out)


def test_label_copy_detector_does_not_flag_a_real_model(small_df):
    out, cm = score_transactions(small_df.copy(), use_ml=True)
    assert cm is not None
    assert not has_label_copy(out)


def test_legacy_ml_mode_fits_scaler_on_every_row(small_df):
    # The legacy ML path calls StandardScaler.fit_transform on all rows before splitting.
    r = run_leaky(small_df, seed=42)
    assert len(r.scaler_fit_row_ids) == len(small_df)
    assert len(r.eval_row_ids) == len(small_df)


def test_leaky_pr_auc_is_perfect_under_label_copy(small_df):
    r = run_leaky(small_df, seed=42)
    assert r.pr_auc == 1.0
    assert r.recall == 1.0 and r.precision == 1.0


def test_leaky_pr_auc_exceeds_honest(small_df, honest_result):
    r = run_leaky(small_df, seed=42)
    assert r.pr_auc > honest_result.pr_auc
    assert np.isfinite(honest_result.pr_auc)
