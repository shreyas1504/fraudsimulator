"""Acceptance 1: the honest pipeline never sees test rows during fitting."""

from __future__ import annotations

import numpy as np

from fraudlab.eval.honest import best_f1_threshold, time_split


def test_time_split_is_ordered_disjoint_and_complete(small_df):
    train, val, test = time_split(small_df)
    assert len(train) + len(val) + len(test) == len(small_df)
    assert not (set(train) & set(val) or set(train) & set(test) or set(val) & set(test))
    t = small_df["Time"]
    assert t.loc[train].max() <= t.loc[val].min()
    assert t.loc[val].max() <= t.loc[test].min()
    assert abs(len(train) / len(small_df) - 0.6) < 0.001
    assert abs(len(test) / len(small_df) - 0.2) < 0.001


def test_honest_fit_rows_never_include_test_rows(honest_result):
    r = honest_result
    assert len(set(r.fit_row_ids) & set(r.eval_row_ids)) == 0
    assert len(set(r.threshold_row_ids) & set(r.eval_row_ids)) == 0
    assert len(set(r.fit_row_ids) & set(r.threshold_row_ids)) == 0


def test_honest_scaler_is_fit_on_training_split_only(small_df, honest_result):
    r = honest_result
    assert np.array_equal(np.sort(r.scaler_fit_row_ids), np.sort(r.fit_row_ids))
    scaler = r.model.named_steps["scale"]
    assert scaler.n_samples_seen_ == len(r.fit_row_ids)
    train_mean = small_df.loc[r.fit_row_ids, r.feature_names].mean().to_numpy()
    assert np.allclose(scaler.mean_, train_mean)


def test_threshold_is_chosen_on_validation_not_test(honest_result):
    r = honest_result
    assert r.threshold == best_f1_threshold(r.y_threshold, r.scores_threshold)
    assert 0.0 < r.pr_auc <= 1.0
    assert r.n_eval == len(r.eval_row_ids)


def test_best_f1_threshold_known_answer():
    y = np.array([0, 0, 1, 1, 0, 1])
    s = np.array([0.1, 0.2, 0.8, 0.9, 0.3, 0.7])
    assert best_f1_threshold(y, s) == 0.7
