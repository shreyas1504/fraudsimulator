"""Acceptance 6 and 7: provenance, data_kind, determinism, and the figure from JSON only."""

from __future__ import annotations

import json

import pytest

from contracts.results import results_hash, validate_envelope
from fraudlab.data.ulb import COLUMNS, frame_hash, make_ulb_standin
from fraudlab.eval.m1 import load_config, run_m1
from fraudlab.eval.waterfall import plot_waterfall

SMALL = {"standin": {"n_rows": 20_000, "n_fraud": 200}, "bootstrap": {"n_resamples": 100}}


@pytest.fixture(scope="module")
def two_runs(tmp_path_factory):
    d = tmp_path_factory.mktemp("m1")
    cfg = load_config(overrides=SMALL)
    envs = []
    for i in (1, 2):
        # Identical output paths for both runs (the figure path is part of the envelope).
        envs.append(run_m1(cfg, seed=42, out_json=d / "m1.json", out_figure=d / "m1.png"))
        (d / f"run{i}.json").write_text((d / "m1.json").read_text())
    return d, envs


def test_results_json_has_provenance_data_kind_and_headline_keys(two_runs):
    d, (env, _) = two_runs
    validate_envelope(env)
    on_disk = json.loads((d / "run1.json").read_text())
    assert on_disk["data_kind"] == "simulated"
    prov = on_disk["provenance"]
    for key in ("git_sha", "config_hash", "data_hash", "seed"):
        assert prov[key] not in (None, "")
    assert prov["seed"] == 42
    assert on_disk["preregistration"] == "docs/preregistration/m1-leaky-vs-honest.md"
    for key in ("leaky_pr_auc", "honest_pr_auc", "inflation_pr_auc"):
        assert "value" in on_disk["metrics"][key]
    inf = on_disk["metrics"]["inflation_pr_auc"]
    assert inf["ci_low"] <= inf["value"] <= inf["ci_high"]


def test_experiment_is_deterministic_for_a_seed(two_runs):
    _, (a, b) = two_runs
    assert results_hash(a) == results_hash(b)


def test_ablation_in_results_sums_to_inflation(two_runs):
    _, (env, _) = two_runs
    m = env["metrics"]
    total = sum(s["delta"] for s in m["ablation"]["value"])
    assert abs(total - m["inflation_pr_auc"]["value"]) < 1e-9
    assert m["test_rows_in_honest_fit"]["value"] == 0
    assert m["honest_scaler_fit_equals_train"]["value"] is True


def test_standin_has_the_ulb_shape_and_is_deterministic():
    a = make_ulb_standin(n_rows=5000, n_fraud=50, seed=3)
    b = make_ulb_standin(n_rows=5000, n_fraud=50, seed=3)
    assert list(a.columns) == COLUMNS and len(COLUMNS) == 31
    assert int(a["Class"].sum()) == 50
    assert a["Time"].is_monotonic_increasing
    assert frame_hash(a) == frame_hash(b)
    assert frame_hash(a) != frame_hash(make_ulb_standin(n_rows=5000, n_fraud=50, seed=4))


def test_waterfall_is_generated_from_the_results_json_only(two_runs, tmp_path):
    d, (env, _) = two_runs
    # Copy only the JSON somewhere else: no dataset, no model, nothing else is available.
    src = tmp_path / "only.json"
    src.write_text((d / "run1.json").read_text())
    out = tmp_path / "fig.png"
    bars = plot_waterfall(src, out)
    assert out.exists() and out.stat().st_size > 0
    m = env["metrics"]
    assert bars["start"] == m["leaky_pr_auc"]["value"]
    assert bars["end"] == m["honest_pr_auc"]["value"]
    assert bars["deltas"] == [s["delta"] for s in m["ablation"]["value"]]


def test_waterfall_refuses_a_json_without_an_ablation(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"metrics": {"leaky_pr_auc": {"value": 1.0}}}))
    with pytest.raises(ValueError):
        plot_waterfall(p, tmp_path / "x.png")


def test_ulb_mode_without_the_file_fails_clearly(tmp_path):
    cfg = load_config(overrides={**SMALL, "ulb_path": str(tmp_path / "missing.csv")})
    with pytest.raises(FileNotFoundError):
        run_m1(cfg, seed=42, data="ulb", out_json=tmp_path / "u.json")
