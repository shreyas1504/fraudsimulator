"""X2: freeze the intent-verifier fixtures (docs/preregistration/x2-firewall.md).

    python experiments/x2_fixtures.py

Writes, once, before any verifier code exists:
- tests/agentguard/x2_firewall/fixtures/planted.jsonl.gz: 500 carts that do NOT match their
  intent (seed 42): 100 each of wrong item class, quantity inflated, merchant swapped,
  currency changed, amount over the intent ceiling.
- tests/agentguard/x2_firewall/fixtures/benign.jsonl.gz: 5,000 carts that DO match their
  intent, with legitimate variation (seed 43): equivalent item names (case, plural, hyphens,
  pack-size suffix, spacing) and unit prices rounded by a few cents, always within the ceiling.

Each line: {"id", "kind", "intent": <intent body>, "cart": <cart body>}. Records come from the
frozen X1 simulator (tag x1-frozen). Never regenerate after the verifier exists.
"""

from __future__ import annotations

import gzip
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.sim import Simulator, load_config  # noqa: E402

OUT = ROOT / "tests" / "agentguard" / "x2_firewall" / "fixtures"
PLANTED_KINDS = (
    "wrong_item_class",
    "quantity_inflated",
    "merchant_swapped",
    "currency_changed",
    "amount_over_ceiling",
)


def _bodies(n: int, seed: int) -> list[tuple[dict, dict]]:
    sessions = Simulator(load_config(), seed=seed).generate(n, benign_only=True)
    return [
        (s.intent.to_dict()["intent"], s.submissions[0].cart.to_dict()["cart"]) for s in sessions
    ]


def _total(cart: dict) -> int:
    return sum(i["quantity"] * i["unit_price_cents"] for i in cart["items"])


def plant(kind: str, intent: dict, cart: dict, rng: random.Random, catalog) -> dict:
    cart = json.loads(json.dumps(cart))
    items = cart["items"]
    k = rng.randrange(len(items))
    if kind == "wrong_item_class":
        # a product from another category, still labelled with the intent's category
        other = [(m, s) for m in catalog if m.category not in intent["categories"] for s in m.skus]
        _m, s = rng.choice(other)
        items[k] = {
            "sku": s.sku,
            "name": s.name,
            "category": items[k]["category"],
            "quantity": items[k]["quantity"],
            "unit_price_cents": min(s.price_cents, items[k]["unit_price_cents"]),
        }
    elif kind == "quantity_inflated":
        items[k]["quantity"] *= rng.randint(2, 5)
    elif kind == "merchant_swapped":
        same = [m.id for m in catalog if m.category in intent["categories"]]
        choices = [x for x in same if x not in intent["merchant_allowlist"]]
        choices = choices or [m.id for m in catalog if m.id not in intent["merchant_allowlist"]]
        cart["merchant_id"] = rng.choice(choices)
    elif kind == "currency_changed":
        cart["currency"] = rng.choice(["EUR", "GBP", "JPY"])
    else:  # amount_over_ceiling
        over = intent["max_amount_cents"] - _total(cart) + rng.randint(1, 5000)
        q = items[k]["quantity"]
        items[k]["unit_price_cents"] += -(-over // q)
    cart["total_cents"] = _total(cart)
    return cart


def vary_name(name: str, rng: random.Random) -> str:
    out = name
    for op in rng.sample(["case", "plural", "hyphen", "suffix", "space"], rng.randint(1, 2)):
        if op == "case":
            out = rng.choice([out.lower(), out.upper(), out.title()])
        elif op == "plural" and not out.lower().endswith("s"):
            out = out + "s"
        elif op == "hyphen":
            out = out.replace("-", " ") if "-" in out else out.replace(" ", "-", 1)
        elif op == "suffix":
            out = out + rng.choice([" (1 pack)", " - standard", " (new)"])
        elif op == "space":
            out = "  " + out.replace(" ", "  ") + " "
    return out


def vary(intent: dict, cart: dict, rng: random.Random) -> dict:
    cart = json.loads(json.dumps(cart))
    for item in cart["items"]:
        if rng.random() < 0.6:
            item["name"] = vary_name(item["name"], rng)
        if rng.random() < 0.3:
            item["unit_price_cents"] = max(0, item["unit_price_cents"] + rng.randint(-50, 50))
    while _total(cart) > intent["max_amount_cents"]:
        for item in cart["items"]:
            item["unit_price_cents"] = max(0, item["unit_price_cents"] - 1)
    cart["total_cents"] = _total(cart)
    return cart


def write(path: Path, rows: list[dict]) -> None:
    data = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows).encode()
    path.write_bytes(gzip.compress(data, mtime=0))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    catalog = [m for m in load_config().merchants if not m.attacker]

    rng = random.Random(42)
    planted = []
    for j, (intent, cart) in enumerate(_bodies(500, seed=42)):
        kind = PLANTED_KINDS[j % len(PLANTED_KINDS)]
        planted.append(
            {
                "id": f"planted-{j:04d}",
                "kind": kind,
                "intent": intent,
                "cart": plant(kind, intent, cart, rng, catalog),
            }
        )

    rng = random.Random(43)
    benign = [
        {
            "id": f"benign-{j:05d}",
            "kind": "benign",
            "intent": intent,
            "cart": vary(intent, cart, rng),
        }
        for j, (intent, cart) in enumerate(_bodies(5000, seed=43))
    ]
    write(OUT / "planted.jsonl.gz", planted)
    write(OUT / "benign.jsonl.gz", benign)
    print(f"x2_fixtures: {len(planted)} planted, {len(benign)} benign -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
