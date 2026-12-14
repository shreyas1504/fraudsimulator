"""AgentPay-Bench generator: pre-registered sizes, variant hold-out, disjoint seeded splits."""

from __future__ import annotations

import json

from agentguard.bench import generate
from agentguard.bench.generate import manifest, read_split, write_split
from agentguard.bench.score import labels_from_sessions
from contracts.events import ATTACK_TYPES


def test_eval_config_restates_the_preregistration(eval_cfg):
    s = eval_cfg["splits"]
    assert (s["dev"]["benign"], s["cal"]["benign"], s["eval"]["benign"]) == (10000, 5000, 5000)
    assert {x["attacks_per_type"] for x in s.values()} == {1000}
    assert s["dev"]["variants"] == s["cal"]["variants"] == [1, 2, 3]
    assert s["eval"]["variants"] == [1, 2, 3, 4, 5] and eval_cfg["held_out_variants"] == [4, 5]
    assert eval_cfg["master_seed"] == 42
    assert eval_cfg["friction_budget_per_1000"] == 2.0
    assert (eval_cfg["north_star_min"], eval_cfg["north_star_ci_low_min"]) == (0.90, 0.85)
    assert eval_cfg["false_block_max"] == 0.001 and eval_cfg["p99_latency_ms_max"] == 50.0
    assert eval_cfg["bootstrap"] == {"resamples": 1000, "seed": 42, "level": 0.95}
    assert eval_cfg["adaptive"]["budgets"] == [10, 50, 250, 1000]
    assert eval_cfg["adaptive"]["hardening_gain_min"] == 0.10


def test_splits_have_their_sizes_and_hold_out_variants_4_and_5(small_cfg, small_splits):
    for name, split in small_splits.items():
        spec = small_cfg["splits"][name]
        kinds = [s.attack_type for s in split.sessions]
        assert kinds.count(None) == spec["benign"]
        assert all(kinds.count(t) == spec["attacks_per_type"] for t in ATTACK_TYPES)
        variants = {s.variant for s in split.sessions if s.is_attack}
        assert variants <= set(spec["variants"])
    assert {4, 5} & {s.variant for s in small_splits["eval"].sessions}
    for name in ("dev", "cal"):
        assert not {4, 5} & {s.variant for s in small_splits[name].sessions}


def test_splits_are_disjoint_seeded_worlds_and_streams_are_time_ordered(small_splits):
    seeds = {s.seed for s in small_splits.values()}
    assert len(seeds) == 3
    ids = [{x.session_id for x in s.sessions} for s in small_splits.values()]
    keys = [set(s.key_registry) for s in small_splits.values()]
    for a in range(3):
        for b in range(a + 1, 3):
            assert not ids[a] & ids[b] and not keys[a] & keys[b]
    for split in small_splits.values():
        ts = [p.ts for p in split.payments()]
        assert ts == sorted(ts)
        types = [s.attack_type for s in split.sessions[:60]]
        assert None in types and len(set(types)) > 2  # interleaved, not blocked by type


def test_generation_is_deterministic_and_the_release_round_trips(small_cfg, small_splits, tmp_path):
    again = generate.build(small_cfg, ("cal",))["cal"]
    assert again.hash() == small_splits["cal"].hash()
    path = write_split(small_splits["cal"], tmp_path)
    rows = read_split(path)
    assert len(rows) == len(small_splits["cal"].sessions)
    labels = labels_from_sessions(rows)
    assert len(labels) == len(small_splits["cal"].payments())
    assert {"benign", "fraud"} <= {x.label for x in labels} <= {"benign", "fraud", "setup"}
    man = manifest(small_cfg, small_splits)
    assert man["splits"]["cal"]["stream_hash"] == small_splits["cal"].hash()
    assert sum(man["splits"]["cal"]["payments"].values()) == len(labels)


def test_cli_writes_and_checks_a_release(small_cfg, tmp_path):
    import yaml

    cfg_path = tmp_path / "eval.yaml"
    cfg_path.write_text(yaml.safe_dump(small_cfg))
    out = tmp_path / "bench"
    assert generate.main(["--config", str(cfg_path), "--out", str(out), "--splits", "cal"]) == 0
    assert (out / "cal.jsonl.gz").exists()
    man = json.loads((out / "MANIFEST.json").read_text())
    assert set(man["splits"]) == {"cal"}
    check = ["--config", str(cfg_path), "--check", str(out / "MANIFEST.json"), "--splits", "cal"]
    assert generate.main(check) == 0
    man["splits"]["cal"]["stream_hash"] = "0" * 64
    (out / "MANIFEST.json").write_text(json.dumps(man))
    assert generate.main(check) == 1
