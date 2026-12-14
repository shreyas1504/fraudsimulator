# Product track targets. Owner: claude-a. Included by the root Makefile.
# Contract with the integrator: keep these target names; add experiment entries to
# PRODUCT_REPRODUCE below (one line per experiment script under experiments/x*).

PRODUCT_TEST_PATHS := tests/agentguard
# Each entry is a command that regenerates results/agentguard/*.json from a fixed seed.
PRODUCT_REPRODUCE := experiments/x2_latency.py \
	experiments/x2b_intent_v2.py

.PHONY: product-test product-lint product-reproduce product-sim product-x2 product-x2b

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
