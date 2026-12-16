"""Cross-dataset leaderboard (M3): every model on every dataset, with bootstrap intervals."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
from shell import format_metric, load_results, start
from shell.lab import (
    MISSING,
    by_experiment,
    datasets,
    figure_path,
    leaderboard_rows,
    metric_rows,
    provenance,
)

start(st, "Model leaderboard")
st.write(
    "Five model families on the same time-split data, ranked by PR-AUC with bootstrap "
    "confidence intervals. Recall at a fixed false-positive rate and cost per 10k payments "
    "say what the ranking means in practice."
)

choices = {}
for item in by_experiment(load_results(), "m3_leaderboard"):
    for ds in datasets(item.envelope, "_pr_auc", exclude=("prior_floor",)):
        choices[f"{ds} ({item.path.name}, {item.envelope['data_kind']})"] = (item.envelope, ds)
if not choices:
    st.caption("Experiment: experiments/m03_leaderboard.py")
    st.info(MISSING)
    st.stop()

choice = st.selectbox("Dataset", list(choices))
env, ds = choices[choice]
m = env["metrics"]
st.caption(provenance(env))

if f"{ds}_winner" in m:
    st.success(f"Winner on {ds}: {m[f'{ds}_winner']['value']}")
st.dataframe(pd.DataFrame(leaderboard_rows(env, ds)), hide_index=True, use_container_width=True)
st.dataframe(
    pd.DataFrame(
        metric_rows(
            env,
            [f"{ds}_prior_floor_pr_auc", f"{ds}_rank_stability_mean_tau", "bootstrap_ci_coverage"],
        )
    ),
    hide_index=True,
    use_container_width=True,
)
if "bootstrap_ci_coverage" in m:
    st.caption(
        f"Bootstrap interval check: {format_metric(m['bootstrap_ci_coverage'])} {m['bootstrap_ci_coverage'].get('unit', '')}"
    )

fig = figure_path(env)
if fig is not None:
    st.image(str(fig), caption=fig.name)
for limit in env.get("limitations", []):
    st.caption(f"Limitation: {limit}")
