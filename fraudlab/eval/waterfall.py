"""Waterfall of PR-AUC inflation by cause, drawn from the M1 results JSON only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

LABELS = {
    "remove_label_copy": "label copy",
    "score_held_out_rows_only": "scored on\ntraining rows",
    "scaler_inside_pipeline": "scaler fit\non all rows",
    "threshold_on_validation": "threshold\non test",
    "time_ordered_split": "random\nsplit",
}


def plot_waterfall(results_json: str | Path, out_path: str | Path) -> dict[str, Any]:
    """Read only ``results_json`` and write the waterfall figure; returns the plotted values."""
    env = json.loads(Path(results_json).read_text())
    metrics = env.get("metrics", {})
    try:
        steps = metrics["ablation"]["value"]
        start = metrics["leaky_pr_auc"]["value"]
        end = metrics["honest_pr_auc"]["value"]
    except KeyError as e:
        raise ValueError(f"{results_json} has no M1 ablation ({e} missing)") from None
    if not steps:
        raise ValueError(f"{results_json} has an empty ablation")
    deltas = [s["delta"] for s in steps]
    names = [LABELS.get(s["fix"], s["fix"]) for s in steps]

    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=120)
    ax.bar(0, start, color="#b5483b")
    level = start
    for i, d in enumerate(deltas, start=1):
        ax.bar(i, -d, bottom=level, color="#d9a441" if d >= 0 else "#5a8f5a")
        ax.text(i, level + 0.01, f"-{d:.3f}" if d >= 0 else f"+{-d:.3f}", ha="center", fontsize=8)
        level -= d
    ax.bar(len(deltas) + 1, end, color="#2f6f9f")
    for x, v in ((0, start), (len(deltas) + 1, end)):
        ax.text(x, v + 0.01, f"{v:.3f}", ha="center", fontsize=9, fontweight="bold")
    ax.set_xticks(range(len(deltas) + 2), ["leaky", *names, "honest"], fontsize=8)
    ax.set_ylabel("PR-AUC")
    ax.set_ylim(0, max(start, end) * 1.12)
    kind = env.get("data_kind", "unknown")
    ax.set_title(f"Where the leaky PR-AUC came from (data_kind={kind})", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, metadata={"Software": None})
    plt.close(fig)
    return {"start": start, "deltas": deltas, "end": end, "labels": ["leaky", *names, "honest"]}
