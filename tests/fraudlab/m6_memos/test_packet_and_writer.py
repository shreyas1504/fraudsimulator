"""Facts packet from SHAP contributions; template memo writer; no key, no network."""

from __future__ import annotations

import socket

import numpy as np
import pytest

from fraudlab.explain.packet import FactsPacket, build_packets, contributions, feature_label
from fraudlab.explain.verifier import GroundedVerifier, Verdict
from fraudlab.explain.writer import N_STYLES, TemplateWriter, make_writer, write_grounded_memo
from fraudlab.models.zoo import make_detector


def _data(n=600, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 4))
    y = (X[:, 0] + 0.5 * X[:, 1] + rng.normal(0, 0.5, n) > 1.2).astype(int)
    return X, y


def test_logreg_contributions_are_exact_linear_shap():
    X, y = _data()
    det = make_detector("logreg", {"C": 1.0, "class_weight": None}, seed=1).fit(X, y)
    phi, base = contributions(det, X[:10])
    p = det.predict_proba(X[:10])[:, 1]
    assert np.allclose(base + phi.sum(axis=1), np.log(p / (1 - p)), atol=1e-6)


@pytest.mark.parametrize("model", ["xgboost", "lightgbm"])
def test_tree_contributions_add_up_to_the_log_odds(model):
    X, y = _data()
    params = {"n_estimators": 30} if model == "xgboost" else {"n_estimators": 30, "verbose": -1}
    params.pop("verbose", None)
    det = make_detector(model, params, seed=1).fit(X, y)
    phi, base = contributions(det, X[:20])
    p = np.clip(det.predict_proba(X[:20])[:, 1], 1e-12, 1 - 1e-12)
    assert np.allclose(base + phi.sum(axis=1), np.log(p / (1 - p)), atol=1e-3)


def test_packets_keep_the_top_k_factors_by_absolute_contribution():
    X, y = _data()
    det = make_detector("logreg", {"C": 1.0, "class_weight": None}, seed=1).fit(X, y)
    names = ["a", "b", "c", "d"]
    packets = build_packets(
        det,
        X[:5],
        [f"t{i}" for i in range(5)],
        np.arange(5) * 10.0,
        names,
        threshold=0.5,
        k=3,
        model_name="logreg",
    )
    for pk in packets:
        assert len(pk.factors) == 3
        mags = [abs(f.contribution) for f in pk.factors]
        assert mags == sorted(mags, reverse=True)
        for f in pk.factors:
            assert f.direction == ("raised" if f.contribution > 0 else "lowered")
        assert pk.action == ("review" if pk.score > 0.5 else "approve")
    assert FactsPacket.from_dict(packets[0].to_dict()) == packets[0]


def test_feature_labels_are_readable_and_unique():
    names = ["log_amount", "mcc_6051", "card_tx_count_1h", "something_new"]
    labels = [feature_label(n) for n in names]
    assert labels[1] == "merchant category 6051 (gift cards/crypto)"
    assert labels[3] == "something new"
    assert len(set(labels)) == len(labels)


def test_template_styles_vary_but_every_style_is_grounded(packet):
    w = TemplateWriter()
    texts = {w.write(packet, style=s) for s in range(N_STYLES)}
    assert len(texts) == N_STYLES > 1
    v = GroundedVerifier()
    for t in texts:
        assert v.verify(packet, t).verdict is Verdict.GROUNDED, t


def test_no_api_key_means_the_template_writer(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(make_writer(), TemplateWriter)
    assert isinstance(make_writer(llm=None), TemplateWriter)


def test_default_path_makes_no_network_call(packet, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    text, used, result = write_grounded_memo(packet)
    assert used == "template"
    assert result.verdict is Verdict.GROUNDED
    assert packet.transaction_id in text


def test_llm_output_is_verified_and_falls_back_to_the_template(packet):
    def hallucinating_llm(prompt: str) -> str:
        assert packet.transaction_id in prompt
        return (
            TemplateWriter().write(packet, style=0)
            + "\nThe cardholder has a history of chargebacks."
        )

    text, used, result = write_grounded_memo(packet, llm=hallucinating_llm)
    assert used == "template_fallback"
    assert result.verdict is Verdict.GROUNDED
    assert "chargebacks" not in text

    def faithful_llm(prompt: str) -> str:
        return TemplateWriter().write(packet, style=1)

    text, used, _ = write_grounded_memo(packet, llm=faithful_llm)
    assert used == "llm"
