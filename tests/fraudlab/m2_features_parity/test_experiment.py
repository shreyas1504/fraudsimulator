"""Results JSON: provenance, determinism and zero mismatches (experiments/m02_parity.py)."""

from __future__ import annotations

from fraudlab.features.parity import load_config, run_parity

from contracts.results import results_hash, validate_envelope


def test_parity_results_envelope_is_valid_and_deterministic(tmp_path):
    cfg = load_config(overrides={"simulator": {"days": 2, "entities": {"n_customers": 300}}})
    a = run_parity(cfg, seed=42, out_json=tmp_path / "p.json")
    b = run_parity(cfg, seed=42, out_json=tmp_path / "p.json")
    validate_envelope(a)
    assert results_hash(a) == results_hash(b)
    m = a["metrics"]
    assert m["mismatches"]["value"] == 0
    assert m["events"]["value"] == m["compared"]["value"] + m["too_late_dropped"]["value"]
    assert a["data_kind"] == "simulated" and a["provenance"]["seed"] == 42
