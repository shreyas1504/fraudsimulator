"""M6 memos end to end on a small config: frozen sets, envelope, baselines, determinism, CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.explain.experiment import load_config, run_memos
from fraudlab.explain.memo_sets import generate_sets

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def small_cfg(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("m6memos")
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
    (tmp / "m3.json").write_text(json.dumps(m3))
    cfg = load_config(
        overrides={
            "m3_results": str(tmp / "m3.json"),
            "sets_dir": str(tmp / "sets"),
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
            "sets": {"n_planted": 50, "n_grounded": 80, "n_embellished": 80},
        }
    )
    generate_sets(cfg, seed=42)
    return cfg


def test_sets_are_frozen_with_a_manifest(small_cfg):
    d = Path(small_cfg["sets_dir"])
    man = json.loads((d / "manifest.json").read_text())
    assert set(man["files"]) == {"planted.jsonl", "grounded.jsonl", "embellished.jsonl"}
    planted = [json.loads(x) for x in (d / "planted.jsonl").read_text().splitlines()]
    assert len(planted) == 50
    cats = {r["category"] for r in planted}
    assert cats == {
        "wrong_number",
        "wrong_feature_name",
        "wrong_direction",
        "feature_not_in_packet",
        "wrong_transaction_id",
    }
    emb = [json.loads(x) for x in (d / "embellished.jsonl").read_text().splitlines()]
    assert 0.1 < sum(r["ungrounded"] for r in emb) / len(emb) < 0.5


def test_small_run_writes_a_valid_envelope(small_cfg, tmp_path):
    out = tmp_path / "m.json"
    env = run_memos(small_cfg, seed=42, out_json=out)
    validate_envelope(env)
    assert env["preregistration"] == "docs/preregistration/m6-memos.md"
    m = env["metrics"]
    assert m["planted_catch_rate"]["n"] == 50
    assert (
        m["planted_catch_rate"]["ci_low"]
        <= m["planted_catch_rate"]["value"]
        <= m["planted_catch_rate"]["ci_high"]
    )
    assert m["grounded_false_flag_rate"]["n"] == 80
    base = m["baselines"]["value"]
    assert base["no_verifier"]["planted_catch_rate"] == 0.0
    assert set(base) == {"no_verifier", "exact_string"}
    emb = m["embellishing_writer"]["value"]
    assert emb["after"]["value"] <= emb["before"]["value"]
    assert set(m["preregistered_criteria"]["value"]) == {
        "planted_catch_rate",
        "grounded_false_flag_rate",
        "ungrounded_after_verifier",
        "no_key_no_network",
    }
    assert "/Users/" not in out.read_text()


def test_same_seed_same_results_hash(small_cfg, tmp_path):
    a = run_memos(small_cfg, seed=42, out_json=tmp_path / "a.json")
    b = run_memos(small_cfg, seed=42, out_json=tmp_path / "b.json")
    assert results_hash(a) == results_hash(b)


def test_tampered_sets_are_refused(small_cfg, tmp_path):
    import shutil

    d = tmp_path / "sets"
    shutil.copytree(small_cfg["sets_dir"], d)
    with (d / "planted.jsonl").open("a") as fh:
        fh.write("\n")
    cfg = dict(small_cfg, sets_dir=str(d))
    with pytest.raises(ValueError, match="frozen"):
        run_memos(cfg, seed=42)


def test_entry_point(small_cfg, tmp_path):
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(small_cfg))
    out = tmp_path / "e.json"
    r = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m06_memos.py"),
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
    )
    assert r.returncode == 0, r.stderr
    assert json.loads(out.read_text())["experiment"] == "m6_memos"
