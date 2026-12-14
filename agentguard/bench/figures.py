"""X3 figures drawn from the results JSON only: the ablation heatmap and the evasion curves.

``python -m agentguard.bench.figures`` reads ``results/agentguard/x3_eval.json`` and
``results/agentguard/x3_adaptive.json`` and writes plain SVG next to them. No plotting library
is needed and the output is byte-deterministic, so a test can regenerate and compare it.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path
from typing import Any

from contracts.events import ATTACK_TYPES

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "agentguard"
HEATMAP = RESULTS / "figures" / "x3_heatmap.svg"
EVASION = RESULTS / "figures" / "x3_evasion.svg"

# Okabe-Ito: distinguishable with the common colour-vision deficiencies.
PALETTE = ("#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#000000")
FONT = "font-family='Helvetica, Arial, sans-serif'"


def _t(x: float, y: float, s: str, size: int = 12, anchor: str = "start", extra: str = "") -> str:
    return (
        f"<text x='{x:.1f}' y='{y:.1f}' font-size='{size}' text-anchor='{anchor}' {FONT}"
        f"{' ' + extra if extra else ''}>{escape(s)}</text>"
    )


def _blue(v: float) -> str:
    """Sequential ramp from near-white (0) to dark blue (1)."""
    v = min(1.0, max(0.0, v))
    lo, hi = (247, 251, 255), (8, 48, 107)
    r, g, b = (round(a + (c - a) * v) for a, c in zip(lo, hi, strict=True))
    return f"#{r:02x}{g:02x}{b:02x}"


def heatmap_svg(rows: Mapping[str, Mapping[str, float]], title: str) -> str:
    """``rows``: configuration -> attack type -> catch rate."""
    names = list(rows)
    cw, ch, left, top = 92, 30, 150, 120
    width, height = left + cw * (len(ATTACK_TYPES) + 1) + 20, top + ch * len(names) + 40
    out = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
        f"viewBox='0 0 {width} {height}'>",
        f"<rect width='{width}' height='{height}' fill='white'/>",
        _t(10, 22, title, 15, extra="font-weight='bold'"),
    ]
    cols = [*ATTACK_TYPES, "macro"]
    for j, c in enumerate(cols):
        x = left + cw * j + cw / 2
        out.append(_t(x, top - 8, c, 11, "start", f"transform='rotate(-35 {x:.1f} {top - 8})'"))
    for i, n in enumerate(names):
        y = top + ch * i
        out.append(_t(left - 8, y + ch / 2 + 4, n, 12, "end"))
        vals = [rows[n].get(t) for t in ATTACK_TYPES]
        known = [v for v in vals if v is not None]
        vals.append(sum(known) / len(known) if known else None)
        for j, v in enumerate(vals):
            x = left + cw * j
            fill = "#eeeeee" if v is None else _blue(v)
            out.append(f"<rect x='{x}' y='{y}' width='{cw - 2}' height='{ch - 2}' fill='{fill}'/>")
            label = "n/a" if v is None else f"{v:.2f}"
            ink = "white" if v is not None and v > 0.55 else "#222222"
            out.append(_t(x + cw / 2 - 1, y + ch / 2 + 3, label, 11, "middle", f"fill='{ink}'"))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def curves_svg(
    before: Mapping[str, Mapping[str, float]],
    after: Mapping[str, Mapping[str, float]],
    budgets: Sequence[int],
    title: str,
) -> str:
    """Evasion rate against query budget (log x), solid before and dashed after hardening."""
    w, h, left, top, pw, ph = 760, 420, 60, 40, 470, 320
    lx = [math.log10(b) for b in budgets]
    x0, x1 = min(lx), max(lx)

    def px(b: int) -> float:
        return left + (math.log10(b) - x0) / ((x1 - x0) or 1.0) * pw

    def py(v: float) -> float:
        return top + ph - v * ph

    out = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}'>",
        f"<rect width='{w}' height='{h}' fill='white'/>",
        _t(10, 22, title, 15, extra="font-weight='bold'"),
        f"<line x1='{left}' y1='{top + ph}' x2='{left + pw}' y2='{top + ph}' stroke='#888888'/>",
        f"<line x1='{left}' y1='{top}' x2='{left}' y2='{top + ph}' stroke='#888888'/>",
    ]
    for v in (0.0, 0.25, 0.5, 0.75, 1.0):
        out.append(
            f"<line x1='{left}' y1='{py(v):.1f}' x2='{left + pw}' y2='{py(v):.1f}' "
            "stroke='#eeeeee'/>"
        )
        out.append(_t(left - 6, py(v) + 4, f"{v:.2f}", 10, "end"))
    for b in budgets:
        out.append(_t(px(b), top + ph + 16, str(b), 10, "middle"))
    out.append(_t(left + pw / 2, top + ph + 34, "attacker query budget (log scale)", 11, "middle"))
    out.append(
        _t(
            14,
            top + ph / 2,
            "evasion rate",
            11,
            "middle",
            f"transform='rotate(-90 14 {top + ph / 2:.1f})'",
        )
    )
    for k, t in enumerate(ATTACK_TYPES):
        color = PALETTE[k % len(PALETTE)]
        for series, dash in ((before, ""), (after, " stroke-dasharray='5,4'")):
            if t not in series:
                continue
            pts = " ".join(f"{px(b):.1f},{py(series[t][str(b)]):.1f}" for b in budgets)
            out.append(
                f"<polyline points='{pts}' fill='none' stroke='{color}' stroke-width='2'{dash}/>"
            )
        ly = top + 14 + 18 * k
        out.append(
            f"<line x1='{left + pw + 20}' y1='{ly}' x2='{left + pw + 44}' y2='{ly}' "
            f"stroke='{color}' stroke-width='2'/>"
        )
        out.append(_t(left + pw + 50, ly + 4, t, 11))
    ly = top + 14 + 18 * len(ATTACK_TYPES) + 10
    out.append(_t(left + pw + 20, ly, "solid: before hardening", 10))
    out.append(_t(left + pw + 20, ly + 14, "dashed: after hardening", 10))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def ablation_rows(eval_results: Mapping[str, Any]) -> dict[str, dict[str, float]]:
    abl = eval_results["metrics"]["ablation"]["value"]
    return {
        name: {t: v["value"] for t, v in res["per_attack"].items()} for name, res in abl.items()
    }


def render(
    eval_path: Path = RESULTS / "x3_eval.json",
    adaptive_path: Path | None = RESULTS / "x3_adaptive.json",
    heatmap: Path | None = None,
    evasion: Path | None = None,
) -> list[Path]:
    heatmap, evasion = Path(heatmap or HEATMAP), Path(evasion or EVASION)
    written: list[Path] = []
    ev = json.loads(Path(eval_path).read_text())
    heatmap.parent.mkdir(parents=True, exist_ok=True)
    heatmap.write_text(
        heatmap_svg(ablation_rows(ev), "X3: catch rate per attack type and configuration (eval)")
    )
    written.append(heatmap)
    if adaptive_path is not None and Path(adaptive_path).exists():
        ad = json.loads(Path(adaptive_path).read_text())["metrics"]
        evasion.write_text(
            curves_svg(
                ad["evasion_before"]["value"],
                ad["evasion_after"]["value"],
                ad["budgets"]["value"],
                "X3: adaptive-attacker evasion vs query budget",
            )
        )
        written.append(evasion)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--eval", type=Path, default=RESULTS / "x3_eval.json")
    ap.add_argument("--adaptive", type=Path, default=RESULTS / "x3_adaptive.json")
    args = ap.parse_args(argv)
    for p in render(args.eval, args.adaptive):
        print(f"figures: wrote {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
