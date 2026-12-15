"""X2b: the v2 benign-cart fixture for the intent verifier (docs/preregistration/x2b-intent-v2.md).

    python experiments/x2_fixtures_v2.py            # writes the fixture and MANIFEST.json
    python experiments/x2_fixtures_v2.py --check    # recompute and compare with the manifest

5,000 benign carts (seed 44) from the frozen X1 simulator (tag x1-frozen). Allowed variation is
applied to the *item name only*, each in its correct grammatical order:
  1. singular/plural of the head noun (never a pack-size suffix, a number or a unit token),
  2. hyphen/space interchange,
  3. case change,
  4. a pack-size suffix such as "(2 pack)", added after the noun is final,
  5. extra whitespace (last, so it never splits a word);
and unit prices rounded by a few cents, always within the intent's per-payment ceiling.
Fixes the v1 generator bugs (a plural applied after the suffix or onto a trailing number).
Frozen before any verifier change; do not regenerate.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.sim import Simulator, load_config  # noqa: E402

SEED = 44
N = 5000
OUT = ROOT / "tests" / "agentguard" / "fixtures" / "intent_v2"
FIXTURE = OUT / "benign_v2.jsonl.gz"
MANIFEST = OUT / "MANIFEST.json"
CONNECTORS = {"for", "of", "with", "to"}
_WORD = re.compile(r"^[A-Za-z][A-Za-z\-]*$")  # alphabetic words only: never numbers or units


def head_index(words: list[str]) -> int | None:
    """Index of the head noun: the last alphabetic word before any connector ('Meal kit for
    two' -> 'kit'); numbers and unit tokens ('25', '1TB') are never the head."""
    cut = next((i for i, w in enumerate(words) if w.lower() in CONNECTORS and i > 0), len(words))
    for i in range(cut - 1, -1, -1):
        if _WORD.match(words[i]):
            return i
    return None


def pluralize(w: str) -> str:
    low = w.lower()
    if low.endswith(("s", "x", "z", "ch", "sh")):
        return w + "es"
    if low.endswith("y") and len(w) > 1 and low[-2] not in "aeiou":
        return w[:-1] + "ies"
    return w + "s"


def singularize(w: str) -> str | None:
    low = w.lower()
    if low.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if low.endswith("s") and not low.endswith(("ss", "us", "is", "as")) and len(w) > 3:
        return w[:-1]
    return None


def flip_number(name: str) -> str:
    words = name.split(" ")
    i = head_index(words)
    if i is None:
        return name
    single = singularize(words[i])
    words[i] = single if single is not None else pluralize(words[i])
    return " ".join(words)


def vary_name(name: str, rng: random.Random) -> str:
    """Apply a random subset of the allowed variations, always in the pre-registered order."""
    ops = {op for op in ("number", "hyphen", "case", "suffix", "space") if rng.random() < 0.35}
    out = name
    if "number" in ops:
        out = flip_number(out)
    if "hyphen" in ops:
        out = out.replace("-", " ") if "-" in out else out.replace(" ", "-", 1)
    if "case" in ops:
        out = rng.choice([out.lower(), out.upper(), out.title()])
    if "suffix" in ops:
        out = f"{out} ({rng.randint(1, 4)} pack)"
    if "space" in ops:
        out = "  " + out.replace(" ", "  ") + " "
    return out


def _total(cart: dict) -> int:
    return sum(i["quantity"] * i["unit_price_cents"] for i in cart["items"])


def vary_cart(intent: dict, cart: dict, rng: random.Random) -> dict:
    cart = json.loads(json.dumps(cart))
    for item in cart["items"]:
        item["name"] = vary_name(item["name"], rng)
        if rng.random() < 0.3:
            item["unit_price_cents"] = max(0, item["unit_price_cents"] + rng.randint(-50, 50))
    while _total(cart) > intent["max_amount_cents"]:
        for item in cart["items"]:
            item["unit_price_cents"] = max(0, item["unit_price_cents"] - 1)
    cart["total_cents"] = _total(cart)
    return cart


def build(seed: int = SEED, n: int = N) -> bytes:
    rng = random.Random(seed)
    sessions = Simulator(load_config(), seed=seed).generate(n, benign_only=True)
    rows = []
    for j, s in enumerate(sessions):
        intent = s.intent.to_dict()["intent"]
        cart = s.submissions[0].cart.to_dict()["cart"]
        rows.append(
            {
                "id": f"benign-v2-{j:05d}",
                "kind": "benign",
                "intent": intent,
                "cart": vary_cart(intent, cart, rng),
            }
        )
    data = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows).encode()
    return gzip.compress(data, mtime=0)


# ``sha256`` records the .gz bytes as built; those differ between zlib builds, so every check
# compares ``content_sha256`` (the decompressed JSONL) and the other portable fields instead.
BUILD_RECORD = ("sha256",)


def manifest_for(blob: bytes, seed: int = SEED, n: int = N) -> dict:
    return {
        "file": FIXTURE.name,
        "sha256": hashlib.sha256(blob).hexdigest(),
        "content_sha256": hashlib.sha256(gzip.decompress(blob)).hexdigest(),
        "seed": seed,
        "count": n,
        "generator": "experiments/x2_fixtures_v2.py",
        "simulator_tag": "x1-frozen",
        "preregistration": "docs/preregistration/x2b-intent-v2.md",
    }


def portable(man: dict) -> dict:
    """The manifest without the platform-dependent build record."""
    return {k: v for k, v in man.items() if k not in BUILD_RECORD}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    blob = build()
    man = manifest_for(blob)
    if args.check:
        on_disk = json.loads(MANIFEST.read_text())
        same_content = gzip.decompress(FIXTURE.read_bytes()) == gzip.decompress(blob)
        ok = portable(on_disk) == portable(man) and same_content
        print("x2_fixtures_v2: manifest matches" if ok else "x2_fixtures_v2: MISMATCH")
        return 0 if ok else 1
    OUT.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_bytes(blob)
    MANIFEST.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
    print(
        f"x2_fixtures_v2: {man['count']} carts, content_sha256 {man['content_sha256'][:16]} -> {FIXTURE}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
