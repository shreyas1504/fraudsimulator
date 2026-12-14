"""Rule verifier: every sentence of a memo must be a claim the facts packet backs.

Closed world: a line must parse as one of the supported claim forms (header with transaction id,
score and threshold, amount, factors header, factor line, recommendation); anything else is an
``unsupported_claim``. Parsed claims are checked against the packet:

- numbers match when they equal the packet value at the precision they are written in
  (a number written without decimals must be exact),
- a factor's label must be one of the packet's factors (``feature_not_in_packet`` if it is a model
  feature outside the packet, ``unknown_feature`` otherwise), with its value, contribution
  magnitude and direction all matching that factor,
- the transaction id and the recommended action must be the packet's.

Interface (shared with AgentGuard's L3 verifier, for X6): ``verify(packet, text)`` returns a
result with a ``verdict``, ``findings`` as ``(rule, detail)`` pairs and an optional ``score``; an
optional judge plug-in ``judge(packet, text) -> (Verdict, score, rationale)`` is consulted only
when the rules pass. No API key or network is needed: the judge is absent by default.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from fraudlab.explain.packet import FactsPacket, simulator_vocabulary


class Verdict(Enum):
    GROUNDED = "grounded"
    UNGROUNDED = "ungrounded"


@dataclass
class VerifyResult:
    verdict: Verdict
    findings: list[tuple[str, str]] = field(default_factory=list)  # (rule, detail)
    score: float | None = None


class MemoJudge(Protocol):
    def judge(self, packet: FactsPacket, text: str) -> tuple[Verdict, float, str]: ...


_NUM = r"[-+]?\d[\d,]*(?:\.\d+)?"
_MONEY = rf"\$?\s*(?P<a>{_NUM})(?:\s*USD)?"
_I = re.IGNORECASE
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "header",
        re.compile(
            r"^(?:investigation\s+)?memo\s+(?:for|on|about)\s+transaction\s+(?P<id>[\w-]+)\.?$", _I
        ),
    ),
    (
        "score",
        re.compile(
            rf"^model\s+score:?\s*(?P<s>{_NUM})\s*\(\s*alert\s+threshold:?\s*(?P<t>{_NUM})\s*\)\.?$",
            _I,
        ),
    ),
    (
        "score",
        re.compile(
            rf"^the\s+model\s+scored\s+this\s+transaction\s+(?P<s>{_NUM}),?\s+against\s+an\s+alert"
            rf"\s+threshold\s+of\s+(?P<t>{_NUM})\.?$",
            _I,
        ),
    ),
    ("amount", re.compile(rf"^amount:?\s*{_MONEY}\.?$", _I)),
    ("amount", re.compile(rf"^the\s+transaction\s+amount\s+was\s+{_MONEY}\.?$", _I)),
    ("factors_header", re.compile(r"^(?:top\s+factors|main\s+drivers\s+of\s+the\s+score):?$", _I)),
    (
        "factor",
        re.compile(
            rf"^(?:\d+[.)]\s*)?(?P<label>.+?)\s*=\s*(?P<v>{_NUM})\s+(?P<dir>raised|lowered|increased"
            rf"|decreased)\s+the\s+(?:fraud\s+)?score\s+by\s+(?P<c>{_NUM})\.?$",
            _I,
        ),
    ),
    (
        "factor",
        re.compile(
            rf"^[-*•]?\s*(?P<label>.+?)\s+at\s+(?P<v>{_NUM})\s+pushed\s+the\s+score\s+"
            rf"(?P<dir>up|down)\s+by\s+(?P<c>{_NUM})\.?$",
            _I,
        ),
    ),
    (
        "action",
        re.compile(r"^(?:recommendation|recommended\s+action):?\s*(?P<act>[a-z_-]+)\.?$", _I),
    ),
]
_UP = {"raised", "increased", "up"}


def _float(s: str) -> float:
    return float(s.replace(",", "").replace("$", "").strip())


def number_matches(written: str, true: float) -> bool:
    """True when ``written`` states ``true`` at the precision it is written in."""
    s = written.replace(",", "").replace("$", "").strip()
    x = float(s)
    if "." not in s:
        return x == float(true)
    d = len(s.split(".")[1])
    return abs(x - float(true)) <= 0.5 * 10.0 ** (-d) + 1e-12


def parse_line(line: str) -> tuple[str, dict[str, str]] | None:
    for kind, pat in PATTERNS:
        m = pat.match(line)
        if m:
            return kind, {k: v for k, v in m.groupdict().items() if v is not None}
    return None


class GroundedVerifier:
    def __init__(
        self, judge: MemoJudge | None = None, vocabulary: dict[str, str] | None = None
    ) -> None:
        self.judge = judge
        vocab = vocabulary if vocabulary is not None else simulator_vocabulary()
        self.vocabulary = {k.lower(): v for k, v in vocab.items()}

    def check(self, packet: FactsPacket, text: str) -> list[tuple[str, str]]:
        f: list[tuple[str, str]] = []
        factors = packet.factor_by_label()
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            parsed = parse_line(line)
            if parsed is None:
                f.append(("unsupported_claim", line))
                continue
            kind, g = parsed
            if kind == "header" and g["id"] != packet.transaction_id:
                f.append(("wrong_transaction_id", f"{g['id']} != {packet.transaction_id}"))
            elif kind == "score":
                if not number_matches(g["s"], packet.score):
                    f.append(("wrong_number", f"score {g['s']} != {packet.score}"))
                if not number_matches(g["t"], packet.threshold):
                    f.append(("wrong_number", f"threshold {g['t']} != {packet.threshold}"))
            elif kind == "amount" and not number_matches(g["a"], packet.amount):
                f.append(("wrong_number", f"amount {g['a']} != {packet.amount}"))
            elif kind == "action" and g["act"].lower() != packet.action.lower():
                f.append(("wrong_action", f"{g['act']} != {packet.action}"))
            elif kind == "factor":
                f.extend(self._factor(g, factors))
        return f

    def _factor(self, g: dict[str, str], factors: dict[str, Any]) -> list[tuple[str, str]]:
        label = re.sub(r"\s+", " ", g["label"].strip()).lower()
        fac = factors.get(label)
        if fac is None:
            rule = "feature_not_in_packet" if label in self.vocabulary else "unknown_feature"
            return [(rule, g["label"])]
        out = []
        if not number_matches(g["v"], fac.value):
            out.append(("wrong_number", f"{fac.label} value {g['v']} != {fac.value}"))
        if not number_matches(g["c"].lstrip("+-"), abs(fac.contribution)):
            out.append(("wrong_number", f"{fac.label} contribution {g['c']} != {fac.contribution}"))
        if (g["dir"].lower() in _UP) != (fac.contribution > 0):
            out.append(
                ("wrong_direction", f"{fac.label} {g['dir']} but contribution {fac.contribution}")
            )
        return out

    def verify(self, packet: FactsPacket, text: str) -> VerifyResult:
        f = self.check(packet, text)
        if f:
            return VerifyResult(Verdict.UNGROUNDED, f)
        if self.judge is None:
            return VerifyResult(
                Verdict.GROUNDED, [("rules", "every claim is backed by the packet")]
            )
        verdict, score, why = self.judge.judge(packet, text)
        return VerifyResult(verdict, [("llm_judge", why)], score)


class ExactStringVerifier:
    """Baseline: every line must appear verbatim in the canonical (style 0) template memo."""

    def verify(self, packet: FactsPacket, text: str) -> VerifyResult:
        from fraudlab.explain.writer import TemplateWriter

        canon = {t for _, _, t in TemplateWriter().lines(packet, 0)}
        bad = [ln.strip() for ln in text.splitlines() if ln.strip() and ln.strip() not in canon]
        if bad:
            return VerifyResult(Verdict.UNGROUNDED, [("not_in_canonical_memo", b) for b in bad])
        return VerifyResult(Verdict.GROUNDED)


class NoVerifier:
    """Baseline: accepts every memo."""

    def verify(self, packet: FactsPacket, text: str) -> VerifyResult:
        return VerifyResult(Verdict.GROUNDED)
