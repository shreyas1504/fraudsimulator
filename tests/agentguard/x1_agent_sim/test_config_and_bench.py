"""Acceptance 5 (parameters come from sim.yaml, mix within tolerance) and 7 (throughput)."""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
import yaml

from agentguard.sim import Simulator, load_config
from agentguard.sim.config import DEFAULT_CONFIG_PATH
from contracts.events import ATTACK_TYPES

ROOT = Path(__file__).resolve().parents[3]


def _write(tmp_path, mutate) -> Path:
    raw = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text())
    mutate(raw)
    p = tmp_path / "sim.yaml"
    p.write_text(yaml.safe_dump(raw))
    return p


def test_default_config_lives_in_configs_agentguard():
    assert DEFAULT_CONFIG_PATH == ROOT / "configs" / "agentguard" / "sim.yaml"
    cfg = load_config()
    assert set(cfg.attack_mix) == set(ATTACK_TYPES)
    assert 0 < cfg.attack_rate < 1


def test_fraud_mix_within_configured_tolerance_over_10k_sessions(config):
    sessions = Simulator(config, seed=2024).generate(10_000)
    attacks = [s for s in sessions if s.is_attack]
    tol = config.mix_tolerance
    assert abs(len(attacks) / len(sessions) - config.attack_rate) <= tol
    counts = Counter(s.attack_type for s in attacks)
    weight_sum = sum(config.attack_mix.values())
    for t, w in config.attack_mix.items():
        assert abs(counts[t] / len(attacks) - w / weight_sum) <= tol, t


def test_attack_rate_and_mix_are_read_from_the_yaml(tmp_path):
    def only_replay(raw):
        raw["attack_rate"] = 0.5
        raw["attack_mix"] = {t: (1.0 if t == "replay" else 0.0) for t in ATTACK_TYPES}

    sessions = Simulator(load_config(_write(tmp_path, only_replay)), seed=1).generate(400)
    kinds = {s.attack_type for s in sessions if s.is_attack}
    assert kinds == {"replay"}
    assert 0.4 < sum(s.is_attack for s in sessions) / 400 < 0.6

    def no_attacks(raw):
        raw["attack_rate"] = 0.0

    sessions = Simulator(load_config(_write(tmp_path, no_attacks)), seed=1).generate(200)
    assert not any(s.is_attack for s in sessions)


def test_attack_parameters_are_read_from_the_yaml(tmp_path):
    def params(raw):
        raw["attacks"]["runaway_retry"]["min_retries"] = 40
        raw["attacks"]["runaway_retry"]["max_retries"] = 41
        raw["attacks"]["scope_creep_split"]["min_parts"] = 9
        raw["attacks"]["scope_creep_split"]["max_parts"] = 9

    sim = Simulator(load_config(_write(tmp_path, params)), seed=3)
    for s in sim.generate(10, attack_type="runaway_retry"):
        n = sum(sub.event.agent_context["action"] == "retry" for sub in s.submissions)
        assert 40 <= n <= 41
    for s in sim.generate(10, attack_type="scope_creep_split"):
        assert sum(sub.event.ground_truth["is_fraud"] for sub in s.submissions) == 9


def test_config_rejects_real_looking_merchants_and_bad_mixes(tmp_path):
    def real_merchant(raw):
        raw["merchants"][0]["id"] = "amazon.com"

    with pytest.raises(ValueError, match=r"\.example"):
        load_config(_write(tmp_path, real_merchant))

    def unknown_attack(raw):
        raw["attack_mix"]["ddos"] = 1.0

    with pytest.raises(ValueError, match="ddos"):
        load_config(_write(tmp_path, unknown_attack))

    def bad_rate(raw):
        raw["attack_rate"] = 1.5

    with pytest.raises(ValueError, match="attack_rate"):
        load_config(_write(tmp_path, bad_rate))


def test_throughput_at_least_2000_sessions_per_second():
    """Measured in a fresh interpreter so coverage tracing in the gate does not distort it.
    Best of three batches: other workers share this laptop, and the bound is on the
    generator, not on whatever else the machine is doing."""
    code = (
        "import json,time\n"
        "from agentguard.sim import Simulator, load_config\n"
        "sim = Simulator(load_config(), seed=99)\n"
        "sim.generate(500)\n"
        "rates = []\n"
        "for _ in range(3):\n"
        "    t = time.perf_counter(); n = 2000; sim.generate(n)\n"
        "    rates.append(n / (time.perf_counter() - t))\n"
        "print(json.dumps({'rate': max(rates)}))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    rate = json.loads(out.stdout.strip().splitlines()[-1])["rate"]
    assert rate >= 2000, f"{rate:.0f} sessions/s"


def test_sample_script_writes_a_deterministic_sample(tmp_path):
    out1, out2 = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    for out in (out1, out2):
        subprocess.run(
            [sys.executable, "experiments/x1_sim_sample.py", "--n", "50", "--out", str(out)],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    assert out1.read_bytes() == out2.read_bytes()
    rows = [json.loads(line) for line in out1.read_text().splitlines()]
    assert len(rows) == 50 and all("events" in r and "intent" in r for r in rows)
