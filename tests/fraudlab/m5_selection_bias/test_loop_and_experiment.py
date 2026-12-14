"""The feedback loop on the lab simulator, and the experiment end to end on a small config."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.bias.feedback_loop import LoopSettings, run_feedback_loop
from fraudlab.bias.m5 import load_config, run_m5

ROOT = Path(__file__).resolve().parents[3]


def _data(n=30_000, seed=0):
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < 0.02).astype(int)
    X = rng.normal(size=(n, 4))
    X[:, 0] += 1.5 * y
    return X, y, np.arange(n, dtype=float)


def test_loop_flags_top_k_explores_at_its_propensity_and_hides_unreviewed_labels():
    X, y, t = _data()
    out = run_feedback_loop(X, y, t, LoopSettings(), np.random.default_rng(1))
    obs = out.observed
    n_eval = len(out.y)
    assert n_eval == pytest.approx(len(y) * 10 / 11, abs=11)
    per_round = np.bincount(out.round_index, minlength=10)
    flagged = np.bincount(out.round_index[obs.flagged], minlength=10)
    np.testing.assert_array_equal(flagged, np.ceil(0.01 * per_round).astype(int))
    assert not (obs.flagged & obs.explored).any()
    rate = obs.explored.sum() / (~obs.flagged).sum()
    assert rate == pytest.approx(0.01, rel=0.25)
    assert (obs.label[~(obs.flagged | obs.explored)] == -1).all()
    assert not (obs.chargeback & (out.y == 0)).any()
    assert out.refits == 10


def test_loop_is_seeded_and_depends_on_q():
    X, y, t = _data()
    a = run_feedback_loop(X, y, t, LoopSettings(), np.random.default_rng(1)).observed
    b = run_feedback_loop(X, y, t, LoopSettings(), np.random.default_rng(1)).observed
    np.testing.assert_array_equal(a.explored, b.explored)
    c = run_feedback_loop(X, y, t, LoopSettings(chargeback_q=0.9), np.random.default_rng(1))
    assert c.observed.chargeback.sum() > a.chargeback.sum()


def test_settings_are_validated():
    with pytest.raises(ValueError):
        LoopSettings(explore_rate=0.0)
    with pytest.raises(ValueError):
        LoopSettings(chargeback_q=1.5)


@pytest.fixture
def small_cfg():
    return load_config(
        overrides={
            "repetitions": {"first_seed": 1000, "count": 4},
            "simulator": {"overrides": {"days": 4, "entities": {"n_customers": 1500}}},
            "bootstrap": {"n_resamples": 50},
            "summary_bootstrap": {"n_resamples": 50},
            "workers": 1,
        }
    )


def test_experiment_small_run_is_valid_and_deterministic(small_cfg, tmp_path):
    env = run_m5(small_cfg, seed=42, out_json=tmp_path / "m5.json")
    validate_envelope(env)
    assert env["data_kind"] == "simulated"
    m = env["metrics"]
    for target in ("fraud_rate", "recall"):
        for est in ("naive", "naive_chargebacks", "ipw", "ipw_clipped", "ipw_self_normalized"):
            assert f"default_{target}_{est}_rel_bias" in m
            assert f"default_{target}_{est}_coverage" in m
            assert f"default_{target}_{est}_variance_ratio" in m
    table = m["settings"]["value"]
    assert set(table) == {"default", "q_0.1", "q_0.6", "explore_0.005", "explore_0.02"}
    crit = m["preregistered_criteria"]["value"]
    assert {"naive_bias_below_minus_0_20", "ipw_unbiased_and_covered"} <= set(crit)
    assert m["repetitions"]["value"] == 4
    again = run_m5({**small_cfg, "workers": 2}, seed=42, out_json=tmp_path / "again.json")
    assert results_hash(again) == results_hash(env)


def test_experiment_entry_point(small_cfg, tmp_path):
    cfg_path = tmp_path / "m5.yaml"
    small = {**small_cfg, "repetitions": {"first_seed": 1000, "count": 2}}
    cfg_path.write_text(yaml.safe_dump(small))
    out = tmp_path / "out.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m05_selection_bias.py"),
            "--seed",
            "42",
            "--config",
            str(cfg_path),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=600,
    )
    assert proc.returncode == 0, proc.stderr
    assert "ipw" in proc.stdout
    validate_envelope(json.loads(out.read_text()))
