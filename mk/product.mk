# Product track targets. Owner: claude-a. Included by the root Makefile.
# Contract with the integrator: keep these target names; add experiment entries to
# PRODUCT_REPRODUCE below (one line per experiment script under experiments/x*).

PRODUCT_TEST_PATHS := tests/agentguard
# Each entry is a command that regenerates results/agentguard/*.json from a fixed seed.
PRODUCT_REPRODUCE :=

.PHONY: product-test product-lint product-reproduce product-sim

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
