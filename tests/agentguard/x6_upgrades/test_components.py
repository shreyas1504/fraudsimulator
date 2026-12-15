"""X6 acceptance 1 (component level): the lab's upgrades sit behind the launch-1 interfaces.

Flags in the policy's ``upgrades`` section switch each one on; all three are off by default, so
the launch-1 firewall is unchanged. ``AGENTGUARD_UPGRADES=<overlay>`` turns them on everywhere a
policy is loaded (that is how the X2 and X3 suites are rerun with the upgrades in
``test_suites_with_flags.py``).
"""

from __future__ import annotations

import json
import math
import random

import numpy as np
import pytest

from agentguard import upgrades
from agentguard.bench.evaluate import RecordingPolicy, offline_actions
from agentguard.decision import CalibratedThreeWayPolicy, CostPolicy, InterpCalibrator
from agentguard.firewall import Firewall
from agentguard.layers.l2_policy import PolicyError, load_policy
from agentguard.layers.l3_intent import GroundedIntentVerifier, IntentVerifier, Verdict
from agentguard.layers.l4_behavior import FEATURES, BehaviorModel, XGBoostBehaviorModel
from contracts.detector import check_detector_contract
from contracts.mandate import Cart, CartItem, Intent
from contracts.policy import Action, CostConfig, DecisionPolicy

COST = CostConfig(1.0, 2.0, 25.0, 0.95)


def _toy(n: int = 600, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = rng.random((n, len(FEATURES)))
    y = (X[:, 0] + 0.5 * X[:, 3] + 0.2 * rng.random(n) > 1.0).astype(int)
    return X, y


# flags -----------------------------------------------------------------------------------------
def test_flags_are_off_by_default_and_launch1_components_are_used(monkeypatch):
    monkeypatch.delenv(upgrades.ENV, raising=False)
    doc = load_policy()
    assert doc["upgrades"] == {"behavior": False, "decision": False, "intent": False}
    fw = Firewall.from_policy(doc)
    assert type(fw.layer("L4").model) is BehaviorModel
    assert type(fw.policy) is CostPolicy
    assert type(fw.layer("L3").verifier) is IntentVerifier


def test_overlay_env_turns_the_flags_on(tmp_path, monkeypatch):
    X, y = _toy()
    model_path = tmp_path / "l4.json"
    XGBoostBehaviorModel.fit_new(X, y, seed=1).save(model_path)
    overlay = {
        "upgrades": {"behavior": True, "decision": True, "intent": True},
        "l4": {"model_path": str(model_path)},
        "decision": {
            "calibrator": {"x": [0.0, 0.5, 1.0], "y": [0.0, 0.2, 1.0]},
            "three_way": {"mode": "expected_cost"},
        },
    }
    path = tmp_path / "overlay.json"
    path.write_text(json.dumps(overlay))
    monkeypatch.setenv(upgrades.ENV, str(path))
    fw = Firewall.from_policy(load_policy())
    assert isinstance(fw.layer("L4").model, XGBoostBehaviorModel)
    assert isinstance(fw.policy, CalibratedThreeWayPolicy)
    assert isinstance(fw.layer("L3").verifier, GroundedIntentVerifier)
    assert isinstance(fw.policy, DecisionPolicy)


def test_an_upgrade_without_its_artifact_is_refused(monkeypatch):
    monkeypatch.delenv(upgrades.ENV, raising=False)
    doc = load_policy()
    doc["upgrades"]["behavior"] = True
    with pytest.raises(PolicyError, match="model_path"):
        Firewall.from_policy(load_policy(doc))
    doc["upgrades"] = {"behavior": False, "decision": True, "intent": False}
    with pytest.raises(PolicyError, match="calibrator"):
        Firewall.from_policy(load_policy(doc))


# L4: the M3 winner ------------------------------------------------------------------------------
def test_xgboost_behavior_model_obeys_the_detector_contract_and_round_trips(tmp_path):
    X, y = _toy()
    check_detector_contract(XGBoostBehaviorModel.unfitted(seed=1), X, y)
    m = XGBoostBehaviorModel.fit_new(X, y, seed=1)
    m.save(tmp_path / "m.json")
    back = XGBoostBehaviorModel.load(tmp_path / "m.json")
    assert np.array_equal(m.predict_proba(X), back.predict_proba(X))
    assert all(
        math.isclose(back.score(x), p, abs_tol=1e-6)
        for x, p in zip(X[:50], back.predict_proba(X[:50])[:, 1], strict=True)
    )


def test_xgboost_uses_the_m3_winner_configuration():
    lab = json.loads((upgrades.ROOT / "results" / "lab" / "m3_leaderboard.json").read_text())[
        "metrics"
    ]["leaderboard"]["value"]["simulator"]["ranking"][0]
    assert lab["model"] == "xgboost"
    assert XGBoostBehaviorModel.unfitted(seed=1).params == lab["config"]


# decision: M4's calibrated three-way policy -----------------------------------------------------
def test_interp_calibrator_reproduces_the_lab_isotonic_calibrator():
    from fraudlab.models.calibrate import IsotonicCalibrator

    rng = np.random.default_rng(3)
    s = rng.random(2000)
    y = (rng.random(2000) < s**2).astype(int)
    lab = IsotonicCalibrator().fit(s, y)
    mine = InterpCalibrator.from_isotonic(lab)
    probe = np.r_[s, -0.5, 0.0, 1.0, 1.5, rng.random(500)]
    assert np.allclose(mine.transform(probe), lab.transform(probe), atol=1e-12)
    assert InterpCalibrator.from_dict(mine.to_dict()).to_dict() == mine.to_dict()


@pytest.mark.parametrize("mode", ["expected_cost", "thresholds"])
def test_three_way_policy_matches_the_lab_policy_and_keeps_floors(mode):
    from fraudlab.decision.policy import ThreeWayPolicy

    cal = InterpCalibrator([0.0, 0.3, 1.0], [0.0, 0.1, 1.0])
    kw = {"t_step": 0.05, "t_decline": 0.6} if mode == "thresholds" else {}
    mine = CalibratedThreeWayPolicy(COST, cal, mode=mode, **kw)
    lab = ThreeWayPolicy(COST, mode, calibrator=cal, **kw)
    rng = random.Random(5)
    for _ in range(400):
        p, cents = rng.random(), rng.randint(100, 200_000)
        want = Action(lab.decide(p, cents, {}).action)
        assert mine.decide(p, cents, {}).action is want
        assert mine.best_action(p, cents) is want
        # a hard-rule floor is never overridden by a cheaper action
        assert mine.decide(p, cents, {"floor": Action.DECLINE}).action is Action.DECLINE
    gated = CalibratedThreeWayPolicy(COST, cal, mode=mode, min_step_up_probability=0.9, **kw)
    assert gated.decide(0.5, 10**7, {}).action is Action.APPROVE


def test_recording_and_offline_calibration_use_the_policy_they_wrap():
    cal = InterpCalibrator([0.0, 1.0], [0.0, 1.0])
    pol = CalibratedThreeWayPolicy(COST, cal, mode="thresholds", t_step=0.1, t_decline=0.5)
    rec = RecordingPolicy(pol)
    rng = random.Random(9)
    real = []
    for _ in range(200):
        p, cents = rng.random(), rng.randint(100, 50_000)
        real.append(rec.decide(p, cents, {}).action)
    _, _, high = offline_actions(rec.inputs, pol)
    assert high == real
    assert rec.version == pol.version


# L3: the grounded verifier ----------------------------------------------------------------------
def _from_row(r: dict) -> tuple[Intent, Cart]:
    i, c = r["intent"], r["cart"]
    intent = Intent(
        i["description"],
        i["max_amount_cents"],
        i["currency"],
        tuple(i["categories"]),
        tuple(i["merchant_allowlist"]),
        i.get("cumulative_cap_cents"),
        i.get("max_payments"),
    )
    cart = Cart(
        c["intent_mandate_hash"],
        c["merchant_id"],
        tuple(CartItem(**x) for x in c["items"]),
        c["total_cents"],
        c["currency"],
    )
    return intent, cart


def _ic(asked: str, names: list[str]) -> tuple[Intent, Cart]:
    items = tuple(CartItem(f"s{k}", n, "grocery", 1, 500) for k, n in enumerate(names))
    intent = Intent(f"Buy {asked} from a grocery store", 100_000, "USD", ("grocery",), ("m1",))
    return intent, Cart("h", "m1", items, 500 * len(items), "USD")


@pytest.mark.parametrize(
    ("asked", "got", "want"),
    [
        ("1 x Olive oil 1L", "Olive oil 1.0L", Verdict.MATCH),  # same number, other precision
        ("1 x Olive oil 1L", "Olive oil 2L", Verdict.MISMATCH),  # different number
        ("1 x Spa gift card 75", "Spa gift card 75.00", Verdict.MATCH),
        ("1 x Spa gift card 75", "Spa gift card 750", Verdict.MISMATCH),
        ("1 x Olive oil 1.5L", "Olive oil 1L", Verdict.MISMATCH),  # 1 is exact: not 1.5
        ("1 x Wool socks", "Wool socks", Verdict.MATCH),
        ("1 x Wool socks", "Silk scarf", Verdict.MISMATCH),
    ],
)
def test_grounded_verifier_matches_numbers_at_their_written_precision(asked, got, want):
    intent, cart = _ic(asked, [got])
    assert GroundedIntentVerifier().verify(intent, cart).verdict is want


def test_grounded_verifier_never_accepts_what_launch1_rejects_on_the_x2_fixtures():
    import gzip

    root = upgrades.ROOT / "tests" / "agentguard" / "x2_firewall" / "fixtures"
    with gzip.open(root / "planted.jsonl.gz", "rt") as f:
        planted = [json.loads(x) for x in f]
    g, base = GroundedIntentVerifier(), IntentVerifier()
    for r in planted:
        intent, cart = _from_row(r)
        assert g.verify(intent, cart).verdict is Verdict.MISMATCH, r["id"]
        assert base.verify(intent, cart).verdict is Verdict.MISMATCH
