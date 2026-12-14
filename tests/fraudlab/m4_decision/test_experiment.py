"""M4 end to end on a small config: results envelope, sensitivity grid, Pareto, figure, determinism."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.decision.m4 import load_config, plot_m4, run_m4

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def small_cfg(tmp_path):
    m3 = {
        "metrics": {
            "leaderboard": {
                "value": {
                    "simulator": {
                        "status": "ok",
                        "ranking": [
                            {
                                "rank": 1,
                                "model": "lightgbm",
                                "config": {
                                    "n_estimators": 200,
                                    "num_leaves": 15,
                                    "learning_rate": 0.1,
                                    "min_child_samples": 20,
                                    "subsample": 1.0,
                                    "colsample_bytree": 1.0,
                                    "scale_pos_weight": 1.0,
                                },
                            }
                        ],
                    },
                    "ulb": {"status": "skipped", "message": "skipped: absent"},
                }
            }
        }
    }
    m3_path = tmp_path / "m3.json"
    m3_path.write_text(json.dumps(m3))
    return load_config(
        overrides={
            "m3_results": str(m3_path),
            "datasets": ["simulator", "ulb"],
            "ulb_path": str(tmp_path / "absent.csv"),
            "simulator": {
                "overrides": {
                    "days": 6,
                    "entities": {"n_customers": 1500, "n_merchants": 200},
                    "attacks": {
                        "card_testing": {"campaigns": 10},
                        "account_takeover": {"incidents": 10},
                        "device_ring": {"rings": 2},
                        "merchant_collusion": {"merchants": 1},
                    },
                },
                "min_events": 1000,
            },
            "bootstrap": {"n_resamples": 80},
            "sensitivity": {"friction_cost": [1.0, 5.0], "step_up_catch_rate": [0.5, 0.95]},
            "pareto": {"friction_multipliers": [0.5, 1, 4]},
        }
    )


def test_small_run_writes_a_valid_envelope(small_cfg, tmp_path):
    out, fig = tmp_path / "m4.json", tmp_path / "m4.png"
    env = run_m4(small_cfg, seed=42, out_json=out, out_figure=fig)
    validate_envelope(env)
    m = env["metrics"]
    table = m["datasets"]["value"]
    assert table["ulb"]["status"] == "skipped"
    sim = table["simulator"]
    assert sim["model"] == "lightgbm"
    assert set(sim["calibration"]) == {"raw", "platt", "isotonic"}
    assert sim["chosen_calibrator"] in ("platt", "isotonic")
    for k in ("best_single_threshold", "three_way", "approve_all", "two_way_expected_cost"):
        assert "cost_per_10k" in sim["policies"][k]
    sav = m["simulator_saving_per_10k"]
    assert sav["ci_low"] <= sav["value"] <= sav["ci_high"]
    assert sim["validation"]["three_way_cost"] <= sim["validation"]["single_cost"] + 1e-6
    cells = sim["sensitivity"]
    assert len(cells) == 4
    assert all(
        {"friction_cost", "step_up_catch_rate", "saving_per_10k", "ci_includes_zero"} <= set(c)
        for c in cells
    )
    assert sim["pareto"] and any(p["efficient"] for p in sim["pareto"])
    crit = m["preregistered_criteria"]["value"]["simulator"]
    assert {"reliability_error_le_0_02", "saving_positive_ci", "never_worse_on_validation"} <= set(
        crit
    )
    assert crit["never_worse_on_validation"] is True
    assert fig.exists()
    plotted = plot_m4(out, tmp_path / "again.png")
    assert "simulator" in plotted
    again = run_m4(small_cfg, seed=42, out_json=tmp_path / "b.json", out_figure=fig)
    assert results_hash(again) == results_hash(env)


def test_missing_m3_results_is_a_clear_error(small_cfg, tmp_path):
    cfg = {**small_cfg, "m3_results": str(tmp_path / "nope.json")}
    with pytest.raises(FileNotFoundError, match="m3"):
        run_m4(cfg, seed=42, out_json=None, out_figure=None)


def test_entry_point(small_cfg, tmp_path):
    p = tmp_path / "cfg.yaml"
    p.write_text(yaml.safe_dump(small_cfg))
    out = tmp_path / "o.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m04_decision.py"),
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
    assert "saving" in proc.stdout
    validate_envelope(json.loads(out.read_text()))
