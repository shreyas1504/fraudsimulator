"""m7 simulated incident: a silent upstream unit change, replayed through ``/score``.

One upstream release starts putting whole dollars into ``amount_cents`` (``amount_cents // 100``).
The events still pass the ``payment_attempt`` schema, so nothing rejects them; the model sees
small amounts, the online store keeps them in the card's 30-day history, and the policy's
expected fraud loss shrinks by a factor of 100. The same card stream is replayed three times,
each with a fresh online store and the committed serving model:

  baseline    no incident
  detected    the incident starts at ``START_SHARE`` of the test period; the input drift monitor
              (``api/monitor.py``) on ``log_amount`` fires and the upstream fix lands on the
              next event (the history already written stays in the store)
  undetected  the incident runs to the end of the test period

Realised dollar cost uses M4's definitions (``fraudlab.decision.costs``) with the true amounts and
labels. A request that fails with a server error is approved (the caller fails open). Every
number is fixed by the seed: times are simulated event time, never the wall clock.

    python -m api.incident --seed 42
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app, redis_from_env
from api.model import MODEL_PATH, ServingModel
from api.monitor import DriftMonitor
from api.train import card_stream, split_ts
from contracts.results import build_envelope, write_results
from fraudlab.decision.costs import ACTIONS, APPROVE, load_costs, realized_costs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "serving" / "m7_incident.json"
CARD_STRIDE = 4
START_SHARE = 0.25
MONITOR = {"feature": "log_amount", "window": 500, "bins": 10, "threshold": 0.25}
MODES = ("baseline", "detected", "undetected")


def corrupt(event: dict[str, Any]) -> dict[str, Any]:
    return {**event, "amount_cents": int(event["amount_cents"]) // 100}


def replay(
    mode: str,
    events: list[dict[str, Any]],
    cut: float,
    start_ts: float,
    model: ServingModel,
    reference: list[float],
    seed: int,
) -> dict[str, Any]:
    """Serve every event once; per test-period event: action, label, true amount, corrupted flag."""
    client = redis_from_env()
    namespace = f"incident-{seed}-{mode}"
    for key in client.scan_iter(f"{namespace}:*"):
        client.delete(key)
    http = TestClient(
        create_app(redis_client=client, model=model, namespace=namespace),
        raise_server_exceptions=False,
    )
    monitor = DriftMonitor(reference, **{k: v for k, v in MONITOR.items() if k != "feature"})
    alert: dict[str, Any] | None = None
    fixed, was_alerting, episodes, max_psi = False, False, 0, 0.0
    rows: list[tuple[float, int, bool, float, bool]] = []
    errors = 0
    for e in events:
        bad = mode != "baseline" and e["event_ts"] >= start_ts and not fixed
        body = {k: v for k, v in (corrupt(e) if bad else e).items() if k != "ground_truth"}
        r = http.post("/score", json=body)
        if r.status_code >= 500:
            errors += 1
            action, value = APPROVE, None
        else:
            r.raise_for_status()
            res = r.json()
            action = ACTIONS.index(res["decision"]["action"])
            value = res["features"][MONITOR["feature"]]
        if e["event_ts"] < cut:
            continue
        rows.append(
            (
                e["event_ts"],
                action,
                bool(e["ground_truth"]["is_fraud"]),
                e["amount_cents"] / 100,
                bad,
            )
        )
        psi = monitor.observe(value) if value is not None else None
        if psi is not None:
            max_psi = max(max_psi, psi)
        now = monitor.alerting(psi)
        if now and not was_alerting:
            episodes += 1
            if alert is None and e["event_ts"] >= start_ts:
                alert = {"ts": e["event_ts"], "psi": psi}
                fixed = fixed or mode == "detected"
        was_alerting = now
    ts, actions, y, amount, bad = (np.array(c) for c in zip(*rows, strict=True))
    return {
        "ts": ts,
        "actions": actions.astype(int),
        "y": y.astype(bool),
        "amount": amount.astype(float),
        "corrupted": bad.astype(bool),
        "alert": alert,
        "alert_episodes": episodes,
        "max_psi": max_psi,
        "server_errors": errors,
    }


def _usd(x: float) -> float:
    return round(float(x), 2)


def summarise(runs: dict[str, dict[str, Any]], start_ts: float, cost: Any) -> dict[str, Any]:
    base = runs["baseline"]
    window = base["ts"] >= start_ts
    m: dict[str, dict[str, Any]] = {}
    cost_by_mode = {}
    for mode, run in runs.items():
        c = realized_costs(run["actions"], run["y"], run["amount"], cost)
        cost_by_mode[mode] = c
        frauds = run["y"] & window
        m[f"{mode}_cost_usd"] = {"value": _usd(c[window].sum()), "unit": "USD"}
        m[f"{mode}_frauds_approved"] = {
            "value": int(np.sum(frauds & (run["actions"] == APPROVE))),
            "n": int(frauds.sum()),
        }
        m[f"{mode}_fraud_loss_usd"] = {
            "value": _usd(run["amount"][frauds & (run["actions"] == APPROVE)].sum()),
            "unit": "USD",
        }
        m[f"{mode}_server_errors"] = {"value": run["server_errors"]}
    for mode in ("detected", "undetected"):
        m[f"{mode}_excess_cost_usd"] = {
            "value": _usd(
                cost_by_mode[mode][window].sum() - cost_by_mode["baseline"][window].sum()
            ),
            "unit": "USD",
            "baseline": "the same events with no incident",
        }
    det = runs["detected"]
    bad = det["corrupted"]
    after = window & ~bad
    m["corrupted_events_before_fix"] = {"value": int(bad.sum()), "n": int(window.sum())}
    m["undetected_corrupted_events"] = {"value": int(runs["undetected"]["corrupted"].sum())}
    m["excess_cost_while_corrupted_usd"] = {
        "value": _usd(cost_by_mode["detected"][bad].sum() - cost_by_mode["baseline"][bad].sum()),
        "unit": "USD",
    }
    m["residual_excess_cost_after_fix_usd"] = {
        "value": _usd(
            cost_by_mode["detected"][after].sum() - cost_by_mode["baseline"][after].sum()
        ),
        "unit": "USD",
        "note": "the dollar amounts written to the 30-day history stay after the fix",
    }
    alert = det["alert"]
    m["detected"] = {"value": alert is not None}
    if alert is not None:
        m["detection_delay_minutes"] = {
            "value": round((alert["ts"] - start_ts) / 60, 1),
            "unit": "simulated minutes",
        }
        m["psi_at_alert"] = {"value": round(alert["psi"], 4)}
    m["baseline_alert_episodes"] = {
        "value": runs["baseline"]["alert_episodes"],
        "note": "false alarms on the clean replay of the test period",
    }
    m["baseline_max_psi"] = {"value": round(runs["baseline"]["max_psi"], 4)}
    m["monitor_psi_threshold"] = {"value": MONITOR["threshold"]}
    m["monitor_window_events"] = {"value": MONITOR["window"]}
    m["incident_window_events"] = {"value": int(window.sum())}
    m["incident_window_frauds"] = {"value": int((base["y"] & window).sum())}
    m["incident_window_days"] = {
        "value": round((base["ts"][-1] - start_ts) / 86400, 1),
        "unit": "simulated days",
    }
    return m


def run_config(card_stride: int, model: ServingModel, cost: Any) -> dict[str, Any]:
    return {
        "card_stride": card_stride,
        "start_share": START_SHARE,
        "bug": "amount_cents // 100 from the incident start until the fix",
        "monitor": MONITOR,
        "model_version": model.version,
        "costs": cost.to_dict(),
        "on_server_error": "approve (fail open)",
    }


def run(
    seed: int = 42,
    out: str | Path = OUT,
    card_stride: int = CARD_STRIDE,
    model_path: str | Path = MODEL_PATH,
) -> dict[str, Any]:
    t0 = time.time()
    model = ServingModel.load(model_path)
    events = card_stream(seed)
    cut = split_ts(events)
    cards = set(sorted({e["card_id"] for e in events})[::card_stride])
    subset = [e for e in events if e["card_id"] in cards]
    reference = [math.log1p(e["amount_cents"]) for e in subset if e["event_ts"] < cut]
    test_ts = [e["event_ts"] for e in subset if e["event_ts"] >= cut]
    start_ts = float(test_ts[int(START_SHARE * len(test_ts))])
    runs = {m: replay(m, subset, cut, start_ts, model, reference, seed) for m in MODES}
    cost = load_costs()
    env = build_envelope(
        task="launch4-gate",
        experiment="m7_incident_unit_change",
        seed=seed,
        config=run_config(card_stride, model, cost),
        data_paths=[],
        metrics=summarise(runs, start_ts, cost),
        preregistration=None,
        limitations=[
            "A simulated incident on simulated data: one bug type, one seed, one start time.",
            "The fix is modelled as instant on the event after the alert; a real rollback takes "
            "longer, so the detected run's excess cost is a lower bound for this monitor.",
            "Costs are the lab's assumed costs (configs/lab/costs.yaml), not measured business "
            "costs; a missed step-up fraud is counted in expectation.",
            "The monitor settings were fixed before the first run; they are common defaults, not "
            "tuned on this replay.",
        ],
        runtime_seconds=round(time.time() - t0, 3),
    )
    write_results(out, env)
    return env


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--card-stride", type=int, default=CARD_STRIDE)
    args = ap.parse_args(argv)
    m = run(seed=args.seed, out=args.out, card_stride=args.card_stride)["metrics"]
    print(
        f"m7-incident: excess cost detected {m['detected_excess_cost_usd']['value']} USD, "
        f"undetected {m['undetected_excess_cost_usd']['value']} USD, "
        f"delay {m.get('detection_delay_minutes', {}).get('value')} min -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
