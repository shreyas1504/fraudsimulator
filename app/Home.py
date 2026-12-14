"""AgentGuard home: the thesis and every result the repository has produced."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
import streamlit as st
from shell import format_metric, load_results, results_dir, start

start(st, "AgentGuard")
st.subheader("Agents can pay now. Who checks they should?")
st.write(
    "AgentGuard is an open-source firewall and benchmark for AI-agent payments: signed mandates, "
    "prompt-injection defense and a human-confirmation step-up. The fraud lab beneath it is the "
    "evidence that its numbers can be trusted."
)

st.page_link(
    "pages/agent_arena.py",
    label="Try the Agent Checkout Arena: toggle an attack, watch the firewall decide",
    icon="🛒",
)

loaded = load_results()
st.header("Results overview")

for path, reason in loaded.problems:
    st.error(f"Could not read {path.name}: {reason}")

if not loaded.ok:
    st.info(
        f"No results yet in {results_dir()}. Run `make reproduce` to generate them; "
        "this page reads results/*.json and shows nothing else."
    )

for item in loaded.ok:
    env = item.envelope
    prov = env["provenance"]
    with st.expander(f"{env['task']} / {env['experiment']}  ({env['data_kind']})", expanded=True):
        st.caption(
            f"file {item.path.name} | data_kind {env['data_kind']} | seed {prov['seed']} | "
            f"git {prov['git_sha']:.7} | config {prov['config_hash']:.8} | data {prov['data_hash']:.8}"
        )
        rows = [
            {
                "metric": name,
                "value": format_metric(m),
                "unit": m.get("unit", ""),
                "n": "" if m.get("n") is None else f"{m['n']:,}",
                "baseline": m.get("baseline", ""),
            }
            for name, m in env["metrics"].items()
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        if env.get("preregistration"):
            st.caption(f"pre-registration: {env['preregistration']}")
        for limit in env.get("limitations", []):
            st.caption(f"Limitation: {limit}")
