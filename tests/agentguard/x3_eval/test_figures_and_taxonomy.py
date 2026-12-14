"""Figures are pure functions of the results JSON; the taxonomy restates the contracts."""

from __future__ import annotations

import json

from agentguard.bench import figures
from agentguard.bench.taxonomy import EXPECTED_LAYER, LAYERS, table, tags
from contracts.events import ATTACK_TAXONOMY, ATTACK_TYPES


def _eval_json(path):
    per = {t: {"value": i / 10} for i, t in enumerate(ATTACK_TYPES)}
    abl = {"full": {"per_attack": per}, "L1": {"per_attack": per}}
    path.write_text(json.dumps({"metrics": {"ablation": {"value": abl}}}))
    return path


def _adaptive_json(path):
    curve = {t: {"10": 0.0, "50": 0.1, "250": 0.2, "1000": 0.3} for t in ATTACK_TYPES}
    m = {
        "evasion_before": {"value": curve},
        "evasion_after": {"value": curve},
        "budgets": {"value": [10, 50, 250, 1000]},
    }
    path.write_text(json.dumps({"metrics": m}))
    return path


def test_figures_are_deterministic_svg_drawn_from_json(tmp_path):
    ev, ad = _eval_json(tmp_path / "e.json"), _adaptive_json(tmp_path / "a.json")
    h1, c1 = tmp_path / "h1.svg", tmp_path / "c1.svg"
    h2, c2 = tmp_path / "h2.svg", tmp_path / "c2.svg"
    assert figures.render(ev, ad, h1, c1) == [h1, c1]
    figures.render(ev, ad, h2, c2)
    assert h1.read_bytes() == h2.read_bytes() and c1.read_bytes() == c2.read_bytes()
    svg = h1.read_text()
    assert svg.startswith("<svg") and all(t in svg for t in ATTACK_TYPES)
    assert "0.60" in svg and "macro" in svg
    assert c1.read_text().count("<polyline") == 2 * len(ATTACK_TYPES)
    assert figures.render(ev, tmp_path / "missing.json", h1, c1) == [h1]


def test_figures_cli(tmp_path, monkeypatch, capsys):
    ev, ad = _eval_json(tmp_path / "e.json"), _adaptive_json(tmp_path / "a.json")
    monkeypatch.setattr(figures, "HEATMAP", tmp_path / "h.svg")
    monkeypatch.setattr(figures, "EVASION", tmp_path / "c.svg")
    assert figures.main(["--eval", str(ev), "--adaptive", str(ad)]) == 0
    assert "figures: wrote" in capsys.readouterr().out
    assert (tmp_path / "h.svg").exists() and (tmp_path / "c.svg").exists()


def test_colour_ramp_is_monotone_and_clipped():
    assert figures._blue(-1) == figures._blue(0) == "#f7fbff"
    assert figures._blue(2) == figures._blue(1) == "#08306b"


def test_taxonomy_restates_contracts_and_the_hypothesis():
    assert set(EXPECTED_LAYER.values()) <= set(LAYERS)
    rows = table()
    assert [r["attack_type"] for r in rows] == list(ATTACK_TYPES)
    for t in ATTACK_TYPES:
        assert tags(t) == {k: list(v) for k, v in ATTACK_TAXONOMY[t].items()}
