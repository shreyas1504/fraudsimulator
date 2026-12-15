"""m1-real-ulb: the five pre-registered M1 conditions on the real ULB file.

Most tests use a small ULB-shaped CSV with a matching pin, so they run in CI (which has no ULB
file). The test that needs the real file skips when it is absent; it never passes without it.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from contracts.results import data_hash, results_hash, validate_envelope
from fraudlab.data.ulb import make_ulb_standin
from fraudlab.eval import m1

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "data" / "manifest.json"
ULB = ROOT / "data" / "raw" / "creditcard.csv"
ULB_RESULTS = ROOT / "results" / "lab" / "m1_leaky_vs_honest_ulb.json"
SIM_RESULTS = ROOT / "results" / "lab" / "m1_leaky_vs_honest.json"
CRITERIA = {
    "inflation_at_least_0_10",
    "inflation_ci_low_above_0_05",
    "ablation_sums_within_1e_9",
    "no_test_rows_in_fit_and_scaler_on_train",
    "determinism",
}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def fake_ulb(tmp_path_factory):
    d = tmp_path_factory.mktemp("ulb")
    csv = d / "creditcard.csv"
    make_ulb_standin(n_rows=6000, n_fraud=150, seed=7).to_csv(csv, index=False)
    manifest = d / "manifest.json"
    manifest.write_text(json.dumps({"datasets": {"ulb": {"sha256": _sha(csv)}}}))
    return csv, manifest


def _cfg(csv: Path, manifest: Path) -> dict:
    return m1.load_config(
        overrides={
            "ulb_path": str(csv),
            "manifest_path": str(manifest),
            "standin": {"n_rows": 6000, "n_fraud": 150},
            "bootstrap": {"n_resamples": 60},
            "model": {"max_iter": 300},
        }
    )


def test_manifest_pins_ulb():
    pin = json.loads(MANIFEST.read_text())["datasets"]["ulb"]["sha256"]
    assert isinstance(pin, str) and len(pin) == 64, "ULB must be pinned in data/manifest.json"


def test_missing_file_fails_with_a_message_and_cli_exits_nonzero(tmp_path, fake_ulb):
    _, manifest = fake_ulb
    gone = tmp_path / "absent.csv"
    with pytest.raises(FileNotFoundError, match="never redistributed"):
        m1.run_m1(_cfg(gone, manifest), seed=42, data="ulb")
    cfg = tmp_path / "c.yaml"
    cfg.write_text(yaml.safe_dump({"ulb_path": str(gone)}))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m01_leaky_vs_honest.py"),
            "--data",
            "ulb",
            "--config",
            str(cfg),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=300,
    )
    assert proc.returncode == 2 and "not found" in proc.stderr


def test_unpinned_or_changed_file_is_refused(tmp_path, fake_ulb):
    csv, _ = fake_ulb
    wrong = tmp_path / "manifest.json"
    wrong.write_text(json.dumps({"datasets": {"ulb": {"sha256": "0" * 64}}}))
    with pytest.raises(ValueError, match="manifest"):
        m1.run_m1(_cfg(csv, wrong), seed=42, data="ulb")
    unpinned = tmp_path / "unpinned.json"
    unpinned.write_text(json.dumps({"datasets": {"ulb": {"sha256": None}}}))
    with pytest.raises(ValueError, match="pin"):
        m1.run_m1(_cfg(csv, unpinned), seed=42, data="ulb")


@pytest.fixture(scope="module")
def runs(fake_ulb, tmp_path_factory):
    csv, manifest = fake_ulb
    out = tmp_path_factory.mktemp("out")
    cfg = _cfg(csv, manifest)
    real = m1.run_m1(cfg, seed=42, data="ulb", out_json=out / "u.json", out_figure=out / "u.png")
    again = m1.run_m1(cfg, seed=42, data="ulb", out_json=out / "u2.json", out_figure=out / "u.png")
    sim = m1.run_m1(cfg, seed=42, data="standin")
    return real, again, sim, out, csv


def test_ulb_envelope_records_the_pinned_file(runs):
    real, _, _, out, csv = runs
    validate_envelope(real)
    assert real["task"] == "m1-real-ulb"
    assert real["data_kind"] == "public_third_party"  # the contract's kind for real ULB
    files = real["metrics"]["input_files"]["value"]
    assert files == [
        {
            "name": "ulb",
            "path": "data/raw/creditcard.csv",
            "sha256": _sha(csv),
            "matches_manifest": True,
        }
    ]
    assert real["provenance"]["data_hash"] == data_hash([csv])
    assert (out / "u.json").exists() and (out / "u.png").exists()
    assert str(csv.parent) not in json.dumps(real)  # no absolute local paths in results


def test_same_metric_keys_as_the_simulator_run_plus_the_input_pin(runs):
    real, _, sim, _, _ = runs
    assert set(real["metrics"]) == set(sim["metrics"]) | {"input_files"}


def test_all_five_criteria_reported_and_ablation_order_unchanged(runs):
    real, _, sim, _, _ = runs
    crit = real["metrics"]["preregistered_criteria"]["value"]
    assert set(crit) == CRITERIA
    assert all(isinstance(crit[k], bool) for k in CRITERIA - {"determinism"})
    order = [s["fix"] for s in real["metrics"]["ablation"]["value"]]
    assert order == [s["fix"] for s in sim["metrics"]["ablation"]["value"]]
    assert order == [
        s["fix"] for s in json.loads(SIM_RESULTS.read_text())["metrics"]["ablation"]["value"]
    ]


def test_two_runs_give_the_same_results_hash(runs):
    real, again, _, _, _ = runs
    assert results_hash(real) == results_hash(again)


@pytest.mark.skipif(not ULB.exists(), reason="ULB file absent (CI has none): download it by hand")
def test_committed_ulb_results_come_from_the_pinned_real_file():
    env = json.loads(ULB_RESULTS.read_text())
    validate_envelope(env)
    pin = json.loads(MANIFEST.read_text())["datasets"]["ulb"]["sha256"]
    assert env["data_kind"] == "public_third_party" and env["task"] == "m1-real-ulb"
    assert env["metrics"]["input_files"]["value"][0]["sha256"] == pin == _sha(ULB)
    assert env["provenance"]["data_hash"] == data_hash([ULB])
    assert env["provenance"]["seed"] == 42 and env["provenance"]["git_dirty"] is False
    assert env["metrics"]["rows"]["value"] == 284_807 and env["metrics"]["frauds"]["value"] == 492
    sim = json.loads(SIM_RESULTS.read_text())
    assert set(env["metrics"]) == set(sim["metrics"]) | {"input_files"}
    assert set(env["metrics"]["preregistered_criteria"]["value"]) == CRITERIA
