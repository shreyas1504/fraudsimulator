"""M4 conformal end to end on a small config: envelope, criteria, baselines, determinism, CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from contracts.results import results_hash, validate_envelope
from fraudlab.models.conformal_experiment import load_config, run_conformal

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
            "splits": {"first_seed": 3000, "n": 60},
        }
    )


def test_small_run_writes_a_valid_envelope(small_cfg, tmp_path):
    out = tmp_path / "m4c.json"
    env = run_conformal(small_cfg, seed=42, out_json=out, out_figure=tmp_path / "f.png")
    validate_envelope(env)
    assert env["preregistration"] == "docs/preregistration/m4-conformal.md"
    m = env["metrics"]
    sim = m["datasets"]["value"]["simulator"]
    assert sim["status"] == "ok"
    assert sim["model"] == "logreg"
    for a in ("0.01", "0.05", "0.1"):
        c = sim["alphas"][a]
        assert set(c) >= {"conformal", "naive", "full_set", "drift"}
        assert c["conformal"]["n_splits"] == 60
        assert set(c["drift"]) == {"0.5", "1.0", "2.0"}
    assert set(sim["criteria"]) == {"mean_within_2se", "share_within_binomial", "drift_breaks"}
    assert "time_ordered" in sim
    assert m["datasets"]["value"]["ulb"]["status"] == "skipped"
    assert m["simulator_far_conformal_alpha_0.05"]["n"] == 60
    assert any("exchangeab" in x for x in env["limitations"])
    assert (tmp_path / "f.png").exists()
    assert "/Users/" not in out.read_text()


def test_same_seed_same_results_hash(small_cfg, tmp_path):
    a = run_conformal(small_cfg, seed=42, out_json=tmp_path / "a.json")
    b = run_conformal(small_cfg, seed=42, out_json=tmp_path / "b.json")
    assert results_hash(a) == results_hash(b)


def test_missing_m3_results_is_a_clear_error(small_cfg, tmp_path):
    small_cfg["m3_results"] = str(tmp_path / "nope.json")
    with pytest.raises(FileNotFoundError, match="m3"):
        run_conformal(small_cfg, seed=42)


def test_entry_point(small_cfg, tmp_path):
    import yaml

    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(small_cfg))
    out = tmp_path / "e.json"
    r = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m04_conformal.py"),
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
    assert json.loads(out.read_text())["experiment"] == "m4_conformal"
