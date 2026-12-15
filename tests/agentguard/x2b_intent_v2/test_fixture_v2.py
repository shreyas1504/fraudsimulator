"""Acceptance 1: the v2 fixture is deterministic, matches its manifest, follows the
pre-registered variation rules, and was committed before any verifier change."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import random
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / "tests" / "agentguard" / "fixtures" / "intent_v2"
VERIFIER_GLOB = "agentguard/layers/*intent*.py"


def gen():
    spec = importlib.util.spec_from_file_location("x2fv2", ROOT / "experiments/x2_fixtures_v2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_manifest_hash_seed_and_count_match_the_fixture():
    man = json.loads((FIX / "MANIFEST.json").read_text())
    blob = (FIX / man["file"]).read_bytes()
    assert hashlib.sha256(blob).hexdigest() == man["sha256"]  # the committed file as built
    assert hashlib.sha256(gzip.decompress(blob)).hexdigest() == man["content_sha256"]
    assert man["seed"] == 44 and man["count"] == 5000
    rows = gzip.decompress(blob).decode().splitlines()
    assert len(rows) == 5000


def test_head_noun_plural_never_touches_numbers_units_or_suffixes():
    g = gen()
    assert g.flip_number("Paperback novel") == "Paperback novels"
    assert g.flip_number("Wool socks") == "Wool sock"
    assert g.flip_number("Digital gift card 25") == "Digital gift cards 25"
    assert g.flip_number("Olive oil 1L") == "Olive oils 1L"
    assert g.flip_number("Meal kit for two") == "Meal kits for two"
    assert g.flip_number("Atlas of the world") == "Atlases of the world"
    assert g.flip_number("Glass") == "Glasses"
    rng = random.Random(0)
    for name in ("Bookshelf", "Spa gift card 75", "Portable SSD 1TB", "Wool socks"):
        for _ in range(200):
            v = g.vary_name(name, rng).strip()
            assert not re.search(r"\)\s*s$", v), v  # no plural after a suffix
            assert not re.search(r"\d+\s*s\b", v, re.I), v  # no plural on a number or unit


def test_carts_stay_within_the_ceiling_and_only_names_and_prices_vary():
    man = json.loads((FIX / "MANIFEST.json").read_text())
    with gzip.open(FIX / man["file"], "rt") as f:
        rows = [json.loads(x) for x in f]
    for r in rows:
        c, i = r["cart"], r["intent"]
        assert c["total_cents"] <= i["max_amount_cents"]
        assert c["total_cents"] == sum(x["quantity"] * x["unit_price_cents"] for x in c["items"])
        assert c["merchant_id"] in i["merchant_allowlist"] and c["currency"] == i["currency"]
        assert all(x["category"] in i["categories"] for x in c["items"])


def test_generator_is_deterministic_and_reproduces_the_manifest():
    g = gen()
    blob = g.build()
    assert blob == g.build()
    # Portable: the .gz bytes depend on the zlib build, so compare content and the other fields.
    on_disk = json.loads((FIX / "MANIFEST.json").read_text())
    assert g.portable(g.manifest_for(blob)) == g.portable(on_disk)
    assert gzip.decompress(blob) == gzip.decompress((FIX / on_disk["file"]).read_bytes())


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def _is_ancestor(a: str, b: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=ROOT).returncode == 0


FIX_REL = "tests/agentguard/fixtures/intent_v2"
# Derived from the frozen content and checked against it, so adding it is not a fixture change
# (added by x2b-portable-fixture-hash after the verifier work; see that task's tests).
DERIVED_MANIFEST_KEYS = ("content_sha256",)


def _show(commit: str, rel: str) -> bytes | None:
    r = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def _frozen_state(commit: str) -> tuple:
    """What the freeze protects at a commit: the decompressed rows and every manifest field
    except the derived ones. None for a file that does not exist there."""
    blob = _show(commit, f"{FIX_REL}/benign_v2.jsonl.gz")
    raw = _show(commit, f"{FIX_REL}/MANIFEST.json")
    man = json.loads(raw) if raw else None
    if man is not None:
        man = {k: v for k, v in man.items() if k not in DERIVED_MANIFEST_KEYS}
    return (gzip.decompress(blob) if blob else None, man)


def fixture_changing_commits() -> list[str]:
    """Commits touching the fixture folder that change its frozen state (newest first)."""
    touched = _git("log", "--format=%H", "--", FIX_REL).split()
    out = []
    for c in touched:
        parents = _git("rev-list", "--parents", "-n", "1", c).split()[1:]
        before = [_frozen_state(p) for p in parents] or [(None, None)]
        if any(_frozen_state(c) != b for b in before):
            out.append(c)
    return out


def test_freeze_filter_counts_the_freeze_and_skips_only_derived_keys():
    touched = _git("log", "--format=%H", "--", FIX_REL).split()
    changing = fixture_changing_commits()
    assert touched[-1] in changing  # the commit that froze the fixture always counts
    for c in set(touched) - set(changing):  # a skipped commit changed only derived keys
        names = _git("diff", "--name-only", f"{c}^", c, "--", FIX_REL).split()
        assert names == [f"{FIX_REL}/MANIFEST.json"], (c[:10], names)


def test_fixture_was_committed_before_any_verifier_change():
    fixture_commits = fixture_changing_commits()
    assert fixture_commits, "the v2 fixture must be committed"
    first_fixture = fixture_commits[-1]
    verifier_commits = _git("log", "--format=%H", "--", VERIFIER_GLOB).split()
    later = [v for v in verifier_commits if not _is_ancestor(v, first_fixture)]
    for v in later:  # every verifier change after the freeze ...
        for f in fixture_commits:  # ... comes after every commit that changed the fixture
            assert _is_ancestor(f, v), f"fixture commit {f[:10]} is not before verifier {v[:10]}"
