"""Queue simulator (M5): which alerts analysts should work first when they cannot work them all."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
from shell import format_metric, load_results, start
from shell.lab import MISSING, by_experiment, figure_path, provenance, queue_rows, staffing_rows

start(st, "Queue simulator")
st.write(
    "A discrete-event simulation of an analyst queue. Alerts that wait too long are lost, so "
    "the order matters once the team is busy. The table compares ordering by expected loss "
    "(probability times amount) with first-in-first-out at each utilisation level."
)

found = by_experiment(load_results(), "m5_queue")
if not found:
    st.caption("Experiment: experiments/m05_queue.py")
    st.info(MISSING)
    st.stop()

env = found[0].envelope
m = env["metrics"]
st.caption(provenance(env))
if m.get("policy_results_withheld", {}).get("value"):
    st.warning("The pre-registered validity check failed, so the policy results are withheld.")

st.subheader("Gain of expected-loss ordering over FIFO")
st.dataframe(pd.DataFrame(queue_rows(env)), hide_index=True, use_container_width=True)

curve = staffing_rows(env)
if curve:
    st.subheader("Fraud dollars lost by number of analysts")
    frame = pd.DataFrame(curve).set_index("analysts")
    st.line_chart(frame)
    st.dataframe(frame.reset_index(), hide_index=True, use_container_width=True)
if "pool" in m:
    st.caption(f"Alert pool: {format_metric(m['pool'])}")

fig = figure_path(env)
if fig is not None:
    st.image(str(fig), caption=fig.name)
for limit in env.get("limitations", []):
    st.caption(f"Limitation: {limit}")
