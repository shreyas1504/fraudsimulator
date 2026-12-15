"""m5-queue-rerun: the validity check of amendment A1 (docs/preregistration/m5-queue.md)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest

from contracts.results import validate_envelope
from fraudlab.queue import experiment as ex

ROOT = Path(__file__).resolve().parents[3]
PREREG = ROOT / "docs" / "preregistration" / "m5-queue.md"
RESULTS = ROOT / "results" / "lab" / "m5_queue.json"

A1 = {
    "amendment": "A1",
    "rho": [0.5, 0.8, 0.95],
    "c": 10,
    "mu": 4.0,
    "n_arrivals": 2_000_000,
    "warmup": 10_000,
    "runs": 5,
    "seeds": [4000, 4001, 4002, 4003, 4004],
    "tolerance": 0.05,
}


@pytest.fixture
def small_cfg():
    return ex.load_config(
        overrides={
            "seeds": {"first": 2000, "count": 2},
            "days": 3,
            "simulator": {"overrides": {"days": 4, "entities": {"n_customers": 1500}}},
            "utilisation": [0.5, 1.5],
            "staffing": {"analysts": [4, 10]},
            "validity": {"n_arrivals": 50_000, "warmup": 2_000},
            "registered_check": {"n_arrivals": 20_000},
            "bootstrap": {"n_resamples": 50},
            "workers": 1,
        }
    )


def _fake_mmc(errors_by_rho):
    """An mmc_check stand-in whose signed relative errors are given per rho, run by run."""
    calls = []

    def fake(rho, mu, c, n_arrivals, warmup, seed):
        calls.append((rho, mu, c, n_arrivals, warmup, seed))
        errs = errors_by_rho.get(rho, [0.0] * 100)
        k = sum(1 for x in calls if x[0] == rho) - 1
        e = errs[k % len(errs)]
        return {
            "rho": rho,
            "simulated_wait_hours": 1.0 + e,
            "erlang_c_wait_hours": 1.0,
            "rel_error": abs(e),
        }

    return fake, calls


# -------------------------------------------------------------- 1. the config pins amendment A1


def test_config_pins_amendment_a1_exactly():
    v = ex.load_config()["validity"]
    for key, want in A1.items():
        assert v[key] == want, f"validity.{key} must stay {want!r} (amendment A1)"


def test_config_matches_the_amendment_text():
    text = PREREG.read_text()
    a1 = text[text.index("### A1") :]
    assert "5 independent runs of 2,000,000 arrivals" in a1
    assert "10,000 arrivals of warm-up" in a1
    assert "validity seeds 4000 to 4004" in a1
    assert "within +/-5%" in a1
    assert re.search(r"utilisation 0\.5, 0\.8 and 0\.95; c = 10, mu = 4", a1)


def test_check_uses_exactly_the_configured_runs_seeds_and_sizes(monkeypatch):
    fake, calls = _fake_mmc({})
    monkeypatch.setattr(ex, "mmc_check", fake)
    out = ex.amended_validity(ex.load_config()["validity"])
    assert [(c[0], c[5]) for c in calls] == [(rho, s) for rho in A1["rho"] for s in A1["seeds"]]
    assert {(c[1], c[2], c[3], c[4]) for c in calls} == {(4.0, 10, 2_000_000, 10_000)}
    assert out["amendment"] == "A1" and out["all_pass"] is True


def test_seed_list_must_match_the_run_count():
    v = {**ex.load_config()["validity"], "runs": 4}
    with pytest.raises(ValueError, match="seeds"):
        ex.amended_validity(v)


# ------------------------------------------------------------------- the pass rule of amendment A1


def test_pass_rule_is_on_the_mean_of_signed_errors(monkeypatch):
    # one run beyond 5% but a mean inside it passes; a mean beyond it fails
    fake, _ = _fake_mmc({0.5: [0.09, -0.02, 0.0, -0.01, -0.01], 0.8: [0.06] * 5})
    monkeypatch.setattr(ex, "mmc_check", fake)
    out = ex.amended_validity({**ex.load_config()["validity"], "rho": [0.5, 0.8]})
    by = {r["rho"]: r for r in out["settings"]}
    assert by[0.5]["mean_signed_rel_error"] == pytest.approx(0.01)
    assert by[0.5]["pass"] is True
    assert by[0.8]["pass"] is False
    assert out["all_pass"] is False


def test_errors_are_signed_so_opposite_biases_cancel_and_negative_bias_fails(monkeypatch):
    fake, _ = _fake_mmc({0.5: [0.04, -0.04] * 3, 0.95: [-0.07] * 5})
    monkeypatch.setattr(ex, "mmc_check", fake)
    out = ex.amended_validity({**ex.load_config()["validity"], "rho": [0.5, 0.95]})
    by = {r["rho"]: r for r in out["settings"]}
    assert by[0.5]["signed_rel_errors"] == pytest.approx([0.04, -0.04, 0.04, -0.04, 0.04])
    assert by[0.95]["mean_signed_rel_error"] == pytest.approx(-0.07)
    assert by[0.95]["pass"] is False


# -------------------------------------------------- 2. what the results file records per run


def test_results_record_every_run_mean_standard_error_and_amendment(small_cfg, tmp_path):
    env = ex.run_queue(small_cfg, seed=42, out_json=tmp_path / "q.json")
    validate_envelope(env)
    val = env["metrics"]["validity"]["value"]
    assert val["amendment"] == "A1"
    assert len(val["settings"]) == 3
    for row in val["settings"]:
        errs = np.array(row["signed_rel_errors"])
        assert len(errs) == 5 and row["seeds"] == A1["seeds"]
        assert row["mean_signed_rel_error"] == pytest.approx(errs.mean())
        assert row["standard_error"] == pytest.approx(errs.std(ddof=1) / np.sqrt(5))
        assert row["pass"] == bool(abs(errs.mean()) <= 0.05)
    reg = val["registered_check_superseded"]
    assert len(reg["checks"]) == 3 and "superseded" in reg["status"]
    crit = env["metrics"]["preregistered_criteria"]["value"]["validity"]
    assert crit["amendment"] == "A1" and crit["all_pass"] == val["all_pass"]


# ------------------------------- 3. policy seeds and criteria 2-4 unchanged; withholding rule


def test_policy_seeds_and_thresholds_are_unchanged():
    cfg = ex.load_config()
    assert cfg["seeds"] == {"first": 2000, "count": 100}
    assert cfg["thresholds"] == {"overload_min_gain": 0.10, "ample_max_abs_diff": 0.02}
    assert cfg["utilisation"] == [0.5, 0.7, 1.0, 1.2, 1.5]


@pytest.mark.parametrize("amended_ok", [True, False])
def test_withholding_follows_the_amended_check_only(small_cfg, tmp_path, monkeypatch, amended_ok):
    # the superseded registered check always fails here (tolerance 0); only A1 decides
    cfg = {**small_cfg, "registered_check": {"n_arrivals": 20_000, "tolerance": 0.0}}
    err = 0.01 if amended_ok else 0.2
    real = ex.mmc_check

    def fake(rho, mu, c, n_arrivals, warmup, seed):
        if n_arrivals == cfg["validity"]["n_arrivals"]:
            return {
                "rho": rho,
                "simulated_wait_hours": 1 + err,
                "erlang_c_wait_hours": 1.0,
                "rel_error": err,
            }
        return real(rho, mu, c, n_arrivals, warmup, seed)

    monkeypatch.setattr(ex, "mmc_check", fake)
    env = ex.run_queue(cfg, seed=42, out_json=tmp_path / "w.json")
    m = env["metrics"]
    assert m["validity"]["value"]["registered_check_superseded"]["all_pass"] is False
    assert m["policy_results_withheld"]["value"] is (not amended_ok)
    crit = m["preregistered_criteria"]["value"]
    if amended_ok:
        assert "status" not in m["utilisation"]["value"]
        assert "pass" in crit["overload_gain"] and "pass" in crit["ample_capacity_equal"]
    else:
        assert m["utilisation"]["value"] == {"status": "withheld"}
        assert "withheld" in crit["overload_gain"]["status"]


# ------------------------------------------------ 4. the committed rerun and the earlier run


def test_committed_results_are_the_amended_rerun():
    env = json.loads(RESULTS.read_text())
    validate_envelope(env)
    val = env["metrics"]["validity"]["value"]
    assert val["amendment"] == "A1"
    assert [r["seeds"] for r in val["settings"]] == [A1["seeds"]] * 3
    assert env["provenance"]["seed"] == 42
    # the superseded registered check is the official failed run quoted in amendment A1
    reg = [round(r["rel_error"], 3) for r in val["registered_check_superseded"]["checks"]]
    assert reg == [0.112, 0.038, 0.078]


def test_earlier_failed_official_run_stays_in_git_history():
    try:
        log = subprocess.run(
            ["git", "log", "--format=%H", "--", "results/lab/m5_queue.json"],
            capture_output=True,
            text=True,
            cwd=ROOT,
            check=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("no git history available")
    old = []
    for sha in log:
        blob = subprocess.run(
            ["git", "show", f"{sha}:results/lab/m5_queue.json"],
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        if blob.returncode == 0:
            v = json.loads(blob.stdout)["metrics"]["validity"]["value"]
            if "amendment" not in v:
                old.append(v)
    if not old:
        pytest.skip("shallow clone: the earlier run is not in this history")
    assert old[0]["all_pass"] is False
    assert [round(r["rel_error"], 3) for r in old[0]["checks"]] == [0.112, 0.038, 0.078]
