"""Lab results overview: one row per fraud-lab experiment, with its pre-registered criteria."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
from shell import load_results, start
from shell.lab import MISSING, criteria_summary, overview_rows, provenance

start(st, "Fraud lab: results overview")
st.write(
    "The fraud lab is the evidence base under AgentGuard: each experiment fixes one way fraud "
    "systems fail and states its success criteria before it runs. This table reads every file "
    "in results/lab; the pages in the sidebar go into each one."
)

loaded = load_results()
for path, reason in loaded.problems:
    st.error(f"Could not read {path.name}: {reason}")

rows = overview_rows(loaded)
if not rows:
    st.info(MISSING)
    st.stop()

st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

for item in loaded.ok:
    if item.path.parent.name != "lab":
        continue
    env = item.envelope
    crit = criteria_summary(env)
    title = f"{env['task']}: {item.path.name}"
    if crit is not None:
        title += f"  ({crit[0]} of {crit[1]} pre-registered criteria passed)"
    with st.expander(title):
        st.caption(provenance(env))
        for limit in env.get("limitations", []):
            st.caption(f"Limitation: {limit}")
