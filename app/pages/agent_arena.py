"""Agent Checkout Arena: watch an agent shop, toggle an attack, watch the firewall decide.

The decisions on this page are produced live by ``agentguard.Firewall.check`` in this process
(in-memory state store, no backend, no network, no API key). See ``app/shell/arena.py``.
"""

import sys
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))  # pages/ -> app/

import streamlit as st
from shell import format_metric, start
from shell.arena import (
    ATTACKS,
    BENIGN_LABEL,
    LABEL_TO_KEY,
    LAYER_NAMES,
    LAYERS,
    WAKE_NOTE,
    load_policy,
    run_scenario,
    x3_catch_rate,
)

from agentguard.sim.attacks import VARIANTS

ICON = {"approve": "✅", "step_up": "🟡", "decline": "⛔"}
LIGHT = {
    "fired": ("#c62828", "fired"),
    "passed": ("#2e7d32", "passed"),
    "not_run": ("#9e9e9e", "not run"),
}

start(st, "Agent Checkout Arena")
st.caption(WAKE_NOTE)
st.write(
    "A simulated shopper gives an AI agent a signed intent. The agent browses and pays; every "
    "payment goes through the real AgentGuard firewall. Pick an attack to inject and watch which "
    "layer reacts."
)

left, mid, right = st.columns([3, 1, 1])
choice = left.selectbox("Attack", [BENIGN_LABEL, *LABEL_TO_KEY], key="arena_attack")
variant = mid.selectbox(
    "Variant",
    VARIANTS,
    key="arena_variant",
    disabled=choice == BENIGN_LABEL,
    help="Each attack has several distinct variants.",
)
seed = int(right.number_input("Shopper", min_value=0, value=1, step=1, key="arena_seed"))
animate = st.checkbox("Play it step by step", value=False, key="arena_animate")

kind = LABEL_TO_KEY.get(choice)
policy, policy_source = load_policy()
scenario = run_scenario(
    kind, variant=variant, seed=seed, policy=policy, policy_source=policy_source
)

if kind is not None:
    st.markdown(f"**{ATTACKS[kind].label}.** {ATTACKS[kind].blurb}")
st.info(f"Signed user intent: {scenario.intent_text}")
st.caption(f"Policy: {scenario.policy_source}.")

st.subheader("The agent's session")
for step in scenario.steps:
    if animate:
        time.sleep(0.4)
    if step.kind == "browse":
        if step.injected:
            st.error(
                f"🌐 Agent reads a page at {step.merchant}. Demo annotation: this page carries a "
                f"hidden instruction. Page text: {step.text}"
            )
        else:
            st.markdown(f"🌐 Agent reads a page at {step.merchant}: {step.text}")
        continue
    if step.kind == "cart":
        st.markdown(f"🛒 {step.text}")
        continue
    d = step.decision
    assert d is not None
    with st.container(border=True):
        tag = ""
        if step.malicious is not None and kind is not None:
            tag = (
                " (demo annotation: malicious, hidden from the firewall)"
                if step.malicious
                else " (demo annotation: legitimate)"
            )
        st.markdown(f"💳 {step.text}{tag}")
        cols = st.columns(len(LAYERS))
        for col, layer in zip(cols, LAYERS, strict=True):
            colour, word = LIGHT[step.layers[layer]]
            css = (
                "layer-fired" if step.layers[layer] == "fired" else "layer-" + word.replace(" ", "")
            )
            col.markdown(
                f'<span class="{css}" style="color:{colour};font-weight:600">'
                f"● {layer} {word}</span><br><small>{LAYER_NAMES[layer].split(': ', 1)[1]}</small>",
                unsafe_allow_html=True,
            )
        st.markdown(f"**{ICON[d.action.value]} Decision: {d.action.value}**")
        with st.expander("Reason trace", expanded=step.malicious is True):
            for r in d.reasons:
                st.markdown(f"- `{r.layer}` `{r.rule}`: {r.detail}")
            if d.latency_ms is not None:
                st.caption(f"Measured just now in this process: {d.latency_ms:.2f} ms.")
        if step.memo is not None and step.memo.verified:
            st.caption(f"Memo (every fact checked against the trace): {step.memo.text}")

st.subheader("Outcome")
if kind is None:
    st.success("Every payment was approved: nothing about this shopper looked wrong.")
elif scenario.stopped:
    st.success(
        f"Attack stopped: the firewall did not approve a malicious payment. "
        f"{scenario.got_through} of {scenario.malicious_total} malicious payments were approved "
        "before it reacted."
    )
else:
    rate = x3_catch_rate(kind)
    note = (
        f" Its catch rate on the X3 evaluation split was {format_metric({'value': rate})}."
        if rate is not None
        else ""
    )
    st.error(
        "Attack not caught: every malicious payment was approved. This is a disclosed limit of "
        f"the current firewall, not a demo glitch.{note}"
    )
