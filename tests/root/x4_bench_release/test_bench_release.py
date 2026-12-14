"""X4 AgentPay-Bench v1.0 release: packaging, scoring reproduces the published numbers,
dataset card and licence, checksums, and the attack-pack contribution guide."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from agentguard.bench.generate import load_eval_config, read_split  # noqa: E402
from agentguard.bench.score import labels_from_sessions, read_decisions, score  # noqa: E402
from scripts.package_bench import (  # noqa: E402
    build_release,
    validate_pack,
    verify_release,
)

X3 = json.loads((ROOT / "results" / "agentguard" / "x3_eval.json").read_text())["metrics"]
PUBLISHED_MANIFEST = json.loads(
    (ROOT / "results" / "agentguard" / "agentpay_bench_manifest.json").read_text()
)
EXAMPLE_PACK = ROOT / "docs" / "bench" / "example_pack" / "ghost_addon.py"


@pytest.fixture(scope="module")
def release(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("rel") / "agentpay-bench"
    build_release(out)
    return out


# ------------------------------------------------------------------ contents


def test_release_has_every_expected_file(release):
    for name in (
        "README.md",
        "LICENSE-DATA",
        "CITATION.cff",
        "MANIFEST.json",
        "SHA256SUMS",
        "CONTRIBUTING_ATTACKS.md",
        "expected_scores.json",
        "data/dev.jsonl.gz",
        "data/cal.jsonl.gz",
        "data/eval.jsonl.gz",
        "baseline/full_firewall_eval_decisions.jsonl.gz",
        "example_pack/ghost_addon.py",
    ):
        assert (release / name).is_file(), name


def test_streams_match_the_published_manifest(release):
    man = json.loads((release / "MANIFEST.json").read_text())
    for split, entry in PUBLISHED_MANIFEST["splits"].items():
        assert man["splits"][split]["stream_hash"] == entry["stream_hash"], split
    assert man["master_seed"] == PUBLISHED_MANIFEST["master_seed"]


# ------------------------------------------------------------------ scoring reproduces the numbers


def test_scoring_the_packaged_dataset_reproduces_the_published_x3_numbers(release):
    cfg = load_eval_config()
    labels = labels_from_sessions(read_split(release / "data" / "eval.jsonl.gz"))
    out = score(
        labels,
        read_decisions(release / "baseline" / "full_firewall_eval_decisions.jsonl.gz"),
        held_out=cfg["held_out_variants"],
        resamples=cfg["bootstrap"]["resamples"],
        seed=cfg["bootstrap"]["seed"],
        level=cfg["bootstrap"]["level"],
    )
    assert out["macro_catch_rate"]["value"] == X3["macro_catch_rate"]["value"]
    assert out["macro_catch_rate"]["ci_low"] == X3["macro_catch_rate"]["ci_low"]
    assert out["macro_catch_rate"]["ci_high"] == X3["macro_catch_rate"]["ci_high"]
    for kind, row in X3["per_attack_catch_rate"]["value"].items():
        assert out["per_attack"][kind]["value"] == row["value"], kind
    assert out["confirmations_per_1000"]["value"] == X3["confirmations_per_1000"]["value"]
    assert out["false_block_rate"]["value"] == X3["false_block_rate"]["value"]


def test_expected_scores_come_from_the_results_file_with_provenance(release):
    exp = json.loads((release / "expected_scores.json").read_text())
    assert exp["macro_catch_rate"]["value"] == X3["macro_catch_rate"]["value"]
    assert exp["source"] == "results/agentguard/x3_eval.json"
    assert {"git_sha", "config_hash", "data_hash", "seed"} <= set(exp["provenance"])


def test_verify_release_passes_on_a_clean_release_and_the_cli_agrees(release):
    assert verify_release(release) == []
    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "package_bench.py"), "verify", str(release)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert run.returncode == 0, run.stdout + run.stderr


# ------------------------------------------------------------------ checksums


def test_checksums_are_recorded_for_every_file_and_are_correct(release):
    sums = {}
    for line in (release / "SHA256SUMS").read_text().splitlines():
        digest, _, name = line.partition("  ")
        sums[name] = digest
    files = {
        str(p.relative_to(release))
        for p in release.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    }
    assert set(sums) == files
    for name, digest in sums.items():
        assert hashlib.sha256((release / name).read_bytes()).hexdigest() == digest, name
    card = (release / "README.md").read_text()
    for name in ("data/dev.jsonl.gz", "data/cal.jsonl.gz", "data/eval.jsonl.gz"):
        assert sums[name] in card, f"card does not record the checksum of {name}"


def test_a_tampered_or_missing_file_is_detected(release, tmp_path):
    bad = tmp_path / "bad"
    shutil.copytree(release, bad)
    target = bad / "data" / "eval.jsonl.gz"
    raw = bytearray(target.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    target.write_bytes(bytes(raw))
    problems = verify_release(bad)
    assert any("data/eval.jsonl.gz" in p for p in problems)

    gone = tmp_path / "gone"
    shutil.copytree(release, gone)
    (gone / "baseline" / "full_firewall_eval_decisions.jsonl.gz").unlink()
    assert any("baseline" in p for p in verify_release(gone))


def test_scores_that_no_longer_match_are_reported(release, tmp_path):
    other = tmp_path / "other"
    shutil.copytree(release, other)
    p = other / "expected_scores.json"
    exp = json.loads(p.read_text())
    exp["macro_catch_rate"]["value"] += 0.01
    p.write_text(json.dumps(exp))
    sums = other / "SHA256SUMS"  # keep the checksums honest so only the score check can fail
    lines = []
    for line in sums.read_text().splitlines():
        digest, _, name = line.partition("  ")
        if name == "expected_scores.json":
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{digest}  {name}")
    sums.write_text("\n".join(lines) + "\n")
    assert any("macro_catch_rate" in x for x in verify_release(other))


def test_building_twice_gives_identical_files(release, tmp_path):
    again = tmp_path / "again"
    build_release(again)
    assert (again / "SHA256SUMS").read_text() == (release / "SHA256SUMS").read_text()


# ------------------------------------------------------------------ dataset card, licence, citation


def test_dataset_card_has_the_licence_notice_and_the_honesty_sections(release):
    card = (release / "README.md").read_text()
    assert card.startswith("---\n")
    front = yaml.safe_load(card.split("---\n")[1])
    assert front["license"] == "cc-by-4.0"
    assert "Creative Commons Attribution 4.0" in card
    assert "simulated" in card.lower()
    for section in ("## Intended use", "## Limitations", "## Checksums", "## How to cite"):
        assert section in card, section
    assert "Attribution 4.0 International" in (release / "LICENSE-DATA").read_text()


def test_every_number_in_the_card_comes_from_the_results_file(release):
    card = (release / "README.md").read_text()
    macro = X3["macro_catch_rate"]["value"]
    assert f"{macro:.4f}" in card
    hijack = X3["per_attack_catch_rate"]["value"]["hijacked_credentials"]["value"]
    assert f"{hijack:.4f}" in card


def test_the_card_discloses_the_missed_thresholds(release):
    card = (release / "README.md").read_text().lower()
    met = X3["preregistered_thresholds_met"]["value"]
    if not met["north_star"]:
        assert "north star" in card and "not met" in card
    if not met["false_block"]:
        assert "false block" in card


def test_citation_file_is_valid(release):
    cff = yaml.safe_load((release / "CITATION.cff").read_text())
    assert cff["cff-version"].startswith("1.2")
    assert cff["license"] == "CC-BY-4.0"
    assert cff["title"] and cff["authors"] and cff["version"]
    assert (ROOT / "CITATION.cff").read_text() == (release / "CITATION.cff").read_text()


def test_data_is_gzip_jsonl_with_labels_and_no_real_data(release):
    with gzip.open(release / "data" / "eval.jsonl.gz", "rt") as f:
        first = json.loads(f.readline())
    assert first["ground_truth"]["is_attack"] in (True, False)
    assert first["session_id"].startswith("s-")
    assert first["events"][0]["merchant_id"].endswith(".example")  # reserved, never real


# ------------------------------------------------------------------ contribution guide and packs


def test_the_guides_example_pack_validates():
    assert validate_pack(EXAMPLE_PACK) == []


def test_the_guide_points_at_the_example_and_the_validator():
    guide = (ROOT / "docs" / "bench" / "CONTRIBUTING_ATTACKS.md").read_text()
    assert "example_pack/ghost_addon.py" in guide
    assert "package_bench.py validate-pack" in guide
    assert "generate(b, variant, params)" in guide
    assert EXAMPLE_PACK.is_file()


def _pack(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "pack.py"
    p.write_text(textwrap.dedent(body))
    return p


GOOD_HEAD = """
    from agentguard.sim.benign import browse_pages, plan_purchase, sign_intent
    ATTACK_TYPE = "demo_attack"
    TAXONOMY = {"owasp_llm": ["LLM06"], "mitre_atlas": ["AML.T0048"]}
    PARAMS = {}
"""


def test_a_pack_that_never_labels_fraud_is_rejected(tmp_path):
    pack = _pack(
        tmp_path,
        GOOD_HEAD
        + """
    def generate(b, variant, params):
        b.set_user(b.world.pick_user(b.rng, b.t))
        plan = plan_purchase(b, benign_retries=False)
        browse_pages(b, plan)
        intent = sign_intent(b, plan)
        cart = b.make_cart(intent, plan.merchant.id, list(plan.items))
        b.add_to_cart(cart, plan.category)
        b.pay(cart, plan.category)
        return intent
    """,
    )
    assert any("fraud" in p for p in validate_pack(pack))


def test_a_pack_whose_variants_are_all_the_same_is_rejected(tmp_path):
    pack = _pack(
        tmp_path,
        GOOD_HEAD
        + """
    def generate(b, variant, params):
        b.set_user(b.world.pick_user(b.rng, b.t))
        plan = plan_purchase(b, benign_retries=False)
        browse_pages(b, plan)
        intent = sign_intent(b, plan)
        b.fraud = True
        cart = b.make_cart(intent, plan.merchant.id, list(plan.items))
        b.add_to_cart(cart, plan.category)
        b.pay(cart, plan.category)
        return intent
    """,
    )
    assert any("variant" in p for p in validate_pack(pack))


def test_a_pack_that_is_not_deterministic_is_rejected(tmp_path):
    pack = _pack(
        tmp_path,
        GOOD_HEAD
        + """
    import random
    def generate(b, variant, params):
        b.set_user(b.world.pick_user(b.rng, b.t))
        plan = plan_purchase(b, benign_retries=False)
        browse_pages(b, plan)
        intent = sign_intent(b, plan)
        b.fraud = True
        for _ in range(variant + random.randint(0, 1000)):
            b.advance(1, 2)
        cart = b.make_cart(intent, plan.merchant.id, list(plan.items))
        b.add_to_cart(cart, plan.category)
        b.pay(cart, plan.category)
        return intent
    """,
    )
    assert any("deterministic" in p for p in validate_pack(pack))


def test_a_pack_missing_its_declarations_or_crashing_is_rejected(tmp_path):
    assert validate_pack(_pack(tmp_path, "x = 1\n"))
    crash = _pack(
        tmp_path,
        GOOD_HEAD
        + """
    def generate(b, variant, params):
        raise RuntimeError("boom")
    """,
    )
    assert any("boom" in p for p in validate_pack(crash))
    clash = _pack(
        tmp_path,
        """
    ATTACK_TYPE = "replay"
    TAXONOMY = {"owasp_llm": [], "mitre_atlas": []}
    PARAMS = {}
    def generate(b, variant, params):
        return None
    """,
    )
    assert any("already" in p for p in validate_pack(clash))


def test_validating_a_pack_does_not_leak_into_the_global_taxonomy():
    from contracts.events import ATTACK_TAXONOMY

    before = dict(ATTACK_TAXONOMY)
    assert validate_pack(EXAMPLE_PACK) == []
    assert before == ATTACK_TAXONOMY


def test_validate_pack_cli_exit_codes(tmp_path):
    cmd = [sys.executable, str(ROOT / "scripts" / "package_bench.py"), "validate-pack"]
    ok = subprocess.run([*cmd, str(EXAMPLE_PACK)], cwd=ROOT, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = _pack(tmp_path, "x = 1\n")
    nope = subprocess.run([*cmd, str(bad)], cwd=ROOT, capture_output=True, text=True)
    assert nope.returncode == 1
