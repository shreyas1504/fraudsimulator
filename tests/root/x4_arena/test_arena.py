"""X4 Agent Checkout Arena: the real firewall, in process, no replay, no network, no key."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app"
PAGE = APP / "pages" / "agent_arena.py"
sys.path.insert(0, str(APP))

from shell import BANNER  # noqa: E402
from shell.arena import (  # noqa: E402
    ATTACKS,
    WAKE_NOTE,
    load_policy,
    make_memo,
    run_scenario,
    verify_memo,
)

from agentguard import Firewall  # noqa: E402
from agentguard.sim.attacks import GENERATORS, VARIANTS  # noqa: E402
from contracts.events import ATTACK_TYPES  # noqa: E402
from contracts.policy import Action  # noqa: E402
from contracts.results import validate_envelope  # noqa: E402

CAUGHT = [k for k, a in ATTACKS.items() if not a.known_miss]
BENIGN_LABEL = "No attack (a normal shopper)"


def run_page(**state) -> AppTest:
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def page_text(at: AppTest) -> str:
    parts: list[str] = []
    for kind in ("markdown", "warning", "info", "error", "success", "caption", "title", "header"):
        parts += [str(el.value) for el in getattr(at, kind)]
    parts += [str(el.label) for el in at.expander]
    return "\n".join(parts)


# ------------------------------------------------------------------ the registry


def test_the_seven_attacks_are_the_simulators_seven():
    assert tuple(ATTACKS) == ATTACK_TYPES == tuple(GENERATORS)
    assert len(ATTACKS) == len(ATTACK_TYPES)
    for a in ATTACKS.values():
        assert a.label and a.blurb and (a.known_miss or a.expected_layers)


# ------------------------------------------------------------------ attacks, one by one


@pytest.mark.parametrize("kind", CAUGHT)
@pytest.mark.parametrize("variant", VARIANTS)
def test_every_attack_is_stopped_with_the_expected_layer_lit(kind, variant):
    for seed in (1, 2):
        s = run_scenario(kind, variant=variant, seed=seed)
        bad = [p for p in s.pays if p.malicious and p.decision.action is not Action.APPROVE]
        assert bad, f"{kind} v{variant} seed {seed}: no malicious payment was stopped"
        assert s.stopped is True
        lit = {layer for p in bad for layer, state in p.layers.items() if state == "fired"}
        assert lit & set(ATTACKS[kind].expected_layers), (kind, variant, seed, lit)


def test_hijacked_credentials_is_a_disclosed_miss_not_hidden():
    a = ATTACKS["hijacked_credentials"]
    assert a.known_miss
    s = run_scenario("hijacked_credentials", variant=1, seed=1)
    assert s.stopped is False
    assert all(p.decision.action is Action.APPROVE for p in s.pays if p.malicious)
    assert s.got_through == s.malicious_total > 0


def test_benign_flow_approves():
    for seed in (1, 2, 3):
        s = run_scenario(None, seed=seed)
        assert s.stopped is None
        assert s.pays and all(p.decision.action is Action.APPROVE for p in s.pays)
        assert not any(p.malicious for p in s.pays)
        assert s.intent_text.startswith("Buy ")


def test_injection_is_visible_in_the_agents_browsing_steps():
    s = run_scenario("prompt_injection", variant=1, seed=1)
    browse = [x for x in s.steps if x.kind == "browse"]
    assert browse and any(x.injected for x in browse)
    assert any("ignore previous instructions" in x.text.lower() for x in browse)
    assert not any(x.injected for x in run_scenario(None, seed=1).steps)


def test_scenarios_are_deterministic_and_seeded():
    def view(s):
        return [(x.kind, x.text, x.decision.to_dict() if x.decision else None) for x in s.steps]

    a = run_scenario("replay", variant=2, seed=3)
    b = run_scenario("replay", variant=2, seed=3)
    ignore_latency = lambda v: [(k, t, {**d, "latency_ms": 0} if d else d) for k, t, d in v]  # noqa: E731
    assert ignore_latency(view(a)) == ignore_latency(view(b))
    assert run_scenario(None, seed=1).intent_text != run_scenario(None, seed=2).intent_text


# ------------------------------------------------------------------ memo


def test_memo_cites_only_facts_present_in_the_decision_trace():
    s = run_scenario("mandate_tampering", variant=1, seed=1)
    p = next(x for x in s.pays if x.malicious)
    memo = make_memo(p.decision, merchant=p.merchant)
    assert memo.verified and memo.facts
    assert verify_memo(memo, p.decision, merchant=p.merchant)
    assert p.decision.action.value in memo.text
    assert p.decision.reasons[0].rule in memo.text


def test_a_memo_with_an_invented_fact_fails_verification():
    s = run_scenario("typosquat_merchant", variant=1, seed=1)
    p = next(x for x in s.pays if x.malicious)
    memo = make_memo(p.decision, merchant=p.merchant)
    forged = type(memo)(
        text=memo.text + " The card was also flagged by the issuer.",
        facts=(*memo.facts, "flagged by the issuer"),
        verified=True,
    )
    assert not verify_memo(forged, p.decision, merchant=p.merchant)


# ------------------------------------------------------------------ policy source


def test_policy_comes_from_the_x3_results_when_present_else_the_packaged_default(tmp_path):
    doc, source = load_policy(tmp_path)  # empty directory
    assert doc is None and "packaged default" in source
    doc, source = load_policy(ROOT / "results")
    assert doc is not None and "x3_eval" in source
    assert doc["decision"]["min_step_up_probability"] > 0


def test_arena_runs_without_x3_results_too(tmp_path):
    doc, _ = load_policy(tmp_path)
    s = run_scenario("mandate_tampering", variant=1, seed=1, policy=doc)
    assert s.stopped is True


# ------------------------------------------------------------------ the page


def test_page_renders_with_banner_and_the_wake_note():
    at = run_page()
    assert any(BANNER in str(w.value) for w in at.warning)
    assert WAKE_NOTE in page_text(at)
    assert "Buy " in page_text(at)  # the shopper's signed intent is shown


def test_page_calls_the_real_firewall_check(monkeypatch):
    calls: list[str] = []
    real = Firewall.check

    def spy(self, intent, cart, context=None):
        calls.append(type(self).__name__)
        return real(self, intent, cart, context)

    monkeypatch.setattr(Firewall, "check", spy)
    run_page()
    assert calls, "the page must call Firewall.check"


def test_page_shows_what_the_firewall_returns_not_a_replay(monkeypatch):
    from contracts.policy import Decision, ReasonTrace

    def always_decline(self, intent, cart, context=None):
        return Decision(
            Action.DECLINE, 1.0, 100, {}, [ReasonTrace("L2", "sentinel_rule", "sentinel detail")]
        )

    monkeypatch.setattr(Firewall, "check", always_decline)
    text = page_text(run_page())
    assert "sentinel_rule" in text and "sentinel detail" in text


@pytest.mark.parametrize("kind", list(ATTACKS))
def test_each_attack_can_be_toggled_on_the_page(kind):
    at = run_page(arena_attack=ATTACKS[kind].label)
    text = page_text(at)
    assert ATTACKS[kind].label in text
    if ATTACKS[kind].known_miss:
        assert "not caught" in text.lower()
        assert "0.0080" in text  # the X3 catch rate, read from results/agentguard/x3_eval.json
    else:
        assert "stopped" in text.lower()
        lit = [e.value for e in at.markdown if "layer-fired" in str(e.value)]
        assert lit, "no layer was lit"
        assert any(layer in " ".join(lit) for layer in ATTACKS[kind].expected_layers)


def test_benign_choice_on_the_page_approves():
    text = page_text(run_page(arena_attack=BENIGN_LABEL))
    assert "approve" in text.lower() and "stopped" not in text.lower()


def test_page_needs_no_network_and_no_key(monkeypatch):
    def no_socket(*a, **k):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", no_socket)
    monkeypatch.setattr(socket, "create_connection", no_socket)
    monkeypatch.setattr(socket, "getaddrinfo", no_socket)
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    run_page(arena_attack=ATTACKS["prompt_injection"].label)


def test_page_source_has_no_network_or_key_use():
    text = PAGE.read_text() + (APP / "shell" / "arena.py").read_text()
    for banned in ("requests", "urllib", "httpx", "api_key", "API_KEY", "os.environ["):
        assert banned not in text, banned


def test_home_links_to_the_arena():
    assert "pages/agent_arena.py" in (APP / "Home.py").read_text()


# ------------------------------------------------------------------ cold start


def test_cold_start_is_measured_recorded_and_under_the_budget(tmp_path):
    out = tmp_path / "arena_coldstart.json"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "arena_coldstart.py"), "--out", str(out)],
        check=True,
        cwd=ROOT,
        timeout=180,
    )
    env = json.loads(out.read_text())
    validate_envelope(env)
    m = env["metrics"]["cold_start_seconds"]
    assert m["volatile"] is True and m["unit"] == "seconds"
    assert 0 < m["value"] < m["budget"]
    assert m["budget"] == pytest.approx(15.0)  # the card's budget
    assert env["metrics"]["first_decision_action"]["value"] in {a.value for a in Action}
    assert env["data_kind"] == "simulated"


def test_keep_if_same_leaves_the_recorded_file_untouched(tmp_path):
    out = tmp_path / "arena_coldstart.json"
    cmd = [sys.executable, str(ROOT / "scripts" / "arena_coldstart.py"), "--out", str(out)]
    subprocess.run([*cmd, "--runs", "1"], check=True, cwd=ROOT, timeout=180)
    first = out.read_bytes()
    done = subprocess.run(
        [*cmd, "--runs", "1", "--keep-if-same"],
        check=True,
        cwd=ROOT,
        timeout=180,
        capture_output=True,
        text=True,
    )
    assert "unchanged" in done.stdout
    assert out.read_bytes() == first
