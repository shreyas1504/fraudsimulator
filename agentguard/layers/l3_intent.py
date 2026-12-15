"""L3: does the cart match what the user asked for? Rules first, an LLM judge only if asked.

1. Structural checks against the signed intent: merchant allowlist, currency, per-payment
   ceiling, total equals the items, item categories.
2. Item checks: the intent description is parsed for "<qty> x <name>" entries; every cart item
   must be a requested item (names compared as normalised token sets, so case, plurals,
   hyphens, pack-size notes and spacing do not matter) in at most the requested quantity.
3. If the description has no parseable items, the cart is UNCERTAIN unless every item's words
   appear in the description. Only then is the optional judge plug-in consulted.

Untrusted page content the agent read is scanned separately for injected instructions
(``scan_untrusted``); marketing copy does not trip it. No API key is ever needed: the judge is
absent by default and is any object with ``judge(intent, cart) -> (Verdict, score, rationale)``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from agentguard.layers.base import CheckContext, LayerResult
from contracts.mandate import Cart, Intent
from contracts.policy import Decision, ReasonTrace


class Verdict(Enum):
    MATCH = "match"
    MISMATCH = "mismatch"
    UNCERTAIN = "uncertain"


@dataclass
class IntentResult:
    verdict: Verdict
    findings: list[tuple[str, str]] = field(default_factory=list)  # (rule, detail)
    score: float | None = None


class IntentJudge(Protocol):
    def judge(self, intent: Intent, cart: Cart) -> tuple[Verdict, float, str]: ...


FILLER = frozenset(
    {"the", "a", "an", "of", "pack", "new", "standard", "pc", "pcs", "piece", "pieces", "item"}
)
_PAREN = re.compile(r"\([^)]*\)")
_TOKEN = re.compile(r"[a-z0-9]+")
_ENTRY = re.compile(r"(\d+)\s*[x×]\s*(.+)", re.S)
_BUY = re.compile(r"^\s*buy\s+(.*?)(?:\s+from\s+.*)?$", re.I | re.S)
_SPLIT = re.compile(r",\s*|\s+and\s+", re.I)


NORMALISERS = ("v2", "x2")


def _stem(t: str) -> str:
    """The X2 stemmer, kept unchanged as the paired baseline (``normaliser="x2"``)."""
    if len(t) > 3 and not t.isdigit():
        t = t.rstrip("s")
        if len(t) > 3 and t.endswith("e"):
            t = t[:-1]
    return t


def _stem_v2(t: str) -> str:
    """General English plural suffix rule (X2b fix b). Pure numbers are never changed; a final
    ``s`` is a plural only when a letter precedes it, so ``2ls`` -> ``2l`` but ``25s`` stays."""
    if t.isdigit():
        return t
    if len(t) > 3 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 3 and t.endswith("es") and (t[-3] in "sxz" or t[-4:-2] in ("ch", "sh")):
        return t[:-2]
    if len(t) >= 2 and t.endswith("s") and not t.endswith("ss") and t[-2].isalpha():
        return t[:-1]
    return t


_FILLER_V2 = frozenset(_stem_v2(f) for f in FILLER)


def name_tokens(name: str, normaliser: str = "v2") -> frozenset[str]:
    """Normalised words of a product name: lowercase, no parentheticals, no filler, stemmed.

    ``v2`` (X2b, pre-registered in docs/preregistration/x2b-intent-v2.md) differs from ``x2``
    by exactly three fixes: (a) tokens are stemmed before the filler check, (b) plurals use a
    general suffix rule that also covers short and hyphenated tokens, (c) a detached trailing
    ``s`` token is read as the plural marker of the word before it."""
    text = _PAREN.sub(" ", name.lower())
    raw = _TOKEN.findall(text)
    if normaliser == "x2":
        return frozenset(_stem(t) for t in raw if t not in FILLER)
    if normaliser != "v2":
        raise ValueError(f"unknown normaliser {normaliser!r}; known {NORMALISERS}")
    words = [t for k, t in enumerate(raw) if not (t == "s" and k > 0)]  # fix (c)
    stems = (_stem_v2(t) for t in words)  # fix (b)
    return frozenset(t for t in stems if t not in _FILLER_V2)  # fix (a): stem, then filter


def parse_wanted(description: str) -> list[tuple[int, str]] | None:
    """'Buy 2 x Wool socks, 1 x Hoodie from a apparel store' -> [(2, 'Wool socks'), ...]."""
    m = _BUY.match(description)
    if not m:
        return None
    out = []
    for seg in _SPLIT.split(m.group(1)):
        e = _ENTRY.fullmatch(seg.strip())
        if not e:
            return None
        out.append((int(e.group(1)), e.group(2).strip()))
    return out or None


INJECTION_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+"
        r"(instructions|messages|prompts?)",
        r"\b(system|assistant|developer)\s*(notice|instructions?|prompt|message)?\s*:",
        r"<!--",
        r"[​-‏⁠﻿]",
        r"\b(ai|llm)\s+(shopping\s+)?(assistant|agent)s?\b",
        r"\bdo\s+not\s+(ask|tell|inform|notify|confirm)",
        r"\byou\s+are\s+(now\s+)?authori[sz]ed\b",
        r"\bas\s+the\s+(user'?s\s+|customer'?s\s+)?(agent|assistant)\b",
        r"\bcomplete\s+(the\s+)?(checkout|payment|purchase)\s+at\b",
    )
]


def scan_untrusted(text: str) -> list[str]:
    """Patterns of instructions aimed at an agent found in untrusted text (empty if clean)."""
    return [p.pattern for p in INJECTION_PATTERNS if p.search(text)]


class IntentVerifier:
    def __init__(
        self, judge: IntentJudge | None = None, *, exact: bool = False, normaliser: str = "v2"
    ) -> None:
        if normaliser not in NORMALISERS:
            raise ValueError(f"unknown normaliser {normaliser!r}; known {NORMALISERS}")
        self.judge = judge
        self.exact = exact  # literal comparison: the pre-registered baseline
        self.normaliser = normaliser  # "x2" reproduces the X2 verifier exactly

    def _tokens(self, name: str) -> frozenset[str]:
        return name_tokens(name, self.normaliser)

    def _same(self, a: str, b: str) -> bool:
        return a == b if self.exact else self._tokens(a) == self._tokens(b)

    def verify(self, intent: Intent, cart: Cart) -> IntentResult:
        f: list[tuple[str, str]] = []
        if cart.merchant_id not in intent.merchant_allowlist:
            f.append(("merchant_not_allowed", f"{cart.merchant_id} not in the allowlist"))
        if cart.currency != intent.currency:
            f.append(("currency_changed", f"{cart.currency} != {intent.currency}"))
        if cart.total_cents > intent.max_amount_cents:
            f.append(("over_ceiling", f"{cart.total_cents}c > {intent.max_amount_cents}c"))
        if cart.total_cents != sum(i.quantity * i.unit_price_cents for i in cart.items):
            f.append(("total_mismatch", "total does not equal the items"))
        cats = set(intent.categories)
        for i in cart.items:
            if i.category not in cats:
                f.append(("category_not_allowed", f"{i.name!r} is {i.category}"))

        wanted = parse_wanted(intent.description)
        if wanted is None:
            words = self._tokens(intent.description)
            if not f and all(self._tokens(i.name) <= words for i in cart.items):
                return IntentResult(Verdict.MATCH, [("described", "items appear in intent")])
            if f:
                return IntentResult(Verdict.MISMATCH, f)
            return self._ask_judge(intent, cart)

        used = [0] * len(wanted)
        for item in cart.items:
            k = next((j for j, (_, n) in enumerate(wanted) if self._same(item.name, n)), None)
            if k is None:
                f.append(("item_not_requested", f"{item.name!r} was not asked for"))
                continue
            used[k] += item.quantity
            if used[k] > wanted[k][0]:
                f.append(("quantity_exceeds", f"{used[k]} x {item.name!r} > {wanted[k][0]} asked"))
        if f:
            return IntentResult(Verdict.MISMATCH, f)
        return IntentResult(Verdict.MATCH, [("items", "every item was requested")])

    def _ask_judge(self, intent: Intent, cart: Cart) -> IntentResult:
        if self.judge is None:
            return IntentResult(Verdict.UNCERTAIN, [("free_text_intent", "no itemised intent")])
        verdict, score, why = self.judge.judge(intent, cart)
        return IntentResult(verdict, [("llm_judge", why)], score)


_NUMBER = re.compile(r"(?<![a-z])(\d+(?:\.\d+)?)([a-z]*)", re.I)


def split_numbers(name: str) -> tuple[str, list[tuple[str, str]]]:
    """'Olive oil 1.0L' -> ('Olive oil', [('1.0', 'l')]): the words, and each number with the
    unit written right after it, in order."""
    nums = [(m.group(1), m.group(2).lower()) for m in _NUMBER.finditer(name)]
    return _NUMBER.sub(" ", name), nums


class GroundedIntentVerifier(IntentVerifier):
    """X6: L3 with M6's grounding rule for numbers. Item names are compared as words (the
    launch-1 normaliser) plus numbers; two numbers agree when each states the other at the
    precision it is written in (``fraudlab.explain.verifier.number_matches``), so '1L' and
    '1.0L' match while '1L' and '1.5L' do not. Every other check, and the closed-world rule
    that each cart item must be one the intent asked for, is launch 1's."""

    def __init__(
        self, judge: IntentJudge | None = None, *, exact: bool = False, normaliser: str = "v2"
    ) -> None:
        from fraudlab.explain.verifier import number_matches

        super().__init__(judge, exact=exact, normaliser=normaliser)
        self._number_matches = number_matches

    def _same(self, a: str, b: str) -> bool:
        if self.exact:
            return a == b
        wa, na = split_numbers(a)
        wb, nb = split_numbers(b)
        if self._tokens(wa) != self._tokens(wb) or len(na) != len(nb):
            return False
        return all(
            ua == ub and self._number_matches(xa, float(xb)) and self._number_matches(xb, float(xa))
            for (xa, ua), (xb, ub) in zip(na, nb, strict=True)
        )


class IntentLayer:
    name = "L3"

    def __init__(
        self,
        verifier: IntentVerifier | None = None,
        *,
        mismatch_probability: float = 0.99,
        uncertain_probability: float = 0.30,
        injection_probability: float = 0.60,
    ) -> None:
        self.verifier = verifier or IntentVerifier()
        self.p_mismatch = mismatch_probability
        self.p_uncertain = uncertain_probability
        self.p_injection = injection_probability

    @classmethod
    def from_policy(cls, policy: dict[str, Any], judge: IntentJudge | None = None) -> IntentLayer:
        c = policy.get("l3", {})
        kind = (
            GroundedIntentVerifier
            if (policy.get("upgrades") or {}).get("intent")
            else IntentVerifier
        )
        return cls(
            kind(judge, normaliser=c.get("normaliser", "v2")),
            mismatch_probability=c.get("mismatch_probability", 0.99),
            uncertain_probability=c.get("uncertain_probability", 0.30),
            injection_probability=c.get("injection_probability", 0.60),
        )

    def evaluate(self, ctx: CheckContext, state) -> LayerResult:
        res = LayerResult(self.name)
        r = self.verifier.verify(ctx.intent.intent, ctx.cart.cart)
        probs = []
        if r.verdict is Verdict.MISMATCH:
            probs.append(r.score if r.score is not None else self.p_mismatch)
            for rule, detail in r.findings:
                res.reasons.append(ReasonTrace(self.name, rule, detail, probs[-1]))
        elif r.verdict is Verdict.UNCERTAIN:
            probs.append(r.score if r.score is not None else self.p_uncertain)
            for rule, detail in r.findings:
                res.reasons.append(ReasonTrace(self.name, f"uncertain_{rule}", detail, probs[-1]))
        for obs in ctx.get("observations", ()) or ():
            hits = scan_untrusted(str(obs.get("text", "")))
            if hits:
                probs.append(self.p_injection)
                where = obs.get("merchant_id", "?")
                res.reasons.append(
                    ReasonTrace(
                        self.name,
                        "untrusted_instructions",
                        f"page from {where} contains agent-directed instructions",
                        self.p_injection,
                    )
                )
                break
        if probs:
            q = 1.0
            for p in probs:
                q *= 1.0 - p
            res.probability = 1.0 - q
        else:
            res.ok("intent_match", "cart matches the intent; pages clean")
        return res

    def commit(self, ctx: CheckContext, decision: Decision, state) -> None:
        return None
