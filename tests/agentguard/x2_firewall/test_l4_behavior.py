"""L4 behavioral model: obeys the Detector contract and scores the unfamiliar higher."""

from __future__ import annotations

import numpy as np

from agentguard.layers.l4_behavior import FEATURES, BehaviorModel
from contracts.detector import check_detector_contract
from contracts.policy import Action


def test_behavior_model_obeys_the_detector_contract():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, len(FEATURES)))
    y = (X[:, 0] + 0.3 * rng.normal(size=200) > 0).astype(int)
    check_detector_contract(BehaviorModel(), X, y)


def test_default_model_scores_new_device_abroad_above_a_familiar_session(shop):
    from agentguard import Firewall

    fw = Firewall.default(keys=shop.keys, layers=("L4",))
    for k in range(6):  # build history: same device, country, merchant
        i = shop.intent()
        assert fw.check(i, shop.cart(i), shop.ctx(t=3600 * k)).action is Action.APPROVE
    i = shop.intent()
    familiar = fw.check(i, shop.cart(i), shop.ctx(t=3600 * 7))
    i = shop.intent()
    odd = fw.check(
        i,
        shop.cart(i),
        shop.ctx(
            t=3600 * 8,
            device_id="dev-new",
            ip="2001:db8::99",
            geo={"country": "BR"},
            agent_id="agent-other",
        ),
    )
    assert odd.probability > familiar.probability
    assert any(r.layer == "L4" and "new_device" in r.detail for r in odd.reasons)


def test_fit_changes_the_scores_and_is_deterministic():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(300, len(FEATURES)))
    y = (X[:, 1] > 0.5).astype(int)
    a, b = BehaviorModel().fit(X, y), BehaviorModel().fit(X, y)
    assert np.allclose(a.predict_proba(X), b.predict_proba(X))
    assert not np.allclose(a.predict_proba(X), BehaviorModel().predict_proba(X))
