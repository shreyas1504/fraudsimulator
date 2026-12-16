"""m7-serving: FastAPI /score over the Redis online store, the M4 policy and a committed model."""

from __future__ import annotations

import json
import re
from pathlib import Path

import fakeredis
import pytest
import yaml
from fastapi.testclient import TestClient

from contracts.results import results_hash, validate_envelope
from contracts.validate import validate
from fraudlab.features.definitions import ALLOWED_LATENESS_SECONDS

ROOT = Path(__file__).resolve().parents[3]
FEATURES = {
    "card_tx_count_1h",
    "card_tx_count_24h",
    "card_distinct_devices_24h",
    "amount_vs_card_median_30d",
    "log_amount",
    "is_ecom",
}


def event(n: int = 0, ts: float = 1_767_225_600.0, card: str = "card-0000001", **kw):
    e = {
        "schema_version": "1.0",
        "event_type": "payment_attempt",
        "event_id": f"evt-test-{n:06d}",
        "event_ts": ts,
        "source": "card",
        "customer_id": "cus-000001",
        "card_id": card,
        "merchant_id": "mer-00001",
        "merchant_category": "5999",
        "amount_cents": 4_200,
        "currency": "USD",
        "channel": "ecom",
        "device_id": "dev-0000001",
        "ip": "10.0.0.1",
        "geo": {"country": "US", "region": "US-R1", "lat": 40.0, "lon": -100.0},
    }
    e.update(kw)
    return e


@pytest.fixture
def client():
    from api.app import create_app

    return TestClient(create_app(redis_client=fakeredis.FakeRedis()))


def test_score_returns_a_schema_valid_decision(client):
    r = client.post("/score", json=event())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["event_id"] == "evt-test-000000"
    validate(body["decision"], "decision_policy")
    assert body["decision"]["action"] in {"approve", "step_up", "decline"}
    assert 0.0 <= body["decision"]["probability"] <= 1.0
    assert set(body["features"]) == FEATURES
    assert body["model_version"].startswith("m7-logistic-")
    assert body["decision"]["reasons"][0]["layer"] == "cost_policy"
    assert body["timing"]["feature_lookup_ms"] >= 0


@pytest.mark.parametrize(
    "broken",
    [
        {"amount_cents": "lots"},
        {"currency": "usd"},
        {"event_type": "refund"},
        {"unexpected": 1},
    ],
)
def test_events_outside_the_schema_get_422(client, broken):
    r = client.post("/score", json=event(**broken))
    assert r.status_code == 422, r.text


def test_missing_field_and_missing_card_get_422(client):
    e = event()
    del e["amount_cents"]
    assert client.post("/score", json=e).status_code == 422
    e = event()
    del e["card_id"]
    r = client.post("/score", json=e)
    assert r.status_code == 422
    assert "card_id" in r.text


def test_a_cards_second_payment_sees_the_first(client):
    first = client.post("/score", json=event(0)).json()
    second = client.post(
        "/score",
        json=event(1, ts=1_767_225_600.0 + 600, device_id="dev-0000002", amount_cents=8_400),
    ).json()
    assert first["features"]["card_tx_count_1h"] == 1
    assert first["features"]["amount_vs_card_median_30d"] == 1.0  # no history: neutral ratio
    assert second["features"]["card_tx_count_1h"] == 2
    assert second["features"]["card_distinct_devices_24h"] == 2
    assert second["features"]["amount_vs_card_median_30d"] == 2.0
    other = client.post("/score", json=event(2, ts=1_767_225_700.0, card="card-0000002")).json()
    assert other["features"]["card_tx_count_1h"] == 1


def test_too_late_event_is_refused_with_409(client):
    t = 1_767_225_600.0
    assert client.post("/score", json=event(0, ts=t)).status_code == 200
    r = client.post("/score", json=event(1, ts=t - 2 * ALLOWED_LATENESS_SECONDS))
    assert r.status_code == 409
    assert "late" in r.json()["detail"]


def test_decisions_are_deterministic_and_follow_the_cost_policy():
    from api.app import create_app

    def score(e):
        c = TestClient(create_app(redis_client=fakeredis.FakeRedis()))
        return c.post("/score", json=e).json()["decision"]

    a, b = score(event()), score(event())
    a.pop("latency_ms", None), b.pop("latency_ms", None)
    assert a == b
    ec = a["expected_cost"]
    assert ec[a["action"]] == min(ec.values())


def test_health_reports_model_and_backend(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["model_version"].startswith("m7-logistic-")
    assert body["redis"] is True


def test_redis_client_from_env(monkeypatch):
    from api.app import redis_from_env

    monkeypatch.delenv("REDIS_URL", raising=False)
    assert isinstance(redis_from_env(), fakeredis.FakeRedis)
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6399/0")
    client = redis_from_env()
    assert not isinstance(client, fakeredis.FakeRedis)
    assert client.connection_pool.connection_kwargs["port"] == 6399


def test_served_features_match_the_offline_definitions():
    from api.app import create_app
    from fraudlab.data.simulator import load_config, simulate
    from fraudlab.features.offline_duckdb import offline_features

    events = [e for e in simulate(load_config(), 7).events if e.get("card_id")]
    cards = sorted({e["card_id"] for e in events})[:40]
    subset = sorted((e for e in events if e["card_id"] in cards), key=lambda e: e["event_ts"])
    offline = offline_features(subset)
    c = TestClient(create_app(redis_client=fakeredis.FakeRedis()))
    for e in subset:
        e = {k: v for k, v in e.items() if k != "ground_truth"}
        served = c.post("/score", json=e).json()["features"]
        want = offline[e["event_id"]]
        for name, value in want.items():
            expect = 1.0 if value is None else value
            assert served[name] == pytest.approx(expect), (e["event_id"], name)


def test_committed_model_is_the_one_training_produces():
    from api.model import MODEL_PATH, ServingModel
    from api.train import fit

    model, metrics = fit(seed=42)
    assert model.to_dict() == json.loads(MODEL_PATH.read_text())
    assert ServingModel.load().version == model.version
    assert metrics["test_events"] > 1000
    assert 0.5 < metrics["test_roc_auc"] <= 1.0


def test_benchmark_writes_a_valid_reproducible_envelope(tmp_path):
    from api.bench import run

    a = run(seed=42, out=tmp_path / "a.json", card_stride=200, model_out=tmp_path / "m.json")
    b = run(seed=42, out=tmp_path / "b.json", card_stride=200, model_out=tmp_path / "m.json")
    for env in (a, b):
        validate_envelope(env)
        m = env["metrics"]
        for name in (
            "latency_p50_ms",
            "latency_p99_ms",
            "feature_lookup_latency_p50_ms",
            "feature_lookup_latency_p99_ms",
        ):
            assert m[name]["volatile"] is True
            assert m[name]["value"] > 0
        assert m["latency_p99_ms"]["value"] >= m["latency_p50_ms"]["value"]
        assert m["feature_mismatches"]["value"] == 0
        assert m["requests"]["value"] > 100
        assert sum(m["actions"]["value"].values()) == m["requests"]["value"]
    assert results_hash(a) == results_hash(b)
    assert json.loads((tmp_path / "a.json").read_text())["task"] == "m7-serving"


def test_docker_compose_runs_redis_7_2_or_valkey_and_the_api():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    services = compose["services"]
    store = [
        s for s in services.values() if re.match(r"(redis:7\.2|valkey/valkey:)", s.get("image", ""))
    ]
    assert len(store) == 1
    api = services["api"]
    assert (
        "api.app:app" in " ".join(api["command"])
        if isinstance(api["command"], list)
        else "api.app:app" in api["command"]
    )
    env = api["environment"]
    env = env if isinstance(env, dict) else dict(x.split("=", 1) for x in env)
    assert env["REDIS_URL"].startswith("redis://")
    text = (ROOT / "docker-compose.yml").read_text().lower()
    assert "password" not in text and "secret" not in text
