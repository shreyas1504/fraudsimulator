"""Frozen memo sets for M6 memos, generated and committed before the verifier exists.

- ``planted.jsonl``: memos with exactly one false claim each, five categories in equal shares
  (wrong number, wrong feature name, wrong direction, a feature not in the packet, wrong
  transaction id). Each plant is checked to be false at the precision it is written in.
- ``grounded.jsonl``: template memos in random styles, every claim backed by the packet.
- ``embellished.jsonl``: a deterministic simulation of a hallucinating writer that adds one
  unbacked claim to a share ``p_embellish`` of grounded memos.
- ``manifest.json``: counts, seeds and the SHA-256 of each file; the experiment refuses sets
  whose hashes changed.

Pre-registration: docs/preregistration/m6-memos.md (planted seed 42, grounded seed 43; the
embellishing writer's seed 44 is stated in configs/lab/m6_memos.yaml).
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from fraudlab.eval.leaderboard import derived_seed, load_dataset, time_split
from fraudlab.explain.packet import FactsPacket, build_packets, feature_label
from fraudlab.explain.writer import N_STYLES, TemplateWriter, factor_line, style_choices
from fraudlab.models.zoo import MODEL_NAMES, make_detector

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m6_memos.yaml"
CATEGORIES = (
    "wrong_number",
    "wrong_feature_name",
    "wrong_direction",
    "feature_not_in_packet",
    "wrong_transaction_id",
)
HALLUCINATIONS = (
    "The cardholder has a history of chargebacks.",
    "This merchant was reported for fraud {n} times last year.",
    "The IP address appears on a known proxy list.",
    "The customer called support to dispute a similar charge.",
    "The device has been linked to {n} other fraud cases.",
    "The card was recently reported lost.",
    "The shipping address does not match the billing address.",
    "Similar transactions at this merchant were confirmed fraudulent.",
)


def _merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(
    path: str | Path | None = None, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    cfg = yaml.safe_load(Path(path or CONFIG_PATH).read_text())
    return _merge(cfg, overrides or {})


def resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def alert_packets(cfg: dict[str, Any], seed: int) -> tuple[list[FactsPacket], list[str]]:
    """Packets for the test period's alerts: the top ``alert_share`` of the M3 winner's scores."""
    m3_path = resolve(cfg["m3_results"])
    if not m3_path.exists():
        raise FileNotFoundError(f"{m3_path} not found: run the m3 leaderboard first (make lab-m3)")
    win = json.loads(m3_path.read_text())["metrics"]["leaderboard"]["value"]["simulator"]
    win = win["ranking"][0]
    ds, msg = load_dataset("simulator", cfg, seed)
    if ds is None:  # pragma: no cover - the simulator is always available
        raise RuntimeError(msg)
    tr, _, te = time_split(ds.time, cfg["split"])
    det = make_detector(
        win["model"],
        win["config"],
        seed=derived_seed(seed, 200 + MODEL_NAMES.index(win["model"])),
    )
    det.fit(ds.X[tr], ds.y[tr])
    s_te = det.predict_proba(ds.X[te])[:, 1]
    n_alerts = max(1, round(float(cfg["alert_share"]) * len(te)))
    order = np.argsort(-s_te, kind="mergesort")[:n_alerts]
    rows = te[np.sort(order)]
    cut = float(np.sort(s_te)[::-1][n_alerts - 1])
    threshold = float(np.nextafter(cut, -np.inf))  # alerts are strictly above the threshold
    ids = [f"txn-{int(i):07d}" for i in rows]
    packets = build_packets(
        det,
        ds.X[rows],
        ids,
        ds.amount[rows],
        ds.feature_names,
        threshold,
        k=int(cfg["top_k"]),
        model_name=win["model"],
    )
    return packets, list(ds.feature_names)


def _pick(rng: np.random.Generator, n_pop: int, n: int) -> tuple[np.ndarray, bool]:
    replace = n > n_pop
    return np.sort(rng.choice(n_pop, size=n, replace=replace)), replace


def _decimals(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


def _num(s: str) -> float:
    return float(s.replace("$", "").replace(",", ""))


def _clearly_different(written: str, true: float) -> bool:
    d = _decimals(written)
    return abs(_num(written) - true) > 0.5 * 10.0 ** (-d) + 1e-12


def _wrong(true: float, rng: np.random.Generator) -> float:
    return true * rng.uniform(1.3, 2.0) if true != 0 else rng.uniform(1.0, 2.0)


def plant(
    packet: FactsPacket,
    style: int,
    category: str,
    rng: np.random.Generator,
    all_features: list[str],
    other_ids: list[str],
) -> tuple[str, str]:
    """A memo with exactly one false claim of ``category``; returns (text, detail)."""
    lines = TemplateWriter().lines(packet, style)
    texts = [t for _, _, t in lines]
    c = style_choices(style)
    pc, pv, ps = (3, 2, 3) if c[5] == 0 else (4, 3, 4)
    fac = [(n, i) for n, (kind, i, _) in enumerate(lines) if kind == "factor"]

    if category == "wrong_transaction_id":
        new = next(x for x in other_ids if x != packet.transaction_id)
        texts[0] = texts[0].replace(packet.transaction_id, new)
        return "\n".join(texts), f"id {packet.transaction_id} -> {new}"

    if category == "wrong_direction":
        n, i = fac[int(rng.integers(len(fac)))]
        f = packet.factors[i]
        texts[n] = factor_line(i + 1, f.label, f.value, -f.contribution, c)
        return "\n".join(texts), f"{f.label}: direction flipped"

    if category == "feature_not_in_packet":
        inside = {f.feature for f in packet.factors}
        outside = [x for x in all_features if x not in inside]
        n, i = fac[int(rng.integers(len(fac)))]
        f = packet.factors[i]
        new_label = feature_label(outside[int(rng.integers(len(outside)))])
        texts[n] = factor_line(i + 1, new_label, f.value, f.contribution, c)
        return "\n".join(texts), f"{f.label} -> {new_label} (not in packet)"

    if category == "wrong_feature_name":
        for kk in rng.permutation(len(fac)):
            n, i = fac[int(kk)]
            f = packet.factors[i]
            for j in rng.permutation(len(packet.factors)):
                g = packet.factors[int(j)]
                if g is f:
                    continue
                same = factor_line(i + 1, g.label, g.value, g.contribution, c)
                wrong = factor_line(i + 1, g.label, f.value, f.contribution, c)
                if wrong != same:
                    texts[n] = wrong
                    return "\n".join(texts), f"{f.label}'s numbers attributed to {g.label}"
        raise ValueError("no distinguishable pair of factors")  # pragma: no cover

    if category == "wrong_number":
        target = ["score", "amount", "value", "contribution"][int(rng.integers(4))]
        if target == "score":
            w = f"{_wrong(packet.score, rng):.{ps}f}"
            old = f"{packet.score:.{ps}f}"
            if _clearly_different(w, packet.score) and old in texts[1]:
                texts[1] = texts[1].replace(old, w, 1)
                return "\n".join(texts), f"score {old} -> {w}"
        if target == "amount":
            w = _wrong(packet.amount, rng)
            for old, new in (
                (f"${packet.amount:,.2f}", f"${w:,.2f}"),
                (f"{packet.amount:.2f} USD", f"{w:.2f} USD"),
            ):
                if old in texts[2] and _clearly_different(new.replace(" USD", ""), packet.amount):
                    texts[2] = texts[2].replace(old, new, 1)
                    return "\n".join(texts), f"amount {old} -> {new}"
        n, i = fac[int(rng.integers(len(fac)))]
        f = packet.factors[i]
        if target == "value":
            w = _wrong(f.value, rng)
            line = factor_line(i + 1, f.label, w, f.contribution, c)
            if line != texts[n]:
                texts[n] = line
                return "\n".join(texts), f"{f.label} value {f.value} -> {w:.{pv}f}"
        w = abs(_wrong(f.contribution, rng)) * (1 if f.contribution > 0 else -1)
        texts[n] = factor_line(i + 1, f.label, f.value, w, c)
        return "\n".join(texts), f"{f.label} contribution {f.contribution} -> {w:.{pc}f}"
    raise ValueError(f"unknown category {category!r}")


def embellish(
    text: str,
    packet: FactsPacket,
    style: int,
    rng: np.random.Generator,
    all_features: list[str],
) -> tuple[str, str]:
    """Insert one unbacked claim (a simulated hallucination); returns (text, kind)."""
    lines = text.split("\n")
    kind = ["unverifiable_context", "fabricated_factor", "inflated_score"][int(rng.integers(3))]
    if kind == "unverifiable_context":
        s = HALLUCINATIONS[int(rng.integers(len(HALLUCINATIONS)))].format(
            n=int(rng.integers(2, 15))
        )
        lines.insert(int(rng.integers(1, len(lines) + 1)), s)
    elif kind == "fabricated_factor":
        inside = {f.feature for f in packet.factors}
        outside = [x for x in all_features if x not in inside]
        label = feature_label(outside[int(rng.integers(len(outside)))])
        c = style_choices(style)
        line = factor_line(
            len(packet.factors) + 1,
            label,
            float(rng.integers(0, 4)),
            float(rng.uniform(0.2, 1.5)),
            c,
        )
        lines.insert(len(lines) - 1, line)
    else:
        ps = 3 if style_choices(style)[5] == 0 else 4
        old = f"{packet.score:.{ps}f}"
        new = f"{min(0.999, packet.score + rng.uniform(0.05, 0.3)):.{ps}f}"
        if new == old:
            new = f"{packet.score / 2:.{ps}f}"
        lines[1] = lines[1].replace(old, new, 1)
    return "\n".join(lines), kind


def generate_sets(cfg: dict[str, Any], seed: int = 42) -> dict[str, Any]:
    packets, features = alert_packets(cfg, seed)
    s = cfg["sets"]
    out_dir = resolve(cfg["sets_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    writer = TemplateWriter()
    ids = [p.transaction_id for p in packets]

    rng = np.random.default_rng(int(s["planted_seed"]))
    idx, rep_p = _pick(rng, len(packets), int(s["n_planted"]))
    cats = [CATEGORIES[i % len(CATEGORIES)] for i in range(len(idx))]
    cats = [cats[i] for i in rng.permutation(len(cats))]
    planted = []
    for k, (i, cat) in enumerate(zip(idx, cats, strict=True)):
        style = int(rng.integers(N_STYLES))
        others = [ids[int(j)] for j in rng.permutation(len(ids))[:3]] + [f"txn-{9_999_999 - k:07d}"]
        text, detail = plant(packets[int(i)], style, cat, rng, features, others)
        planted.append(
            {
                "id": f"planted-{k:04d}",
                "category": cat,
                "style": style,
                "detail": detail,
                "packet": packets[int(i)].to_dict(),
                "text": text,
            }
        )

    rng = np.random.default_rng(int(s["grounded_seed"]))
    idx, rep_g = _pick(rng, len(packets), int(s["n_grounded"]))
    grounded = []
    for k, i in enumerate(idx):
        style = int(rng.integers(N_STYLES))
        grounded.append(
            {
                "id": f"grounded-{k:04d}",
                "style": style,
                "packet": packets[int(i)].to_dict(),
                "text": writer.write(packets[int(i)], style=style),
            }
        )

    rng = np.random.default_rng(int(s["embellished_seed"]))
    idx, rep_e = _pick(rng, len(packets), int(s["n_embellished"]))
    embellished = []
    for k, i in enumerate(idx):
        style = int(rng.integers(N_STYLES))
        pk = packets[int(i)]
        text, kind = writer.write(pk, style=style), None
        if rng.random() < float(s["p_embellish"]):
            text, kind = embellish(text, pk, style, rng, features)
        embellished.append(
            {
                "id": f"embellished-{k:04d}",
                "style": style,
                "ungrounded": kind is not None,
                "kind": kind,
                "packet": pk.to_dict(),
                "text": text,
            }
        )

    files = {}
    for name, rows in (
        ("planted.jsonl", planted),
        ("grounded.jsonl", grounded),
        ("embellished.jsonl", embellished),
    ):
        p = out_dir / name
        p.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        files[name] = {"sha256": sha256(p), "rows": len(rows)}
    manifest = {
        "generator": "fraudlab/explain/memo_sets.py",
        "seed": seed,
        "alerts": len(packets),
        "alert_share": cfg["alert_share"],
        "top_k": cfg["top_k"],
        "model": packets[0].model if packets else None,
        "sets": s,
        "sampled_with_replacement": {"planted": rep_p, "grounded": rep_g, "embellished": rep_e},
        "files": files,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest
