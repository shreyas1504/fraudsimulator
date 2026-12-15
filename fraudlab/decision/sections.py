"""Shared helpers for M4 runs on other data (m4-real-data).

``configs/lab/m4_real.yaml`` holds one section per experiment (``decision``, ``conformal``). Each
section names its registered config as ``base`` and only adds the experiment name; the top-level
keys (task, M3 file, datasets, manifest) replace the base's. So no registered value is retyped.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
SECTIONS = ("decision", "conformal")


def merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def section_config(raw: dict[str, Any], section: str) -> dict[str, Any]:
    """The config of one experiment: a plain config as is, or its section of a multi-run config."""
    if section not in raw:
        return raw
    sec = dict(raw[section])
    base = yaml.safe_load(_resolve(sec.pop("base")).read_text())
    shared = {k: v for k, v in raw.items() if k not in SECTIONS}
    return merge(merge(base, shared), sec)


def winner_train_rows(
    tr: np.ndarray, y: np.ndarray, m3_entry: dict[str, Any]
) -> tuple[np.ndarray, dict[str, Any] | None]:
    """The training rows M3 fitted its winner on: all of them, or M3's recorded subsample (A1)."""
    rule = m3_entry.get("train_subsample_rule") if m3_entry.get("trained_on_subsample") else None
    if not rule:
        return tr, None
    from fraudlab.data.paysim import subsample_train

    return subsample_train(tr, y, rule["legit_per_fraud"], rule["seed"]), dict(rule)


def load_pinned(name: str, cfg: dict[str, Any], seed: int):
    """``load_dataset``, with a file that has no pin yet skipped (a pin mismatch still raises)."""
    from fraudlab.eval.leaderboard import load_dataset

    try:
        return load_dataset(name, cfg, seed)
    except ValueError as e:
        if "not pinned" not in str(e):
            raise
        return None, "skipped: " + str(e).replace(f"{ROOT}/", "")


def real_part_fields(
    ds: Any, cfg: dict[str, Any], train_rows: int, rule: dict[str, Any] | None
) -> dict[str, Any]:
    """Extra fields of a dataset part in a run on pinned files (none in the simulator runs)."""
    if not cfg.get("manifest_path"):
        return {}
    return {
        "data_kind": ds.data_kind,
        "input_file": ds.input_file,
        "model_source": str(cfg["m3_results"]),
        "train_rows": int(train_rows),
        "train_subsample_rule": rule,
    }
