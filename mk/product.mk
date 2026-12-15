# Product track targets. Owner: claude-a. Included by the root Makefile.
# Contract with the integrator: keep these target names; add experiment entries to
# PRODUCT_REPRODUCE below (one line per experiment script under experiments/x*).

PRODUCT_TEST_PATHS := tests/agentguard
# Each entry is a command that regenerates results/agentguard/*.json from a fixed seed.
PRODUCT_REPRODUCE := experiments/x2_latency.py \
	experiments/x2b_intent_v2.py \
	experiments/x3_eval.py \
	experiments/x3_adaptive.py \
	experiments/x6_upgrades.py \
	experiments/x6b_upgrades_e3.py

.PHONY: product-test product-lint product-reproduce product-sim product-x2 product-x2b product-x3 product-x6 product-x6b product-bench

product-test:
	$(PY) -m pytest -q $(PRODUCT_TEST_PATHS)

product-lint:
	$(PY) -m ruff check agentguard tests/agentguard experiments

product-reproduce:
	@for c in $(PRODUCT_REPRODUCE); do echo "reproduce[product]: $$c"; $(PY) $$c || exit 1; done
	@echo "product-reproduce: $(words $(PRODUCT_REPRODUCE)) experiment(s)"

# X1: regenerate the small seeded session sample the app reads.
product-sim:
	$(PY) experiments/x1_sim_sample.py

# X2: firewall exactness and latency (docs/preregistration/x2-firewall.md).
product-x2:
	$(PY) experiments/x2_latency.py --seed 42

# X2b: intent verifier v2 on a fresh benign fixture (docs/preregistration/x2b-intent-v2.md).
product-x2b:
	$(PY) experiments/x2b_intent_v2.py --seed 42

# X3: pre-registered evaluation and adaptive attacker (docs/preregistration/x3-eval.md).
product-x3:
	$(PY) experiments/x3_eval.py --seed 42 && $(PY) experiments/x3_adaptive.py --seed 42

# X6: the lab's upgrades vs launch 1 on fresh C2/E2 splits (docs/preregistration/x6-upgrades.md).
# Needs the lab extra (xgboost, lightgbm). Writes results/agentguard/x6_upgrades{.json,/}.
product-x6:
	$(PY) experiments/x6_upgrades.py --seed 42

# X6b: the upgrades with the three pre-registered fixes vs launch 1 on fresh C3/E3 splits
# (docs/preregistration/x6b-upgrades-e3.md). Checks the C3/E3 manifest first. Needs the lab extra.
product-x6b:
	$(PY) experiments/x6b_splits.py --check
	$(PY) experiments/x6b_upgrades_e3.py --seed 42

# AgentPay-Bench: write the released dataset (BENCH_OUT, default data-bench/) and check it.
BENCH_OUT ?= data-bench
product-bench:
	$(PY) -m agentguard.bench.generate --out $(BENCH_OUT)
	$(PY) -m agentguard.bench.generate --check results/agentguard/agentpay_bench_manifest.json
