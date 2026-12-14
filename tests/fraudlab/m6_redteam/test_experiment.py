"""M6 red-team end to end on a small config: envelope, budgets, retraining, determinism, CLI."""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.redteam.experiment import load_config, run_redteam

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
                                "model": "logreg",
                                "config": {"C": 1.0, "class_weight": None},
                            }
                        ],
                    }
                }
            }
        }
    }
    m3_path = tmp_path / "m3.json"
    m3_path.write_text(json.dumps(m3))
    return load_config(
        overrides={
            "m3_results": str(m3_path),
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
            "attack": {"n_test_frauds": 120, "budgets": [5, 20, 60], "n_collect": 120},
            "bootstrap": {"n_resamples": 50},
        }
    )


def test_small_run_writes_a_valid_envelope(small_cfg, tmp_path):
    out = tmp_path / "m6.json"
    env = run_redteam(small_cfg, seed=42, out_json=out, out_figure=tmp_path / "f.png")
    validate_envelope(env)
    assert env["preregistration"] == "docs/preregistration/m6-redteam.md"
    r = env["metrics"]["redteam"]["value"]
    assert r["model"] == "logreg"
    for arm in ("undefended_search", "undefended_random", "retrained_search", "retrained_random"):
        curve = r["curves"][arm]
        assert set(curve) == {"5", "20", "60"}
        vals = [curve[q]["value"] for q in ("5", "20", "60")]
        assert all(a <= b for a, b in itertools.pairwise(vals))
        assert all(curve[q]["ci_low"] <= curve[q]["value"] <= curve[q]["ci_high"] for q in curve)
    assert set(r["criteria"]) == {
        "constraints_hold",
        "non_decreasing",
        "undefended_evasion_at_max",
        "retraining",
    }
    assert r["criteria"]["constraints_hold"]["pass"] is True
    assert "clean_pr_auc_change" in r["retraining"]
    assert r["retraining"]["evasions_added"] >= 0
    assert 0 < r["n_test_frauds"] <= 120  # min(n_test_frauds, frauds in the test period)
    assert r["attacks"]["undefended_search"]["n"] == r["n_test_frauds"]
    if r["n_test_frauds"] < 120:
        assert any("Deviation from the pre-registration" in x for x in env["limitations"])
    assert (tmp_path / "f.png").exists()
    assert "/Users/" not in out.read_text()


def test_same_seed_same_results_hash(small_cfg, tmp_path):
    a = run_redteam(small_cfg, seed=42, out_json=tmp_path / "a.json")
    b = run_redteam(small_cfg, seed=42, out_json=tmp_path / "b.json")
    assert results_hash(a) == results_hash(b)


def test_missing_m3_results_is_a_clear_error(small_cfg, tmp_path):
    small_cfg["m3_results"] = str(tmp_path / "nope.json")
    with pytest.raises(FileNotFoundError, match="m3"):
        run_redteam(small_cfg, seed=42)


def test_entry_point(small_cfg, tmp_path):
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(small_cfg))
    out = tmp_path / "e.json"
    r = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m06_redteam.py"),
            "--seed",
            "42",
            "--config",
            str(cfg_path),
            "--out",
            str(out),
            "--no-figure",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert r.returncode == 0, r.stderr
    assert json.loads(out.read_text())["experiment"] == "m6_redteam"
