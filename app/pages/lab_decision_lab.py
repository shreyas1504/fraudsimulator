"""Decision lab (M4): approve, step up or decline by expected cost. Change the costs, see the cut-offs move."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
from shell import load_results, start
from shell.lab import (
    MISSING,
    action_thresholds,
    by_experiment,
    datasets,
    decision_rows,
    figure_path,
    metric_rows,
    provenance,
)

from fraudlab.decision.costs import load_costs

start(st, "Decision lab")
st.write(
    "A fraud score is not a decision. The three-way policy picks the action with the lowest "
    "expected cost: approve, step up (ask the customer to confirm), or decline. The costs "
    "below start at configs/lab/costs.yaml; change them to see where each action takes over."
)

base = load_costs()
st.subheader("Try the costs")
left, right = st.columns(2)
review = left.number_input("Review cost per step-up (USD)", min_value=0.0, value=base.review_cost)
friction = left.number_input(
    "Friction cost to a good customer (USD)", min_value=0.0, value=base.friction_cost
)
decline = right.number_input(
    "Decline cost: turning away a good customer (USD)", min_value=0.0, value=base.decline_cost
)
catch = right.slider(
    "Share of fraud stopped by step-up", min_value=0.0, max_value=1.0, value=base.step_up_catch_rate
)
amount = st.number_input("Payment amount (USD)", min_value=0.0, value=100.0)

cost = load_costs(
    review_cost=review, friction_cost=friction, decline_cost=decline, step_up_catch_rate=catch
)
t = action_thresholds(cost, amount)
a, b = st.columns(2)
a.metric("Step up from fraud probability", f"{t['step_up']:.4f}")
b.metric("Decline from fraud probability", f"{t['decline']:.4f}")
st.caption(
    "Below the step-up cut-off the cheapest action is approve; computed with fraudlab.decision.costs."
)

found = by_experiment(load_results(), "m4_decision")
st.subheader("Measured on held-out data")
if not found:
    st.caption("Experiment: experiments/m04_decision.py")
    st.info(MISSING)
    st.stop()
for item in found:
    env = item.envelope
    for ds in datasets(env, "_three_way_cost_per_10k"):
        st.markdown(f"**{ds}** ({item.path.name}, {env['data_kind']})")
        st.dataframe(
            pd.DataFrame(decision_rows(env, ds)), hide_index=True, use_container_width=True
        )
        st.dataframe(
            pd.DataFrame(
                metric_rows(
                    env,
                    [
                        f"{ds}_saving_per_10k",
                        f"{ds}_saving_vs_two_way_expected_cost_per_10k",
                        f"{ds}_step_ups_per_10k",
                        f"{ds}_chosen_calibrator",
                    ],
                )
            ),
            hide_index=True,
            use_container_width=True,
        )
    st.caption(provenance(env))
    fig = figure_path(env)
    if fig is not None:
        st.image(str(fig), caption=fig.name)
