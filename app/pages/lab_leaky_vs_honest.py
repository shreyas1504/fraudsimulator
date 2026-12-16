"""Leaky vs honest evaluation (M1): how much a leaky split inflates PR-AUC, and which leak did it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
from shell import format_metric, load_results, start
from shell.lab import MISSING, by_experiment, figure_path, label, metric_rows, provenance

start(st, "Leaky vs honest evaluation")
st.write(
    "The same model scored two ways: a leaky evaluation (random split, label-derived fields, "
    "scaler fit on everything) and an honest one (time split, no leaked fields). The gap is "
    "the inflation; the ablation says how much each leak contributed."
)

found = by_experiment(load_results(), "m1_leaky_vs_honest")
if not found:
    st.caption("Experiment: experiments/m01_leaky_vs_honest.py")
    st.info(MISSING)
    st.stop()

choice = st.selectbox("Results file", [label(i) for i in found])
env = next(i for i in found if label(i) == choice).envelope
m = env["metrics"]
st.caption(provenance(env))

cols = st.columns(3)
for col, (name, title) in zip(
    cols,
    (
        ("leaky_pr_auc", "Leaky PR-AUC"),
        ("honest_pr_auc", "Honest PR-AUC"),
        ("inflation_pr_auc", "Inflation"),
    ),
    strict=True,
):
    if name in m:
        col.metric(title, format_metric(m[name]))

st.dataframe(
    pd.DataFrame(
        metric_rows(
            env,
            [
                "leaky_pr_auc",
                "honest_pr_auc",
                "inflation_pr_auc",
                "honest_gbm_pr_auc",
                "trivial_prior_pr_auc",
                "honest_precision_at_val_threshold",
                "honest_recall_at_val_threshold",
                "test_rows_in_honest_fit",
            ],
        )
    ),
    hide_index=True,
    use_container_width=True,
)

if m.get("ablation", {}).get("value"):
    st.subheader("Ablation: removing one leak at a time")
    st.dataframe(pd.DataFrame(m["ablation"]["value"]), hide_index=True, use_container_width=True)

fig = figure_path(env)
if fig is not None:
    st.image(str(fig), caption=fig.name)
for limit in env.get("limitations", []):
    st.caption(f"Limitation: {limit}")
