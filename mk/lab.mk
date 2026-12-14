# Lab track targets. Owner: claude-b. Included by the root Makefile.
# Contract with the integrator: keep these target names; add experiment entries to
# LAB_REPRODUCE below (one line per experiment script under experiments/m*).

LAB_TEST_PATHS := tests/fraudlab
# Each entry is a command that regenerates results/lab/*.json from a fixed seed.
LAB_REPRODUCE := experiments/m01_leaky_vs_honest.py experiments/m02_parity.py \
	experiments/m03_leaderboard.py experiments/m04_decision.py experiments/m04_conformal.py \
	experiments/m05_selection_bias.py
LAB_REPRODUCE += experiments/m05_queue.py
LAB_REPRODUCE += experiments/m06_redteam.py
LAB_REPRODUCE += experiments/m06_memos.py

.PHONY: lab-test lab-lint lab-reproduce

lab-test:
	$(PY) -m pytest -q $(LAB_TEST_PATHS)

lab-lint:
	$(PY) -m ruff check fraudlab tests/fraudlab experiments streaming pipeline

lab-reproduce:
	@for c in $(LAB_REPRODUCE); do echo "reproduce[lab]: $$c"; $(PY) $$c || exit 1; done
	@echo "lab-reproduce: $(words $(LAB_REPRODUCE)) experiment(s)"

# M2 card simulator: SEED=42 by default; writes data/cache/sim/events_seed<SEED>.jsonl (+ .summary.json)
SEED ?= 42
.PHONY: lab-simulate
lab-simulate:
	$(PY) -m fraudlab.data.simulator --seed $(SEED)

# M2b streaming: local services (free images) and one pipeline run
.PHONY: lab-up lab-down lab-stream
lab-up:
	docker compose -f docker-compose.lab.yml up -d
lab-down:
	docker compose -f docker-compose.lab.yml down
lab-stream:
	$(PY) -m streaming demo

.PHONY: lab-lakehouse
lab-lakehouse: ## M2b: simulate, stream in memory, build bronze/silver/gold with dbt-duckdb (+ docs)
	$(PY) -m pipeline.lakehouse --memory --docs

.PHONY: lab-backfill lab-dagster
lab-backfill: ## M2b: run every daily partition (ingest -> dbt -> model -> scores -> policy -> queue), no UI
	$(PY) -m pipeline.orchestration
lab-dagster: ## M2b: the same assets in the Dagster UI (local, http://localhost:3000)
	$(PY) -m dagster dev -m pipeline.definitions

.PHONY: lab-m3
lab-m3: ## M3: cross-dataset leaderboard (simulator always; ULB, PaySim when present)
	$(PY) experiments/m03_leaderboard.py --seed $(SEED)

.PHONY: lab-m4
lab-m4: ## M4: calibration and the three-way expected-cost policy (needs results/lab/m3_leaderboard.json)
	$(PY) experiments/m04_decision.py --seed $(SEED)

.PHONY: lab-m4-conformal
lab-m4-conformal: ## M4: split conformal false-alert control over 1,000 splits, drift demo (needs results/lab/m3_leaderboard.json)
	$(PY) experiments/m04_conformal.py --seed $(SEED)

.PHONY: lab-m5
lab-m5: ## M5: selection bias from the review feedback loop (naive vs IPW), 200 repetitions
	$(PY) experiments/m05_selection_bias.py --seed $(SEED)

.PHONY: lab-m5-queue
lab-m5-queue: ## M5: analyst queue simulator (FIFO vs probability vs expected loss), Erlang-C validity
	$(PY) experiments/m05_queue.py --seed $(SEED)

.PHONY: lab-m6-redteam
lab-m6-redteam: ## M6: constrained black-box red-team vs the M3 winner, adversarial retraining
	$(PY) experiments/m06_redteam.py --seed $(SEED)

.PHONY: lab-m6-memo-sets lab-m6-memos
lab-m6-memo-sets: ## M6: regenerate the frozen memo sets (already committed; output must match the manifest)
	$(PY) experiments/m06_memo_sets.py --seed $(SEED)
lab-m6-memos: ## M6: rule verifier vs baselines on the frozen memo sets
	$(PY) experiments/m06_memos.py --seed $(SEED)
