"""X6 feature flags: the lab's upgrades behind AgentGuard's launch-1 interfaces.

A policy's ``upgrades`` section switches each one on (all off by default):

- ``behavior``: L4 scores with the M3 leaderboard winner (XGBoost) instead of the logistic
  model; needs ``l4.model_path`` (an XGBoost JSON model fitted on the X3 development split);
- ``decision``: M4's calibrated three-way policy (isotonic calibrator, then the cheaper of the
  expected-cost rule and the best cut-off pair) instead of the minimal cost policy; needs
  ``decision.calibrator`` and ``decision.three_way``;
- ``intent``: L3's verifier compares the numbers in item names at their written precision, the
  rule M6's grounded memo verifier uses, instead of as text tokens.

Setting ``AGENTGUARD_UPGRADES`` to the path of a JSON/YAML overlay merges that overlay into every
policy that is loaded (relative ``model_path`` values resolve against the overlay's folder). The
X6 experiment writes such an overlay; the X2 and X3 suites are rerun with it.

The upgrades import the lab's packages (``fraudlab``, ``xgboost``), so they need the ``lab``
extra; the launch-1 firewall does not.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
ENV = "AGENTGUARD_UPGRADES"
FLAGS = ("behavior", "decision", "intent")


def flags(doc: dict[str, Any]) -> dict[str, bool]:
    up = doc.get("upgrades") or {}
    return {f: bool(up.get(f, False)) for f in FLAGS}


def enabled(doc: dict[str, Any], name: str) -> bool:
    if name not in FLAGS:
        raise KeyError(f"unknown upgrade {name!r}; known {FLAGS}")
    return flags(doc)[name]


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_overlay(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    over = yaml.safe_load(p.read_text()) or {}
    mp = (over.get("l4") or {}).get("model_path")
    if mp and not Path(mp).is_absolute():
        over["l4"]["model_path"] = str((p.parent / mp).resolve())
    return over


def apply_env_overlay(doc: dict[str, Any]) -> dict[str, Any]:
    """The policy with the ``AGENTGUARD_UPGRADES`` overlay merged in (unchanged if unset)."""
    path = os.environ.get(ENV, "").strip()
    if not path:
        return doc
    return _merge(doc, load_overlay(path))


def missing_artifacts(doc: dict[str, Any]) -> list[str]:
    """What an enabled upgrade needs but the policy does not give."""
    f, out = flags(doc), []
    if f["behavior"] and not (doc.get("l4") or {}).get("model_path"):
        out.append("upgrades.behavior needs l4.model_path")
    dec = doc.get("decision") or {}
    if f["decision"]:
        if not dec.get("calibrator"):
            out.append("upgrades.decision needs decision.calibrator")
        if not dec.get("three_way"):
            out.append("upgrades.decision needs decision.three_way")
    return out
