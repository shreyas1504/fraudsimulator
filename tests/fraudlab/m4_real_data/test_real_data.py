"""m4-real-data: M4 decision policy and conformal on ULB and PaySim with each dataset's M3 winner.

The small tests build synthetic CSVs with the real column layouts and a matching pin, run the
real-data M3 leaderboard on them, then M4 on its output, so they run in CI (which has no ULB or
PaySim file). Tests that need the real files or committed results skip when they are absent.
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
from fraudlab.decision import m4
from fraudlab.eval import leaderboard as lb
from fraudlab.models import conformal_experiment as cx

ROOT = Path(__file__).resolve().parents[3]
REAL_CFG = ROOT / "configs" / "lab" / "m4_real.yaml"
DEC_CFG = ROOT / "configs" / "lab" / "m4_decision.yaml"
CONF_CFG = ROOT / "configs" / "lab" / "m4_conformal.yaml"
DEC_REAL = ROOT / "results" / "lab" / "m4_decision_real.json"
CONF_REAL = ROOT / "results" / "lab" / "m4_conformal_real.json"
M3_REAL = ROOT / "results" / "lab" / "m3_leaderboard_real.json"

_spec = importlib.util.spec_from_file_location(
    "m3_real_helpers", ROOT / "tests" / "fraudlab" / "m3_real_data" / "test_real_data.py"
)
_m3r = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m3r)

SHARED = {"task", "m3_results", "datasets", "manifest_path", "experiment"}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _small(cfg: dict, m3_path: Path, ulb: Path, paysim: Path, manifest: Path) -> dict:
    """Test-size overrides on top of the real config (data paths, M3 file, small resamples)."""
    return m4._merge(
        cfg,
        {
            "m3_results": str(m3_path),
            "ulb_path": str(ulb),
            "paysim_path": str(paysim),
            "manifest_path": str(manifest),
            "bootstrap": {"n_resamples": 40},
            "splits": {"n": 40},
        },
    )


@pytest.fixture(scope="module")
def m3_run(tmp_path_factory):
    """The real-data M3 leaderboard on synthetic ULB/PaySim files (PaySim trained on a subsample)."""
    d = tmp_path_factory.mktemp("m4real")
    ulb, paysim = d / "creditcard.csv", d / "paysim.csv"
    _m3r._m3._ulb_like(3000, 5).to_csv(ulb, index=False)
    _m3r._m3._paysim_like(3000, 6).to_csv(paysim, index=False)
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
    cfg = _m3r._cfg(d, ulb, paysim, manifest, datasets=["ulb", "paysim"])
    m3_path = d / "m3_real.json"
    lb.run_m3(cfg, seed=42, out_json=m3_path)
    return d, m3_path, ulb, paysim, manifest


@pytest.fixture(scope="module")
def runs(m3_run):
    d, m3_path, ulb, paysim, manifest = m3_run
    dcfg = _small(m4.load_config(REAL_CFG), m3_path, ulb, paysim, manifest)
    ccfg = _small(cx.load_config(REAL_CFG), m3_path, ulb, paysim, manifest)
    dec = m4.run_m4(dcfg, seed=42, out_json=d / "dec.json")
    conf = cx.run_conformal(ccfg, seed=42, out_json=d / "conf.json")
    return dec, conf, dcfg, ccfg


# ------------------------------------------------------------------ the config adds no new values


def test_real_config_is_each_registered_config_with_only_the_data_changed():
    raw = yaml.safe_load(REAL_CFG.read_text())
    for loader, registered, section in (
        (m4.load_config, DEC_CFG, "decision"),
        (cx.load_config, CONF_CFG, "conformal"),
    ):
        cfg = loader(REAL_CFG)
        reg = yaml.safe_load(registered.read_text())
        assert cfg["task"] == "m4-real-data"
        assert cfg["experiment"] == raw[section]["experiment"]
        assert cfg["datasets"] == ["ulb", "paysim"]
        assert cfg["m3_results"] == "results/lab/m3_leaderboard_real.json"
        assert cfg["manifest_path"] == "data/manifest.json"
        for k, v in reg.items():
            if k not in SHARED:
                assert cfg[k] == v, k
        assert "train_subsample" not in cfg  # the A1 rule is read from the M3 results file


def test_figure_goes_next_to_its_results_file_and_never_over_the_simulator_figure():
    from experiments.m04_conformal import figure_for as conf_fig
    from experiments.m04_decision import figure_for as dec_fig

    figs = ROOT / "results" / "lab" / "figures"
    assert dec_fig(DEC_REAL) == figs / "m4_decision_real.png"
    assert conf_fig(CONF_REAL) == figs / "m4_conformal_real.png"
    assert dec_fig(ROOT / "results" / "lab" / "m4_decision.json") == figs / "m4_decision.png"
    assert conf_fig(ROOT / "results" / "lab" / "m4_conformal.json") == figs / "m4_conformal.png"


# ------------------------------------------- 1. kind, pin and the M3 winner per dataset, both files


def test_every_part_records_kind_pin_and_the_m3_winner(runs, m3_run):
    dec, conf, _, _ = runs
    _, m3_path, ulb, paysim, _ = m3_run
    m3 = json.loads(m3_path.read_text())["metrics"]["leaderboard"]["value"]
    shas = {"ulb": _sha(ulb), "paysim": _sha(paysim)}
    for env in (dec, conf):
        validate_envelope(env)
        assert env["data_kind"] == "public_third_party"
        table = env["metrics"]["datasets"]["value"]
        assert set(table) == {"ulb", "paysim"}
        for name in ("ulb", "paysim"):
            part = table[name]
            assert part["status"] == "ok"
            assert part["data_kind"] == "public_third_party"
            assert part["input_file"]["sha256"] == shas[name]
            assert part["input_file"]["matches_manifest"] is True
            assert part["model"] == m3[name]["ranking"][0]["model"]
            assert part["model_config"] == m3[name]["ranking"][0]["config"]
            assert part["model_source"] == str(m3_path)


def test_paysim_is_refitted_on_m3s_subsample_so_the_validation_score_matches_m3(runs, m3_run):
    dec, conf, _, _ = runs
    m3 = json.loads(m3_run[1].read_text())["metrics"]["leaderboard"]["value"]
    assert m3["paysim"]["trained_on_subsample"] is True
    for env in (dec, conf):
        table = env["metrics"]["datasets"]["value"]
        assert table["paysim"]["train_rows"] == m3["paysim"]["train_rows"]
        assert table["paysim"]["train_subsample_rule"] == m3["paysim"]["train_subsample_rule"]
        assert table["ulb"]["train_rows"] == m3["ulb"]["train_rows"]
        assert table["ulb"]["train_subsample_rule"] is None
        for name in ("ulb", "paysim"):
            assert table[name]["val_pr_auc_matches_m3"] is True, name


# --------------------------------------------- 2. every registered threshold, met or missed per set


def test_every_registered_threshold_is_reported_per_dataset(runs):
    dec, conf, _, ccfg = runs
    crit = dec["metrics"]["preregistered_criteria"]["value"]
    for name in ("ulb", "paysim"):
        c = crit[name]
        assert set(c) == {
            "reliability_error_le_0_02",
            "never_worse_on_validation",
            "saving_positive_ci",
            "property_tests",
            "sensitivity_all_cells_reported",
        }
        assert isinstance(c["reliability_error_le_0_02"]["pass"], bool)
        assert isinstance(c["saving_positive_ci"]["pass"], bool)
        assert isinstance(c["never_worse_on_validation"], bool)
    crit = conf["metrics"]["preregistered_criteria"]["value"]
    alphas = {str(float(a)) for a in ccfg["alphas"]}
    for name in ("ulb", "paysim"):
        c = crit[name]
        assert set(c["mean_within_2se"]) == alphas
        assert set(c["share_within_binomial"]) == alphas
        assert isinstance(c["drift_breaks"]["pass"], bool)


def test_two_runs_give_the_same_results_hashes(runs):
    dec, conf, dcfg, ccfg = runs
    assert results_hash(m4.run_m4(dcfg, seed=42)) == results_hash(dec)
    assert results_hash(cx.run_conformal(ccfg, seed=42)) == results_hash(conf)


# ------------------------------- 3. an unpinned file is skipped; the simulator results stay as they are


def test_a_dataset_without_a_pinned_file_is_skipped_with_a_message(runs, m3_run, tmp_path):
    _, _, dcfg, ccfg = runs
    manifest = json.loads(Path(dcfg["manifest_path"]).read_text())
    manifest["datasets"]["paysim"]["sha256"] = None
    unpinned = tmp_path / "manifest.json"
    unpinned.write_text(json.dumps(manifest))
    for run, cfg in ((m4.run_m4, dcfg), (cx.run_conformal, ccfg)):
        env = run(m4._merge(cfg, {"manifest_path": str(unpinned)}), seed=42)
        table = env["metrics"]["datasets"]["value"]
        assert table["ulb"]["status"] == "ok"
        assert table["paysim"]["status"] == "skipped"
        assert "not pinned" in table["paysim"]["message"]
        assert any("paysim was not run" in x for x in env["limitations"])


def test_a_file_that_does_not_match_its_pin_is_refused(runs, tmp_path):
    _, _, dcfg, _ = runs
    manifest = json.loads(Path(dcfg["manifest_path"]).read_text())
    manifest["datasets"]["ulb"]["sha256"] = "0" * 64
    bad = tmp_path / "manifest.json"
    bad.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="does not match"):
        m4.run_m4(m4._merge(dcfg, {"manifest_path": str(bad)}), seed=42)


def test_the_real_run_writes_only_its_own_files(runs, m3_run):
    d = m3_run[0]
    written = {p.name for p in d.iterdir() if p.suffix == ".json"}
    assert {"dec.json", "conf.json"} <= written
    assert "m4_decision.json" not in written and "m4_conformal.json" not in written


# ------------------------------------------------------------- memory-bounded bootstrap, same numbers


def test_blocked_bootstrap_gives_the_same_intervals_as_the_full_count_matrix():
    rng = np.random.default_rng(0)
    rows = [rng.normal(size=500), rng.exponential(size=500), rng.integers(0, 3, 500) * 1.0]
    b, alpha = 64, 0.05
    full = m4._boot(np.random.default_rng(7), 500, b).astype(float)
    expected = [m4._ci_per10k(r, full, alpha) for r in rows]
    # One block (whenever the matrix fits, as for the simulator and ULB) is the original computation.
    assert m4._boot_cis(np.random.default_rng(7), rows, b, alpha) == expected
    assert m4._boot_cis(np.random.default_rng(7), rows, b, alpha, block=b) == expected
    for block in (1, 5, 63):  # blocks draw the same resamples; sums may differ in the last bit
        got = m4._boot_cis(np.random.default_rng(7), rows, b, alpha, block=block)
        np.testing.assert_allclose(np.array(got), np.array(expected), rtol=1e-12, atol=1e-9)


# ------------------------------------------- "never worse" compares totals up to their own rounding


def test_never_worse_allows_only_the_rounding_of_large_cost_totals():
    from fraudlab.decision.costs import action_costs
    from fraudlab.decision.m4 import load_costs, not_worse

    cost = load_costs(ROOT / "configs" / "lab" / "costs.yaml")
    y = np.array([0, 1, 0, 1])
    small = action_costs(y, np.array([10.0, 20.0, 30.0, 40.0]), cost)
    big = action_costs(y, np.array([1e9, 5e9, 2e9, 8e9]), cost)
    # PaySim's validation run: both policies cost exactly 0; the single-threshold sum came out
    # as -3.6e-7 after summing amounts near 1e10.
    assert not_worse(0.0, -3.5762786865234375e-07, big)
    assert not not_worse(0.0, -3.5762786865234375e-07, small)
    assert not_worse(5.0, 5.0, small) and not not_worse(5.01, 5.0, small)
    assert not not_worse(1.0, 0.0, big)  # a real difference is still a miss


# --------------------------------------------------------------------------- the committed results


@pytest.mark.skipif(
    not (DEC_REAL.exists() and CONF_REAL.exists() and M3_REAL.exists()),
    reason="real-data results not produced yet",
)
def test_committed_real_results():
    m3 = json.loads(M3_REAL.read_text())["metrics"]["leaderboard"]["value"]
    for path in (DEC_REAL, CONF_REAL):
        env = json.loads(path.read_text())
        validate_envelope(env)
        assert env["task"] == "m4-real-data"
        assert env["data_kind"] == "public_third_party"
        table = env["metrics"]["datasets"]["value"]
        for name in ("ulb", "paysim"):
            part = table[name]
            assert part["status"] == "ok", part.get("message")
            assert part["model"] == m3[name]["ranking"][0]["model"]
            assert part["val_pr_auc_matches_m3"] is True
            assert part["input_file"]["sha256"] == m3[name]["input_file"]["sha256"]
