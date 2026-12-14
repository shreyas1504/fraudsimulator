"""Acceptance 3: the rank table covers all three datasets; ULB and PaySim skip cleanly when absent."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from contracts.results import results_hash, validate_envelope
from fraudlab.eval.leaderboard import (
    DATASETS,
    load_dataset,
    plot_leaderboard,
    run_m3,
    simulator_dataset,
    time_split,
)
from fraudlab.models.zoo import MODEL_NAMES

ROOT = Path(__file__).resolve().parents[3]


def test_time_split_is_ordered_and_disjoint():
    t = np.random.default_rng(0).permutation(1000).astype(float)
    tr, va, te = time_split(t, (0.6, 0.2, 0.2))
    assert (len(tr), len(va), len(te)) == (600, 200, 200)
    assert t[tr].max() < t[va].min() and t[va].max() < t[te].min()
    assert len(np.intersect1d(tr, te)) == 0
    with pytest.raises(ValueError):
        time_split(t, (0.5, 0.2, 0.2))


def test_simulator_features_are_point_in_time_and_label_free(small_cfg):
    ds = simulator_dataset(small_cfg["simulator"], seed=42)
    assert ds.name == "simulator" and ds.data_kind == "simulated"
    assert ds.X.shape == (len(ds.y), len(ds.feature_names))
    assert np.isfinite(ds.X).all()
    banned = {"is_fraud", "scenario", "event_id", "customer_id", "card_id"}
    assert not banned & set(ds.feature_names)
    assert {"card_tx_count_1h", "amount_vs_card_median_30d", "log_amount"} <= set(ds.feature_names)
    assert np.all(np.diff(ds.time) >= 0)
    assert 0 < ds.y.mean() < 0.2
    assert ds.events_hash and len(ds.events_hash) == 64


def test_simulator_below_the_preregistered_size_is_refused(small_cfg):
    with pytest.raises(ValueError, match="events"):
        simulator_dataset({**small_cfg["simulator"], "min_events": 10**9}, seed=42)


def test_absent_public_datasets_skip_with_a_message(small_cfg):
    for name in ("ulb", "paysim"):
        ds, msg = load_dataset(name, small_cfg, seed=42)
        assert ds is None
        assert "not found" in msg and "download_data.py" in msg


@pytest.fixture
def small_run(small_cfg, tmp_path):
    out = tmp_path / "m3.json"
    fig = tmp_path / "m3.png"
    env = run_m3(small_cfg, seed=42, out_json=out, out_figure=fig)
    return env, out, fig


def test_rank_table_for_all_three_datasets_with_skips(small_run):
    env, out, fig = small_run
    validate_envelope(env)
    assert env["data_kind"] == "simulated"
    table = env["metrics"]["leaderboard"]["value"]
    assert set(table) == set(DATASETS)
    assert table["ulb"]["status"] == "skipped" and "not found" in table["ulb"]["message"]
    assert table["paysim"]["status"] == "skipped"
    sim = table["simulator"]
    assert sim["status"] == "ok"
    assert [r["model"] for r in sim["ranking"]] and {r["model"] for r in sim["ranking"]} == set(
        MODEL_NAMES
    )
    assert [r["rank"] for r in sim["ranking"]] == [1, 2, 3, 4, 5]
    pr = [r["pr_auc"]["value"] for r in sim["ranking"]]
    assert pr == sorted(pr, reverse=True)
    for r in sim["ranking"]:
        for key in ("pr_auc", "recall_at_1pct_fpr", "cost_per_10k"):
            m = r[key]
            assert m["ci_low"] <= m["value"] <= m["ci_high"] or np.isclose(m["ci_low"], m["value"])
        assert len(r["search"]) == 2
        assert r["contract_ok"] is True
    assert len(sim["pairwise"]) == 10
    assert all(0 <= p["p_holm"] <= 1 and p["p_holm"] >= p["p_raw"] for p in sim["pairwise"])
    assert -1 <= sim["rank_stability"]["mean_tau"] <= 1
    assert 0 <= sim["prior_floor_pr_auc"] < 0.5
    crit = env["metrics"]["preregistered_criteria"]["value"]
    assert set(crit["simulator"]) == {
        "contract_pass",
        "boost_beats_logreg",
        "rank_stable",
        "isolation_forest_last",
    }
    assert "coverage" in crit["global"] and "holm_hand_example" in crit["global"]
    assert crit["global"]["holm_hand_example"] is True
    assert (
        env["metrics"]["simulator_xgboost_pr_auc"]["ci_low"]
        <= env["metrics"]["simulator_xgboost_pr_auc"]["value"]
    )
    assert json.loads(out.read_text()) == env
    assert fig.exists() and fig.stat().st_size > 1000


def test_same_seed_gives_identical_results_hash(small_cfg, small_run, tmp_path):
    env, _, fig = small_run
    # same figure path: the artifact list is part of the hashed envelope
    again = run_m3(small_cfg, seed=42, out_json=tmp_path / "again.json", out_figure=fig)
    assert results_hash(again) == results_hash(env)


def test_figure_is_drawn_from_the_results_file_only(small_run, tmp_path):
    _, out, _ = small_run
    plotted = plot_leaderboard(out, tmp_path / "re.png")
    env = json.loads(out.read_text())
    sim = env["metrics"]["leaderboard"]["value"]["simulator"]
    assert plotted["simulator"] == [(r["model"], r["pr_auc"]["value"]) for r in sim["ranking"]]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"metrics": {}}))
    with pytest.raises(ValueError):
        plot_leaderboard(bad, tmp_path / "x.png")


def test_public_datasets_run_when_present(small_cfg, real_like_files, tmp_path):
    ulb, paysim = real_like_files
    cfg = {**small_cfg, "ulb_path": str(ulb), "paysim_path": str(paysim)}
    env = run_m3(cfg, seed=42, out_json=tmp_path / "m3.json", out_figure=None)
    table = env["metrics"]["leaderboard"]["value"]
    assert table["ulb"]["status"] == "ok" and table["paysim"]["status"] == "ok"
    assert table["ulb"]["data_kind"] == "public_third_party"
    assert env["data_kind"] == "mixed"
    assert "isFlaggedFraud" not in table["paysim"]["feature_names"]
    assert env["metrics"]["paysim_lightgbm_pr_auc"]["n"] > 0


def test_paysim_loader_rejects_wrong_columns(tmp_path):
    from fraudlab.data.paysim import load_paysim

    p = tmp_path / "x.csv"
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="missing columns"):
        load_paysim(p)


def test_experiment_entry_point_writes_results(small_cfg, tmp_path):
    cfg_path = tmp_path / "m3.yaml"
    cfg_path.write_text(yaml.safe_dump(small_cfg))
    out = tmp_path / "out.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "experiments" / "m03_leaderboard.py"),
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
        timeout=600,
    )
    assert proc.returncode == 0, proc.stderr
    assert "simulator" in proc.stdout and "ulb: skipped" in proc.stdout
    validate_envelope(json.loads(out.read_text()))
