"""M6 memos experiment: the rule verifier on the frozen memo sets, against two baselines.

Pre-registration: docs/preregistration/m6-memos.md. Entry point:
``python experiments/m06_memos.py --seed 42`` (or ``make lab-m6-memos``). The sets are read from
``sets_dir`` and refused if their SHA-256 differs from the manifest written when they were frozen
(``experiments/m06_memo_sets.py``, committed before the verifier existed).
"""

from __future__ import annotations

import contextlib
import json
import math
import socket
import time
from collections import Counter
from pathlib import Path
from typing import Any

from contracts.results import build_envelope, write_results
from fraudlab.explain.memo_sets import load_config, resolve, sha256
from fraudlab.explain.packet import FactsPacket
from fraudlab.explain.verifier import ExactStringVerifier, GroundedVerifier, NoVerifier, Verdict
from fraudlab.explain.writer import write_grounded_memo

__all__ = ["load_config", "run_memos", "wilson"]

PREREG = "docs/preregistration/m6-memos.md"
LIMITATIONS = [
    "No real LLM output is evaluated: the embellishing writer is a deterministic simulation of "
    "hallucination, not a measurement of any model.",
    "Claims are checked against the structured facts packet, not against the real world; a "
    "packet built from a wrong model is faithfully restated.",
    "The verifier is closed-world: it accepts only the claim forms it can parse, so a free-form "
    "writer with other phrasings would be flagged (and fall back to the template).",
    "Facts packets come from simulated transactions; 835 test alerts back 1,000-memo sets, so "
    "some packets appear more than once (in different styles).",
]


def wilson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    from scipy.stats import norm

    z = float(norm.ppf(1 - alpha / 2))
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def _prop(k: int, n: int, alpha: float) -> dict[str, float]:
    lo, hi = wilson(k, n, alpha)
    return {"value": k / n if n else 0.0, "ci_low": lo, "ci_high": hi, "n": n, "count": k}


def _load(d: Path, name: str) -> list[tuple[FactsPacket, dict[str, Any]]]:
    rows = [json.loads(x) for x in (d / name).read_text().splitlines() if x.strip()]
    return [(FactsPacket.from_dict(r["packet"]), r) for r in rows]


@contextlib.contextmanager
def _no_network():
    def refuse(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("network access attempted")

    saved = socket.socket, socket.create_connection
    socket.socket, socket.create_connection = refuse, refuse  # type: ignore[assignment,misc]
    try:
        yield
    finally:
        socket.socket, socket.create_connection = saved  # type: ignore[misc]


def _flagged(v: Any, pk: FactsPacket, text: str) -> bool:
    return v.verify(pk, text).verdict is Verdict.UNGROUNDED


def run_memos(
    cfg: dict[str, Any],
    seed: int = 42,
    out_json: str | Path | None = None,
    log: Any = None,
) -> dict[str, Any]:
    t0 = time.time()
    say = log or (lambda *_: None)
    d = resolve(cfg["sets_dir"])
    man = json.loads((d / "manifest.json").read_text())
    for name, meta in man["files"].items():
        if sha256(d / name) != meta["sha256"]:
            raise ValueError(
                f"{name} differs from the frozen manifest; regenerate nothing, investigate"
            )
    planted = _load(d, "planted.jsonl")
    grounded = _load(d, "grounded.jsonl")
    emb = _load(d, "embellished.jsonl")
    alpha = float(cfg["ci_alpha"])
    verifiers = {
        "rule_verifier": GroundedVerifier(),
        "exact_string": ExactStringVerifier(),
        "no_verifier": NoVerifier(),
    }

    def measure(v: Any) -> dict[str, Any]:
        caught = [_flagged(v, pk, r["text"]) for pk, r in planted]
        false_flags = [_flagged(v, pk, r["text"]) for pk, r in grounded]
        e_flag = [_flagged(v, pk, r["text"]) for pk, r in emb]
        bad = [r["ungrounded"] for _, r in emb]
        by_cat: dict[str, list[bool]] = {}
        for (_, r), c in zip(planted, caught, strict=True):
            by_cat.setdefault(r["category"], []).append(c)
        return {
            "planted": _prop(sum(caught), len(caught), alpha),
            "planted_by_category": {
                k: _prop(sum(v_), len(v_), alpha) for k, v_ in sorted(by_cat.items())
            },
            "false_flag": _prop(sum(false_flags), len(false_flags), alpha),
            "before": _prop(sum(bad), len(bad), alpha),
            "after": _prop(
                sum(b and not f for b, f in zip(bad, e_flag, strict=True)), len(bad), alpha
            ),
            "flagged_share": _prop(sum(e_flag), len(e_flag), alpha),
            "false_flags_on_clean_embellished": _prop(
                sum(f and not b for b, f in zip(bad, e_flag, strict=True)),
                sum(not b for b in bad),
                alpha,
            ),
        }

    res = {k: measure(v) for k, v in verifiers.items()}
    rule = res["rule_verifier"]

    # Criterion 4: the default path uses the template and makes no network call.
    with _no_network():
        _, used, vr = write_grounded_memo(grounded[0][0])
    no_net = used == "template" and vr.verdict is Verdict.GROUNDED

    th = cfg["thresholds"]
    criteria = {
        "planted_catch_rate": {
            "value": rule["planted"]["value"],
            "pass": rule["planted"]["value"] >= th["catch_rate"],
            "missed_by_category": {
                k: v["n"] - v["count"] for k, v in rule["planted_by_category"].items()
            },
        },
        "grounded_false_flag_rate": {
            "value": rule["false_flag"]["value"],
            "pass": rule["false_flag"]["value"] <= th["max_false_flag"],
        },
        "ungrounded_after_verifier": {
            "before": rule["before"]["value"],
            "after": rule["after"]["value"],
            "pass": rule["after"]["value"] <= th["max_after"],
        },
        "no_key_no_network": {
            "pass": bool(no_net),
            "writer_used": used,
            "test": "tests/fraudlab/m6_memos/test_packet_and_writer.py::"
            "test_default_path_makes_no_network_call",
        },
    }
    metrics: dict[str, dict[str, Any]] = {
        "planted_catch_rate": rule["planted"],
        "planted_catch_by_category": {"value": rule["planted_by_category"]},
        "grounded_false_flag_rate": rule["false_flag"],
        "embellishing_writer": {
            "value": {
                "before": rule["before"],
                "after": rule["after"],
                "flagged_share": rule["flagged_share"],
                "false_flags_on_clean_memos": rule["false_flags_on_clean_embellished"],
                "kinds": dict(Counter(r["kind"] for _, r in emb if r["kind"])),
            }
        },
        "baselines": {
            "value": {
                k: {
                    "planted_catch_rate": res[k]["planted"]["value"],
                    "grounded_false_flag_rate": res[k]["false_flag"]["value"],
                    "ungrounded_after": res[k]["after"]["value"],
                    "detail": res[k],
                }
                for k in ("no_verifier", "exact_string")
            }
        },
        "sets": {"value": {"manifest": man}},
        "preregistered_criteria": {"value": criteria},
    }
    metrics = json.loads(json.dumps(metrics, default=float))
    say(
        f"m6-memos: catch {rule['planted']['count']}/{rule['planted']['n']}, false flags "
        f"{rule['false_flag']['count']}/{rule['false_flag']['n']}, ungrounded "
        f"{rule['before']['value']:.3f} -> {rule['after']['value']:.3f}"
    )
    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        config=cfg,
        data_paths=[d / n for n in sorted(man["files"])],
        metrics=metrics,
        preregistration=PREREG,
        limitations=list(LIMITATIONS),
        runtime_seconds=time.time() - t0,
        data_kind="simulated",
    )
    env = json.loads(json.dumps(env))
    if out_json is not None:
        write_results(out_json, env)
    return env
