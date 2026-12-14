"""Memo writers. The default is a template that states only what the facts packet holds.

The template has ``N_STYLES`` phrasings (header, score, amount, factor lines, number precision,
recommendation), so grounded memos are not one fixed string. An LLM writer is an optional
plug-in: any callable ``prompt -> text`` supplied by the caller. No API key is read and no network
library is imported here; without a plug-in the template is used.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import numpy as np

from fraudlab.explain.packet import FactsPacket

# radix of each style choice: header, score, amount, factors header, factor line, precision, action
_RADIX = (2, 2, 2, 2, 2, 2, 2)
N_STYLES = int(np.prod(_RADIX))

Line = tuple[str, int, str]  # (kind, factor index or -1, text)


def style_choices(style: int) -> tuple[int, ...]:
    out = []
    for r in _RADIX:
        out.append(style % r)
        style //= r
    return tuple(out)


def fmt_value(v: float, p: int) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.{p}f}"


def fmt_money(a: float, style: int) -> str:
    return f"${a:,.2f}" if style == 0 else f"{a:.2f} USD"


def factor_line(i: int, label: str, value: float, contribution: float, c: tuple[int, ...]) -> str:
    """One factor sentence in the style's phrasing and precision."""
    pc, pv = (3, 2) if c[5] == 0 else (4, 3)
    mag = f"{abs(contribution):.{pc}f}"
    val = fmt_value(value, pv)
    up = contribution > 0
    if c[4] == 0:
        return f"{i}. {label} = {val} {'raised' if up else 'lowered'} the fraud score by {mag}."
    return f"- {label} at {val} pushed the score {'up' if up else 'down'} by {mag}."


class TemplateWriter:
    name = "template"

    def lines(self, packet: FactsPacket, style: int = 0) -> list[Line]:
        c = style_choices(style)
        ps = 3 if c[5] == 0 else 4
        out: list[Line] = [
            (
                "header",
                -1,
                f"Investigation memo for transaction {packet.transaction_id}."
                if c[0] == 0
                else f"Memo on transaction {packet.transaction_id}.",
            ),
            (
                "score",
                -1,
                f"Model score: {packet.score:.{ps}f} (alert threshold {packet.threshold:.{ps}f})."
                if c[1] == 0
                else f"The model scored this transaction {packet.score:.{ps}f}, against an alert "
                f"threshold of {packet.threshold:.{ps}f}.",
            ),
            (
                "amount",
                -1,
                f"Amount: {fmt_money(packet.amount, 0)}."
                if c[2] == 0
                else f"The transaction amount was {fmt_money(packet.amount, 1)}.",
            ),
            ("factors_header", -1, "Top factors:" if c[3] == 0 else "Main drivers of the score:"),
        ]
        for i, f in enumerate(packet.factors):
            out.append(("factor", i, factor_line(i + 1, f.label, f.value, f.contribution, c)))
        out.append(
            (
                "action",
                -1,
                f"Recommendation: {packet.action}."
                if c[6] == 0
                else f"Recommended action: {packet.action}.",
            )
        )
        return out

    def write(self, packet: FactsPacket, style: int | None = None, seed: int | None = None) -> str:
        if style is None:
            style = int(np.random.default_rng(seed).integers(N_STYLES))
        return "\n".join(t for _, _, t in self.lines(packet, style))


PROMPT = (
    "Write a short fraud investigation memo using ONLY the facts in this JSON packet. Do not add "
    "any claim, number or feature that is not in the packet.\n\nPacket:\n{packet}\n"
)


class LLMWriter:
    """Optional plug-in: ``llm`` is any callable prompt -> text the caller wires up."""

    name = "llm"

    def __init__(self, llm: Callable[[str], str]) -> None:
        self.llm = llm

    def write(self, packet: FactsPacket, **_: Any) -> str:
        return self.llm(PROMPT.format(packet=json.dumps(packet.to_dict(), indent=1)))


def make_writer(llm: Callable[[str], str] | None = None) -> TemplateWriter | LLMWriter:
    """The template unless the caller supplies an LLM callable; no key is ever read or needed."""
    return TemplateWriter() if llm is None else LLMWriter(llm)


def write_grounded_memo(
    packet: FactsPacket,
    llm: Callable[[str], str] | None = None,
    verifier: Any = None,
) -> tuple[str, str, Any]:
    """Write a memo and verify it; an LLM draft that fails falls back to the template.

    Returns (text, writer used: "template" | "llm" | "template_fallback", verification result).
    """
    from fraudlab.explain.verifier import GroundedVerifier

    v = verifier or GroundedVerifier()
    writer = make_writer(llm)
    if isinstance(writer, TemplateWriter):
        text = writer.write(packet, style=0)
        return text, "template", v.verify(packet, text)
    draft = writer.write(packet)
    result = v.verify(packet, draft)
    if result.verdict.value == "grounded":
        return draft, "llm", result
    text = TemplateWriter().write(packet, style=0)
    return text, "template_fallback", v.verify(packet, text)
