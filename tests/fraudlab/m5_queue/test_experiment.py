"""The queue experiment end to end on a small config."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.queue.experiment import alert_pool, arrivals, load_config, run_queue

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def small_cfg():
    return load_config(
        overrides={
            "seeds": {"first": 2000, "count": 3},
            "days": 3,
            "simulator": {"overrides": {"days": 4, "entities": {"n_customers": 1500}}},
            "utilisation": [0.5, 1.5],
            "staffing": {"analysts": [4, 10, 16]},
            "validity": {"n_arrivals": 200_000, "warmup": 2_000, "rho": [0.5], "c": 2},
            "supplementary_validity": {"n_arrivals": 20_000, "seeds": 1, "power_seeds": 2},
            "bootstrap": {"n_resamples": 100},
            "workers": 1,
        }
    )


def test_alert_pool_is_scored_simulator_events(small_cfg):
    pool = alert_pool(small_cfg, seed=42)
    assert set(pool) >= {"p", "amount", "is_fraud", "hour_profile"}
    assert len(pool["p"]) == len(pool["amount"]) == len(pool["is_fraud"])
    assert ((pool["p"] >= 0) & (pool["p"] <= 1)).all()
    assert pool["is_fraud"].mean() > 0.05  # alerts are fraud-rich compared with all traffic
    assert np.isclose(pool["hour_profile"].sum(), 1.0) and len(pool["hour_profile"]) == 24


def test_arrivals_follow_the_hourly_profile_and_rate(small_cfg):
    pool = alert_pool(small_cfg, seed=42)
    a = arrivals(pool, rate_per_hour=40.0, days=20, mu=4.0, rng=np.random.default_rng(0))
    assert np.all(np.diff(a["arrival"]) >= 0)
    assert len(a["arrival"]) == pytest.approx(40 * 24 * 20, rel=0.05)
    hours = (a["arrival"] % 24).astype(int)
    share = np.bincount(hours, minlength=24) / len(hours)
    assert np.abs(share - pool["hour_profile"]).max() < 0.02
    assert a["service"].mean() == pytest.approx(0.25, rel=0.05)


def test_small_run_is_valid_deterministic_and_complete(small_cfg, tmp_path):
    env = run_queue(small_cfg, seed=42, out_json=tmp_path / "q.json", out_figure=tmp_path / "q.png")
    validate_envelope(env)
    m = env["metrics"]
    assert m["validity"]["value"]["all_pass"] in (True, False)
    table = m["utilisation"]["value"]
    assert set(table) == {"0.5", "1.5"}
    for row in table.values():
        assert set(row["policies"]) == {"fifo", "probability", "expected_loss"}
        for pol in row["policies"].values():
            assert {"caught_usd", "expired", "backlog_end", "p50_hours", "p95_hours"} <= set(pol)
        assert "expected_loss_vs_fifo" in row["gains"]
    staff = m["staffing"]["value"]
    assert [r["analysts"] for r in staff["curve"]] == [4, 10, 16]
    assert set(staff["smallest_n_95pct"]) == {"fifo", "probability", "expected_loss"}
    crit = m["preregistered_criteria"]["value"]
    assert {"validity", "overload_gain", "ample_capacity_equal", "deadline_property_test"} <= set(
        crit
    )
    assert (tmp_path / "q.png").exists()
    again = run_queue(
        {**small_cfg, "workers": 2},
        seed=42,
        out_json=tmp_path / "b.json",
        out_figure=tmp_path / "q.png",
    )
    assert results_hash(again) == results_hash(env)


def test_entry_point(small_cfg, tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({**small_cfg, "seeds": {"first": 2000, "count": 2}}))
    out = tmp_path / "o.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m05_queue.py"),
            "--seed",
            "42",
            "--config",
            str(p),
            "--out",
            str(out),
            "--no-figure",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=600,
    )
    assert proc.returncode == 0, proc.stderr
    assert "expected_loss" in proc.stdout
    validate_envelope(json.loads(out.read_text()))


def test_failed_validity_withholds_policy_results(small_cfg, tmp_path):
    cfg = {**small_cfg, "validity": {**small_cfg["validity"], "tolerance": 0.0}}
    cfg["seeds"] = {"first": 2000, "count": 1}
    env = run_queue(cfg, seed=42, out_json=tmp_path / "w.json", out_figure=tmp_path / "w.png")
    validate_envelope(env)
    m = env["metrics"]
    assert m["policy_results_withheld"]["value"] is True
    assert m["utilisation"]["value"] == {"status": "withheld"}
    assert "withheld" in m["preregistered_criteria"]["value"]["overload_gain"]["status"]
    assert not (tmp_path / "w.png").exists()
    assert "artifacts" not in env
