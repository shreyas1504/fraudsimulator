"""m3-real-data: the M3 leaderboard on ULB and PaySim (amendment A1) as well as the simulator.

The small tests use synthetic CSVs with the real column layouts and a matching pin, so they run in
CI (which has no ULB or PaySim file). Tests that need the real files skip when they are absent.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.data import paysim as ps
from fraudlab.eval import leaderboard as lb

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "data" / "manifest.json"
REAL_CFG = ROOT / "configs" / "lab" / "m3_real.yaml"
SIM_CFG = ROOT / "configs" / "lab" / "m3_leaderboard.yaml"
REAL_RESULTS = ROOT / "results" / "lab" / "m3_leaderboard_real.json"
SIM_RESULTS = ROOT / "results" / "lab" / "m3_leaderboard.json"
ULB = ROOT / "data" / "raw" / "creditcard.csv"
PAYSIM = ROOT / "data" / "raw" / "PS_20174392719_1491204439457_log.csv"

_spec = importlib.util.spec_from_file_location(
    "m3_conftest", ROOT / "tests" / "fraudlab" / "m3_leaderboard" / "conftest.py"
)
_m3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m3)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ------------------------------------------------------------- 1. the PaySim rule of amendment A1


def _y(n=2000, frauds=30, seed=0):
    rng = np.random.default_rng(seed)
    y = np.zeros(n, int)
    y[rng.choice(n, frauds, replace=False)] = 1
    return y


def test_subsample_keeps_every_train_fraud_and_20_legit_per_fraud():
    y = _y()
    tr = np.arange(0, 1200)
    out = ps.subsample_train(tr, y, legit_per_fraud=20, seed=42)
    nf = int(y[tr].sum())
    assert set(tr[y[tr] == 1]) <= set(out)
    assert int((y[out] == 0).sum()) == 20 * nf
    assert set(out) <= set(tr)
    order = {r: i for i, r in enumerate(tr)}
    assert [order[r] for r in out] == sorted(order[r] for r in out)  # original order kept


def test_subsample_is_deterministic_for_the_seed():
    y, tr = _y(), np.arange(0, 1200)
    a = ps.subsample_train(tr, y, 20, 42)
    assert np.array_equal(a, ps.subsample_train(tr, y, 20, 42))
    assert not np.array_equal(a, ps.subsample_train(tr, y, 20, 43))


def test_subsample_keeps_all_rows_when_legit_rows_are_scarce():
    y = _y(n=300, frauds=30)
    tr = np.arange(300)
    out = ps.subsample_train(tr, y, 20, 42)
    assert np.array_equal(out, tr)


def _cfg(tmp_path, ulb, paysim, manifest, **extra):
    base = yaml.safe_load(REAL_CFG.read_text())
    cfg = lb.load_config(
        REAL_CFG,
        overrides={
            "simulator": {
                "overrides": {
                    "days": 4,
                    "entities": {"n_customers": 1500, "n_merchants": 200},
                    "attacks": {
                        "card_testing": {"campaigns": 8},
                        "account_takeover": {"incidents": 8},
                        "device_ring": {"rings": 2},
                        "merchant_collusion": {"merchants": 1},
                    },
                },
                "min_events": 1000,
            },
            "ulb_path": str(ulb),
            "paysim_path": str(paysim),
            "manifest_path": str(manifest),
            "search": {"n_configs": 2},
            "bootstrap": {"n_resamples": 40},
            "rank_stability": {"n_resamples": 20},
            "coverage_check": {"trials": 5, "n": 800, "n_resamples": 100, "population": 50_000},
            "contract_check_rows": 600,
            "train_subsample": {"paysim": {"legit_per_fraud": 3, "seed": 42}},
            **extra,
        },
    )
    assert cfg["task"] == base["task"]
    return cfg


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("real")
    ulb, paysim = d / "creditcard.csv", d / "paysim.csv"
    _m3._ulb_like(3000, 5).to_csv(ulb, index=False)
    _m3._paysim_like(3000, 6).to_csv(paysim, index=False)
    manifest = d / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "datasets": {
                    "ulb": {"file": "data/raw/creditcard.csv", "sha256": _sha(ulb)},
                    "paysim": {"file": "data/raw/paysim.csv", "sha256": _sha(paysim)},
                }
            }
        )
    )
    return d, ulb, paysim, manifest


@pytest.fixture(scope="module")
def run(files):
    d, ulb, paysim, manifest = files
    cfg = _cfg(d, ulb, paysim, manifest)
    env = lb.run_m3(cfg, seed=42, out_json=d / "r.json")
    again = lb.run_m3(cfg, seed=42)
    return env, again, cfg


def test_split_is_made_before_subsampling_and_val_test_are_untouched(run, files):
    env, _, cfg = run
    _, _, paysim, _ = files
    part = env["metrics"]["leaderboard"]["value"]["paysim"]
    ds = lb.paysim_dataset(paysim)
    tr, va, te = lb.time_split(ds.time, cfg["split"])
    assert part["split_rows"] == {"train": len(tr), "validation": len(va), "test": len(te)}
    assert part["train_rows_before_subsample"] == len(tr)
    nf = int(ds.y[tr].sum())
    assert part["train_rows"] == nf + min(3 * nf, len(tr) - nf)
    assert part["trained_on_subsample"] is True
    assert part["train_subsample_rule"] == {"legit_per_fraud": 3, "seed": 42}
    assert part["test_frauds"] == int(ds.y[te].sum())
    for other in ("simulator", "ulb"):
        o = env["metrics"]["leaderboard"]["value"][other]
        assert o["trained_on_subsample"] is False
        assert o["train_rows"] == o["train_rows_before_subsample"] == o["split_rows"]["train"]


# ------------------------------------------------------------------ 2. what each part records


def test_every_part_records_kind_pin_counts_and_winner(run, files):
    env, _, _ = run
    _, ulb, paysim, _ = files
    validate_envelope(env)
    assert env["task"] == "m3-real-data" and env["data_kind"] == "mixed"
    table = env["metrics"]["leaderboard"]["value"]
    assert table["simulator"]["data_kind"] == "simulated" and table["simulator"]["events_hash"]
    for name, f in (("ulb", ulb), ("paysim", paysim)):
        assert table[name]["data_kind"] == "public_third_party"
        assert table[name]["input_file"]["sha256"] == _sha(f)
        assert table[name]["input_file"]["matches_manifest"] is True
        assert not table[name]["input_file"]["path"].startswith("/")
    for name in ("simulator", "ulb", "paysim"):
        assert env["metrics"][f"{name}_winner"]["value"] == table[name]["ranking"][0]["model"]
    assert str(files[0]) not in json.dumps(env)


def test_every_threshold_is_reported_per_dataset(run):
    env, _, _ = run
    crit = env["metrics"]["preregistered_criteria"]["value"]
    assert isinstance(crit["global"]["coverage"]["pass"], bool)
    for name in ("simulator", "ulb", "paysim"):
        c = crit[name]
        assert isinstance(c["contract_pass"], bool)
        for k in ("boost_beats_logreg", "rank_stable", "isolation_forest_last"):
            assert isinstance(c[k]["pass"], bool)


def test_two_runs_give_the_same_results_hash(run):
    env, again, _ = run
    assert results_hash(env) == results_hash(again)


def test_a_file_that_does_not_match_its_pin_is_refused(files, tmp_path):
    d, ulb, paysim, _ = files
    bad = tmp_path / "manifest.json"
    bad.write_text(
        json.dumps({"datasets": {"ulb": {"sha256": "0" * 64}, "paysim": {"sha256": _sha(paysim)}}})
    )
    with pytest.raises(ValueError, match="manifest"):
        lb.load_dataset("ulb", _cfg(d, ulb, paysim, bad), seed=42)
    unpinned = tmp_path / "unpinned.json"
    unpinned.write_text(json.dumps({"datasets": {"ulb": {"sha256": None}}}))
    with pytest.raises(ValueError, match="pin"):
        lb.load_dataset("ulb", _cfg(d, ulb, paysim, unpinned), seed=42)


# ------------------------------------------------------------- 4. missing data skips cleanly


def test_missing_files_skip_with_a_message(tmp_path, files):
    _, _, _, manifest = files
    cfg = _cfg(tmp_path, tmp_path / "no_ulb.csv", tmp_path / "no_paysim.csv", manifest)
    for name in ("ulb", "paysim"):
        ds, msg = lb.load_dataset(name, cfg, seed=42)
        assert ds is None and msg.startswith("skipped:") and "not found" in msg


def test_paysim_loader_and_features(tmp_path, files):
    _, _, paysim, _ = files
    with pytest.raises(FileNotFoundError, match="never redistributed"):
        ps.load_paysim(tmp_path / "absent.csv")
    broken = tmp_path / "broken.csv"
    broken.write_text("step,amount\n1,2.0\n")
    with pytest.raises(ValueError, match="missing columns"):
        ps.load_paysim(broken)
    X, names = ps.paysim_features(ps.load_paysim(paysim))
    assert X.shape == (3000, len(names)) and "isFlaggedFraud" not in names


# ------------------------------------------------------- 3 and 5. config and committed results


def test_real_config_is_the_registered_config_plus_amendment_a1():
    real, sim = yaml.safe_load(REAL_CFG.read_text()), yaml.safe_load(SIM_CFG.read_text())
    assert real["train_subsample"] == {"paysim": {"legit_per_fraud": 20, "seed": 42}}
    assert real["datasets"] == ["simulator", "ulb", "paysim"]
    changed = {"task", "experiment", "train_subsample", "manifest_path"}
    assert {k: v for k, v in real.items() if k not in changed} == {
        k: v for k, v in sim.items() if k not in changed
    }


@pytest.mark.skipif(not (ULB.exists() and PAYSIM.exists()), reason="ULB/PaySim files absent")
def test_committed_real_results():
    env = json.loads(REAL_RESULTS.read_text())
    validate_envelope(env)
    assert env["provenance"]["seed"] == 42 and env["provenance"]["git_dirty"] is False
    pins = json.loads(MANIFEST.read_text())["datasets"]
    table = env["metrics"]["leaderboard"]["value"]
    for name in ("ulb", "paysim"):
        assert table[name]["status"] == "ok"
        assert table[name]["input_file"]["sha256"] == pins[name]["sha256"]
    assert table["paysim"]["trained_on_subsample"] is True
    assert table["paysim"]["train_subsample_rule"] == {"legit_per_fraud": 20, "seed": 42}
    sim = json.loads(SIM_RESULTS.read_text())["metrics"]["leaderboard"]["value"]["simulator"]
    assert {k: table["simulator"][k] for k in sim} == sim  # same simulator part as merged M3
    for name in ("simulator", "ulb", "paysim"):
        assert env["metrics"][f"{name}_winner"]["value"]
