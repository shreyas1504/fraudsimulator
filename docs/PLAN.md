---
name: FraudSimulator live upgrade
overview: "Product: AgentGuard, an open-source firewall and benchmark that decides in under 50 ms whether an AI agent's payment is what the user really authorized (signed mandates, prompt-injection defense, human-confirmation step-up). It ships first as a vertical slice with a live Agent Checkout Arena and the open AgentPay-Bench, on 100% free infrastructure. The research lab beneath it is the evidence base and is built after launch 1. Lab: rebuild FraudSimulator as a research-grade fraud decisioning lab aimed at quant and trading firms. Every claim is backed by a measured, reproducible number: leaky vs honest evaluation, a cost-based three-way decision policy, a selection-bias correction, an analyst queue simulator, and a cross-dataset leaderboard (ULB, PaySim, own simulator). Add-ons: offline/online feature parity, conformal false-alert guarantees, red-team evasion, and grounded SHAP alert memos. Built on a real data pipeline: Redpanda streaming, bronze/silver/gold Parquet layers in DuckDB, dbt, data contracts, and Dagster orchestration. Shipped live as a Streamlit app that reads precomputed results, plus a FastAPI + Redis serving path."
todos:
  - id: m0-foundation
    content: "M0: Repo restructure (fraudlab/ package, configs, Makefile, seeds), pinned deps, dataset download scripts, ruff + pytest + CI skeleton; delete duplicate .gitignore and __pycache__"
    status: pending
  - id: m1-leaky-vs-honest
    content: "M1: Leaky pipeline (copy of current code) vs honest pipeline (time split, in-pipeline scaling, val-tuned threshold, bootstrap CI); write 'Why my first fraud model lied'"
    status: pending
  - id: p0-product-brief
    content: "P0 (product): One-page PRD (thesis, personas, jobs-to-be-done, north-star metric, anti-goals), rename repo to agentguard, split packages agentguard/ (product) and fraudlab/ (evidence), free-infra guard (make doctor + CI job that reproduces with no secrets and no paid service), LICENSE (Apache-2.0 code, CC-BY data)"
    status: pending
  - id: agent-ops
    content: "P0b (Cursor, blocks everyone): multi-agent operating system: .agents/ board and task cards compiled from this plan, contracts/ (Mandate, payment_attempt event, model, decision-policy and results-JSON schemas), mk/ per-owner Makefile includes, extras groups in pyproject, scripts (agent_next, agent_claim, agent_done, check_ownership, run_agent.sh), pre-commit ownership hook, CI gate job with evidence files, branch protection + auto-merge, tag v0.0-ready"
    status: pending
  - id: x1-agent-sim
    content: "LAUNCH 1 / X1: Agent commerce simulator (in-process, seeded): users issue signed intent mandates (Ed25519), agents shop simulated merchants, build cart mandates and pay; benign sessions plus 7 attack types, each with ground truth and a taxonomy tag (OWASP LLM Top 10 / MITRE ATLAS)"
    status: pending
  - id: x2-firewall
    content: "LAUNCH 1 / X2: Layered firewall library with a 3-line SDK: L1 crypto (signature, nonce, expiry, cart-hash binding), L2 policy-as-code YAML, L3 rules-first intent verifier (LLM judge optional), L4 behavioral model; minimal expected-cost approve/step-up(human confirm)/decline policy; reason trace on every decision; hash-chained tamper-evident decision log; pluggable StateStore (memory default, Redis optional)"
    status: pending
  - id: x3-eval
    content: "LAUNCH 1 / X3: Pre-registered evaluation: catch rate per attack type per layer (ablation heatmap), catch rate at a fixed friction budget (north star), false blocks on benign, human confirmations per 1K payments, p99 latency; search-based adaptive attacker (LLM variant optional, outputs cached) with evasion-vs-budget curve before and after hardening"
    status: pending
  - id: x4-bench-demo
    content: "LAUNCH 1 / X4: Agent Checkout Arena (runs the REAL firewall in-process, no replay, no backend) deployed free; AgentPay-Bench v1.0 on Hugging Face Datasets with Zenodo DOI, scoring script and attack-pack contribution guide; launch post, GIF and 3-minute video"
    status: pending
  - id: x5-adapters
    content: "LAUNCH 2 / X5: Protocol adapters onto the canonical Mandate schema (AP2 first; x402 and Agentic Commerce Protocol next; verify current specs before implementing), schema_version + crypto-agility field, semver; stretch: MCP server exposing check_payment"
    status: pending
  - id: x6-upgrades
    content: "LAUNCH 3 / X6: Swap AgentGuard's simple behavioral model, cost policy and intent verifier for the lab's upgraded versions (leaderboard winner, calibrated three-way policy, grounded verifier) and report the measured improvement vs launch 1"
    status: pending
  - id: m2-simulator
    content: "M2: Transaction simulator (cards, merchants, devices, customer profiles) with card testing, account takeover, device-sharing rings, merchant collusion; per-row ground truth and scenario tags"
    status: pending
  - id: m2-features-parity
    content: "M2: Behavioral features in DuckDB (offline) and Redis (online), with a parity replay test asserting 0 mismatches"
    status: pending
  - id: m2b-streaming
    content: "M2b: Simulator producer publishes to Redpanda (with injected duplicates, late and malformed events); consumers write bronze Parquet and update Redis features; dead-letter topic"
    status: pending
  - id: m2b-lakehouse-dbt
    content: "M2b: Bronze/silver/gold Parquet layers in DuckDB; dbt-duckdb models for dedup, late-event handling and features, with dbt tests and lineage docs"
    status: pending
  - id: m2b-quality
    content: "M2b: Pandera data contracts and Dagster asset checks (nulls, ranges, freshness, label delay); quarantine table for bad records"
    status: pending
  - id: m2b-dagster
    content: "M2b: Dagster assets and daily partitions from ingest to dbt to train/score/policy/queue sim; idempotent reruns, backfills, output-hash reproducibility test"
    status: pending
  - id: m2b-metrics
    content: "M2b: Pipeline benchmark: events/sec, end-to-end latency p50/p99, duplicates removed, late events recovered, backfill hash match"
    status: pending
  - id: m3-leaderboard
    content: "M3: Model zoo (LogReg, RF, XGBoost, LightGBM, CatBoost, Isolation Forest) ranked on ULB, PaySim and simulator with bootstrap CIs and rank-stability analysis"
    status: pending
  - id: m4-decision
    content: "M4: Calibrated probabilities + approve/step-up/decline expected-cost policy vs best single threshold; Pareto plot and cost sensitivity; '$X saved per 10K'"
    status: pending
  - id: m4-conformal
    content: "M4: Conformal false-alert control (class-conditional split conformal) with empirical coverage over 1000 splits, plus a drift failure demo"
    status: pending
  - id: m5-selection-bias
    content: "M5: Feedback-loop label bias simulation; naive vs 1% random exploration vs IPW estimates against ground truth"
    status: pending
  - id: m5-queue
    content: "M5: Discrete-event analyst queue simulator; FIFO vs probability vs expected $ loss; backlog, p50/p95 time to review, $ caught within 24h"
    status: pending
  - id: m6-redteam
    content: "M6: Constrained black-box evasion attacker on simulator features; evasion rate vs budget before and after adversarial retraining"
    status: pending
  - id: m6-memos
    content: "M6: SHAP explained alerts + LLM case memo generated only from a facts packet, checked by a verifier; report ungrounded-claim rate"
    status: pending
  - id: m7-app
    content: "M7: Streamlit multipage app on precomputed artifacts (results, live stream replay, decision lab, queue sim, fraud rings, alert memos); deploy to Streamlit Community Cloud"
    status: pending
  - id: m7-serving
    content: "M7: FastAPI /score service using Redis online features + docker-compose; latency benchmark"
    status: pending
  - id: m8-writeup
    content: "M8: README with headline numbers, architecture diagram, demo GIF, docs/ write-ups per experiment, and resume bullets"
    status: pending
  - id: docs-adrs
    content: "Docs: ADR template + ~20 decision records (context, options considered, why chosen, why not others, evidence, when to revisit); write each ADR in the milestone where the decision is made"
    status: pending
  - id: docs-readme
    content: "Docs: layered README (30-second, 5-minute, deep-dive) with auto-generated headline numbers, decisions summary linking to ADRs, limitations, reproduce section, FAQ"
    status: pending
  - id: preregistration
    content: "Pre-register each experiment (hypothesis, metric, success threshold) in a commit before running it; publish results, including misses, in a negative-results section"
    status: pending
  - id: standout-rigor
    content: "Standout: CI regenerates results and fails if README numbers drift; Hypothesis property tests for policy and feature invariants; Holm correction on leaderboard comparisons; provenance (git SHA, config hash, data hash) in every results JSON"
    status: pending
  - id: standout-ops
    content: "Standout: chaos tests (kill consumer mid-batch, broker restart) proving no data loss; pipeline SLOs + runbooks; one simulated incident with a blameless postmortem"
    status: pending
  - id: standout-artifacts
    content: "Standout: model card, simulator datasheet, threat model, lab notebook, GitHub Pages write-up with Zenodo DOI, 3-minute video walkthrough, tagged releases per milestone"
    status: pending
  - id: stretch
    content: "Stretch only after launch 3: hidden-holdout submissions for AgentPay-Bench via GitHub Actions; MCP server wrapper. CUT from scope: Kalshi surveillance, Next.js frontend, champion/challenger, CatBoost, real Kafka, LaTeX PDF (replaced by a GitHub Pages write-up plus Zenodo DOI)"
    status: pending
isProject: false
---

# AgentGuard (formerly FraudSimulator): product plan and build plan

## Product decisions (principal PM view)

### Thesis
**"Agents can pay now. Who checks they should?"** AgentGuard is an open-source firewall and benchmark that decides, in under 50 ms, whether an AI agent's payment matches what the user actually authorized and wasn't manipulated on the way. The fraud decisioning lab (leaky vs honest, cost policy, selection bias, queue simulator, leaderboard, data pipeline) is the evidence that the product's numbers can be trusted. Product first, lab as proof.

### Who it is for
- **Primary**: fraud and risk engineers, payment platform builders and agent-framework teams who must answer "was this agent payment authorized and uncompromised?" and have no established tooling.
- **Secondary**: researchers who need a benchmark for agent-payment attacks, and hiring managers (quant, fraud, data engineering) who judge the author. The repo must make sense in 60 seconds.
- **Jobs to be done**: (1) check a payment before it clears, with an explainable reason; (2) measure how a defense fails against attacks, before attackers do; (3) tune how often the human is bothered versus how much risk is accepted.

### The calls I am making
1. **Product first, lab second.** The standout feature ships first as a vertical slice (launch 1). The foundation is built afterwards, in the order the product actually needs it. Reason: the original plan put the flagship at week 8-10 and risked nothing public existing.
2. **Two packages, one repo.** `agentguard/` is the product (SDK, firewall, bench, arena). `fraudlab/` is the evidence base (experiments, pipeline). Rename the GitHub repo to `agentguard`; the old FraudSimulator README story lives on as "Why my first fraud model lied".
3. **Deterministic first, LLM optional.** Everything ships and reproduces with zero API keys. An LLM judge or LLM attacker is an optional plug-in; its outputs are cached in the repo, so results stay reproducible and the project costs nothing to run.
4. **Real demo, not a replay.** The Agent Checkout Arena runs the actual firewall in the visitor's session (pure Python, in-memory state store). No backend, no queue, no database to host.
5. **Protocol-agnostic by design (future-proofing).** One canonical `Mandate` schema with `schema_version` and an algorithm field (crypto agility). AP2 is the first adapter; x402 and the Agentic Commerce Protocol follow. Agent payment specs will keep changing; the product shouldn't. Verify each spec's current state before implementing its adapter.
6. **Pluggable everywhere.** Layers, models, state stores (memory or Redis) and LLM judges are interfaces. New attack packs and detectors drop in without touching core.
7. **The benchmark is the moat.** AgentPay-Bench is versioned (v1.0 frozen, new attack packs as v1.x), maps every attack to the OWASP Top 10 for LLM Applications and MITRE ATLAS (so it stays relevant as threats evolve), is hosted on Hugging Face Datasets with a Zenodo DOI for citation, and accepts attack packs by pull request. A defense you can score is a standard others adopt.
8. **Auditable by construction.** Every decision has a reason trace, and decisions go into a hash-chained log, so tampering with history is detectable. This is what compliance teams ask for, and it costs about 50 lines.
9. **One event schema, one pipeline.** Card transactions and agent sessions share a single `payment_attempt` event with an optional `agent_context`. The Redpanda, dbt and Dagster pipeline is built once (launch 2) instead of twice.
10. **Honesty is the brand.** Data is simulated, and every page says so. Each claim is scoped, and each experiment shows where it breaks (for example, conformal guarantees under drift). This is "what this does not prove" in the README, and quant reviewers trust it more than bigger claims.

### North-star and success metrics
- **North star (pre-registered)**: attack catch rate at a fixed friction budget, for example at most 2 human confirmations per 1,000 benign agent payments. It combines security and customer experience in one number.
- **Guardrails**: false-block rate on benign sessions; p99 decision latency under 50 ms (excluding the optional LLM call).
- **Product-quality checks (not gates)**: five people understand what it does within 60 seconds of seeing the Arena; `pip install` to first `check()` in under 5 minutes; the live demo cold-starts in under 15 seconds.

### Anti-goals (what this is not)
- Not a production security system, and no real payment or customer data.
- No real payment rails, no real merchants attacked, and the attack generator only produces simulated sessions.
- No custom frontend, no Kalshi surveillance, no champion/challenger. They don't strengthen the one story.

### Free infrastructure only (decision and guard)
- **Code and CI**: public GitHub repo plus GitHub Actions (free for public repos).
- **Live demo**: Streamlit Community Cloud, with a Hugging Face Space mirror. Free apps sleep when idle, so the README leads with a GIF and a video, and the app shows a wake-up message.
- **Benchmark and docs**: Hugging Face Datasets (data), Zenodo (DOI), GitHub Pages (write-up and dbt docs), PyPI (the `agentguard` package). All free.
- **Heavy infrastructure runs on a laptop only**: Redpanda, Redis, Dagster, dbt and DuckDB via `docker-compose`. None of it is deployed, and the deployed demo doesn't need it (in-memory state store, precomputed results).
- **LLMs**: none required. Optional local Ollama, or a bring-your-own free-tier key typed into the app and never stored.
- **Data**: Kaggle datasets are free but license-restricted, so they are downloaded by script, not redistributed. Our simulated data is released under CC-BY.
- **Guard**: `make doctor` plus a CI job that runs the reproduce path with no secrets and no paid service. If anything needs a paid dependency, CI fails. Cost target: $0 per month.

### Risks and mitigations
- **Specs change or fade**: the adapter layer and canonical schema; ADRs record "when I would revisit".
- **"Simulated data isn't real"**: a simulator datasheet, sensitivity analysis over attack parameters, and wording that claims relative comparisons, not absolute real-world rates.
- **Crypto misuse**: only audited libraries (`cryptography` or PyNaCl), no custom primitives, and a threat model that states what is out of scope.
- **Misuse of the attack generator**: it only emits simulated sessions against simulated merchants, with responsible-use notes in the README.
- **Scope creep**: the cut line below, plus the launch gates.
- **Free-tier limits**: sleeping apps and memory caps are handled by keeping the demo stateless and small.

### Roadmap with four public launches
Each launch is a go/no-go gate: all tests for its features pass, `make reproduce` works on a fresh clone, and the README numbers test is green.

- **Launch 1 (about weeks 1-5): AgentGuard v1.** P0 product brief and repo cleanup, M0 foundation, M1 leaky-vs-honest story (fast credibility win), then X1-X4: agent simulator, firewall with SDK, pre-registered evaluation, Agent Checkout Arena, AgentPay-Bench v1.0. Ship the post, GIF and video.
- **Launch 2 (about weeks 6-9): the data engineering story.** M2 card simulator and feature parity, M2b Redpanda, bronze/silver/gold, dbt, Pandera, Dagster, pipeline benchmark, one chaos test. Agent sessions and card transactions run through the same pipeline. X5 protocol adapters.
- **Launch 3 (about weeks 10-13): the evidence base.** M3 cross-dataset leaderboard, M4 calibrated three-way policy and conformal, M5 selection bias and queue simulator, M6 deeper red-team and verified memos. Each upgrades something launch 1 shipped in a simple form.
- **Launch 4 (about weeks 14-15): polish.** Remaining app pages, serving latency benchmark, GitHub Pages write-up with Zenodo DOI, simulated incident postmortem, resume bullets.

### Cut line (what changed from the earlier plan)
- **Cut**: Kalshi surveillance, Next.js frontend, champion/challenger, CatBoost, real Kafka, LaTeX PDF, the live stream and fraud ring pages as launch requirements (they stay as optional app pages if time remains).
- **Narrowed**: chaos testing is one scenario (kill the consumer mid-batch); ADRs are written only for decisions actually made, about 15 rather than 24; the model zoo is LogReg, Random Forest, XGBoost, LightGBM and Isolation Forest.
- **Simplified for launch 1**: the firewall's behavioral layer uses a simple model on in-process features, the verifier is rules-only, and the cost policy is the minimal version. Launch 3 upgrades each of them and reports the improvement as a measured number.
- **Kept**: all five core experiments, the data pipeline, pre-registration, ADRs, the build-and-test gate rule.

## Positioning

The lab half of the project (`fraudlab/`) is **"a lab that measures how fraud systems fail, and fixes each failure with a number."** It is the evidence base for AgentGuard (see Product decisions above). Every README section leads with one measured result. The live Arena is the demo; the experiments and write-ups are what you talk about in interviews.

Design rules for the whole repo:
- Every headline number is produced by `make reproduce` from a fixed seed and saved to `results/*.json`. The README and the app read those files and never hard-code numbers.
- Every estimate has a confidence interval (bootstrap), and every comparison names its baseline.
- Each experiment states its own limitation (for example, conformal guarantees break under drift, and we show it).
- Remove any claim you can't measure. The old "90%" claim is replaced by the queue simulator result.

## What changes in the current code

- [fraud_engine.py](fraud_engine.py) has two bugs. They are kept on purpose as `fraudlab/eval/leaky.py` for experiment 1, then replaced:
  - Label-copy mode: `df['predicted_fraud'] = df['Class']`
  - Leaky evaluation: predicts on all rows, including training rows (`model.predict_proba(X_scaled)` then `confusion_matrix(y, y_pred)`); the scaler is fit on all data; the split is random rather than time-based.
- [app.py](app.py) is replaced by a multipage app that needs no upload.
- Delete the duplicate `.gitignore ` file (its name ends in a space) and the committed `__pycache__/` folder.

## Architecture

Data pipeline (shows data engineering end to end):

```mermaid
flowchart LR
    Producer[Simulator producer] -->|"transactions topic"| Redpanda[Redpanda broker]
    Redpanda --> BronzeSink[Bronze consumer]
    Redpanda --> FeatureConsumer[Feature consumer]
    Redpanda -.->|"malformed events"| DLQ[Dead letter topic]
    BronzeSink --> Bronze["Bronze: raw Parquet by date"]
    Bronze --> Silver["Silver: dedup, schema, late events"]
    Silver --> Gold["Gold: features and model inputs"]
    FeatureConsumer --> Redis[Redis online features]
    Gold -.->|"parity test"| Redis
    Gold --> ML[Train, score, policy, queue sim]
    Dagster[Dagster orchestration and asset checks] --- Silver
    Dagster --- Gold
    Dagster --- ML
```

Experiment layer:

```mermaid
flowchart TB
    subgraph data [Data sources]
        ULB[ULB Kaggle creditcard]
        PaySim[PaySim mobile money]
        Sim[Own simulator with attacks]
    end
    subgraph offline [Offline lab]
        DuckDB[DuckDB feature store]
        Zoo[Model zoo and leaderboard]
        Calib[Calibration and conformal]
        Decision[Three-way cost policy]
        Bias[Selection bias and IPW]
        Queue[Analyst queue simulator]
        RedTeam[Red-team evasion]
        Memo[SHAP facts and verified memos]
    end
    subgraph online [Online path]
        Redis[Redis velocity features]
        API[FastAPI score endpoint]
    end
    Results[results JSON and figures]
    App[Streamlit live app]
    Readme[README and docs write-ups]

    ULB --> Zoo
    PaySim --> Zoo
    Sim --> DuckDB --> Zoo
    Sim --> Redis --> API
    DuckDB -.->|"parity test: 0 mismatches"| Redis
    Zoo --> Calib --> Decision --> Queue
    Zoo --> Bias
    Zoo --> RedTeam
    Zoo --> Memo
    Decision --> Results
    Bias --> Results
    Queue --> Results
    RedTeam --> Results
    Memo --> Results
    Results --> App
    Results --> Readme
```

## Repo layout

```
agentguard/    (the product, pip-installable)
  mandate.py  adapters/ (ap2.py, x402.py, acp.py)  firewall.py  policy.yaml schema
  layers/ (crypto.py, policy.py, intent.py, behavior.py)  decision.py  decision_log.py (hash chain)
  state/ (memory.py, redis.py)  sim/ (agents.py, merchants.py, attacks/ packs)  bench/ (score.py, taxonomy.py)
fraudlab/      (the evidence base)
  data/        ulb.py  paysim.py  simulator/ (entities.py, behavior.py, attacks.py)
  features/    offline_duckdb.py  online_redis.py  definitions.py
  models/      zoo.py  calibrate.py  conformal.py
  eval/        leaky.py  honest.py  bootstrap.py  leaderboard.py
  decision/    costs.py  policy.py
  bias/        feedback_loop.py  ipw.py
  queue/       des.py  policies.py
  redteam/     attacker.py  constraints.py
  explain/     shap_facts.py  memo.py  verifier.py
  streaming/   producer.py  bronze_sink.py  feature_consumer.py  schemas.py (Pandera contracts)
pipeline/      Dagster definitions: assets/ (ingest, dbt, train, score, policy, queue), checks/, partitions.py
dbt/           dbt-duckdb project: models/silver/, models/gold/, tests/, docs
lake/          bronze/ silver/ gold/ Parquet (git-ignored)
experiments/   01_leaky_vs_honest.py ... 08_memos.py   (each writes results/*.json + figures/)
configs/       costs.yaml  simulator.yaml  queue.yaml
app/           Home.py  pages/
api/           main.py
.agents/       board.json  tasks/  handoff/  DECISIONS_NEEDED.md  requests.md  STOP
contracts/     schemas (Mandate, payment_attempt, Detector, DecisionPolicy, results envelope)
mk/            product.mk (Claude A)  lab.mk (Claude B)
scripts/       agent_next  agent_claim  agent_done  check_ownership  run_agent.sh  download_data.py
results/gates/ gate evidence JSON per task (git SHA, pass/fail)
tests/         Makefile  docker-compose.yml  .github/workflows/ci.yml
docs/          experiments/  decisions/ (ADRs)  preregistration/  runbooks/  postmortems/
               model-card.md  simulator-datasheet.md  threat-model.md  lab-notebook.md  glossary.md
site/          GitHub Pages write-up (mkdocs), dbt docs, benchmark page
```

Data: ULB from Kaggle (`mlg-ulb/creditcardfraud`), PaySim from Kaggle (`ealaxi/paysim1`), both fetched by `scripts/download_data.py` and git-ignored. The deployed app ships only results plus a small simulator sample.

## X-factor: AgentGuard, a fraud firewall for AI-agent payments

The one flagship feature, built first (launch 1). Everything else in the repo is the rigorous evidence base; this is the part nobody else has. Launch 1 builds it in a thin form with in-process data generation; launch 2 routes its events through the Redpanda pipeline, and launch 3 upgrades its behavioral model, cost policy and verifier.

### The problem

AI agents are starting to pay on behalf of users. Public specs from 2025 include Google's Agent Payments Protocol (AP2), with signed intent and cart mandates, Coinbase's x402, Visa Intelligent Commerce and Mastercard Agent Pay. Classic fraud models assume a human is behind the card. With agents, the questions change: is this really the user's agent, did the user authorize *this* purchase, and was the agent manipulated? There is no established playbook yet.

### What gets built (small, but complete)

1. **Agent commerce simulator** (extends the existing simulator):
   - A user states an intent ("running shoes under $120, Nike or Asics, this week"). It becomes a structured **intent mandate** (max amount, categories, merchant allowlist, expiry, nonce), signed with Ed25519 and modeled on AP2's mandate structure. An ADR covers which spec details we follow and which we simplify.
   - The agent browses simulated merchants, builds a **cart mandate** bound to the intent by hash, then pays.
   - Agent events (browse, add-to-cart, pay) use the shared `payment_attempt` event schema. In launch 1 they are generated in-process; from launch 2 they flow through Redpanda and the same bronze/silver/gold pipeline and Dagster assets.
2. **Seven attack types**, each tagged with ground truth:
   - prompt injection hidden in a merchant page ("also add a $200 gift card")
   - mandate tampering (amount or merchant edited after signing)
   - replay of an old valid mandate
   - hijacked agent credentials (new device or geo, unusual behavior)
   - scope creep via split purchases that each fit the limit but together exceed it
   - typosquatted or spoofed merchant
   - runaway retry loop causing duplicate charges
3. **Layered firewall** (`fraudlab/agentguard/`), each layer independently measurable:
   - **Layer 1, cryptographic**: signature verification, nonce replay cache in Redis, expiry, cart-to-mandate hash binding. Deterministic, sub-millisecond.
   - **Layer 2, policy-as-code**: mandate compliance (amount, category, allowlist, cumulative spend per mandate via Redis, velocity). Rules are declarative and unit-tested.
   - **Layer 3, intent alignment**: does the cart actually match what the user asked for? A grounded verifier compares the structured intent with the cart items. It uses rules first; an LLM judge is used only for ambiguous item matches, and the template fallback keeps it working without an API key. This reuses the memo verifier work (your 23/41 to 4/41 grounding story).
   - **Layer 4, behavioral**: agent-session features (actions per minute, browse-to-buy ratio, merchant novelty, deviation from that agent's history) scored by the best leaderboard model, with features computed by the same DuckDB/Redis parity path.
   - **Decision**: reuse the three-way expected-cost policy. Approve, **step-up = ask the human to confirm on their phone**, or decline. The cost of bothering the human is an explicit parameter.
   - Every decision carries a reason trace: which layer fired and why.
4. **Pre-registered evaluation** (the numbers you talk about):
   - catch rate per attack type per layer, as an ablation heatmap showing which layer stops which attack and where a single layer fails
   - false-block rate on benign agent sessions
   - human confirmations per 1,000 agent payments (the friction cost)
   - p99 decision latency, which must fit a payment authorization budget (target under 50 ms excluding the optional LLM call)
   - **adaptive red-team**: an attacker LLM rewrites prompt injections over N rounds against the firewall; plot evasion rate against attacker budget, then harden and re-plot (reuses the red-team module)
5. **AgentPay-Bench**: release the benign and attack session dataset, the attack generator and a scoring script, so others can evaluate their own agent firewalls. This becomes an open benchmark (replacing the generic "open leaderboard" stretch item) and is the main GitHub-stars driver.
6. **Agent Checkout Arena** (live demo page, the attention grabber): type an intent, watch the agent shop step by step, toggle an attack (for example, inject a hidden prompt into a merchant page), and watch the four layers light up with the decision, its reason trace and a short verified memo.

### Why this over the other frontier options (ADR-021)

- **Federated cross-bank learning**: valuable, but banks and Swift are already running pilots, and a 5-bank simulation is harder to make visually convincing.
- **Graph neural network mule detection**: well-researched, already in production at vendors, and our fraud ring graph covers the core idea.
- **Behavioral scam-in-progress detection**: needs real device telemetry to be credible; simulation is weak.
- **Private set intersection**: impressive cryptography, but a narrow demo with less ML or data content.
- **Agent payments**: a new problem with no incumbent solution, standards being written now, and it reuses every module in this repo.

### X-factor gate (acceptance tests)

- Signature, replay, expiry and hash-binding tests: every tampered mandate rejected, every valid one accepted (property tests with random mutations).
- Policy rules: unit tests per rule, including the split-purchase cumulative case.
- The intent verifier catches 100% of planted mismatches in a fixed test set, and its false-mismatch rate on benign carts stays under the pre-registered threshold.
- End-to-end: every attack type is generated, flows through Redpanda and Dagster, and gets a decision with a reason trace.
- The latency benchmark meets its budget. The red-team curve and ablation heatmap are generated from results JSON. AgentPay-Bench's scoring script reproduces the published numbers on a fresh clone.

## Data engineering pipeline (Redpanda + Dagster + dbt)

- **Ingestion**: the simulator producer publishes JSON or Avro events to a Redpanda `transactions` topic, keyed by card ID so each card's events stay in order. It deliberately injects about 0.5% duplicates, about 2% late events (out of order by up to 6 hours) and about 0.1% malformed records, so the pipeline has real problems to solve.
- **Consumers**:
  - Bronze sink: batches events into Parquet partitioned by `event_date`, at-least-once delivery, committing offsets only after each write.
  - Feature consumer: updates Redis sorted sets in event time; malformed events go to a `transactions.dlq` topic.
- **Layers** (DuckDB over Parquet, transformed with `dbt-duckdb`):
  - silver: deduplicate on `event_id`, enforce the schema, and route late events to the correct partition using a watermark
  - gold: velocity and behavior features, labels joined with realistic chargeback delay (this feeds experiment 3), model input tables
  - dbt tests (unique, not_null, accepted_values, custom range tests) and `dbt docs` lineage graph
- **Data quality**: Pandera contracts at ingestion, plus Dagster asset checks for null rates, amount ranges, freshness, row-count anomalies and label delay. Failing records go to a quarantine table instead of breaking the run.
- **Orchestration (Dagster)**: daily-partitioned assets run ingest, then dbt silver and gold, then train, score, the decision policy and the queue simulation, with results written to JSON. Reruns are idempotent (overwrite the partition). Backfills run over any date range. A reproducibility test reruns a partition and compares output hashes.
- **Parity, upgraded**: the add-on parity test now compares two real paths: streaming Redis features vs batch gold features, over every event.
- **Measured numbers**: sustained events per second, end-to-end latency p50/p99 (from producing an event to its feature appearing in Redis), duplicates removed, late events recovered, records quarantined, and backfill hash match.
- **Local stack**: `docker-compose up` starts Redpanda, Redis, the Dagster web UI and the API. CI runs the pipeline on a small partition (Redpanda via testcontainers, or an in-memory fake for unit tests).

## Core experiments (your five)

### 1. Same model, two reports: "Why my first fraud model lied"
- Leaky: the current code path (scaler fit on all rows, random split, scored on all rows, threshold picked on test).
- Honest: time-ordered split using `Time` (train, validation, test), scaling inside an sklearn `Pipeline`, threshold chosen on validation, metrics on test only, 1,000-sample bootstrap CI.
- Ablation: add one fix at a time, so the README shows which fix accounts for how much inflation.
- Output: leaky PR-AUC vs honest PR-AUC (with CI), plus a waterfall chart of the inflation by cause.

### 2. Three-way decision: approve, step-up or decline
- Calibrate scores first (isotonic regression on validation); report reliability curves and Brier score, because expected-value decisions need calibrated probabilities.
- Expected cost per transaction with fraud probability `p` and amount `A`. `configs/costs.yaml` defines review cost `c_r`, good-customer friction `c_f`, false-decline cost `c_d` and step-up catch rate `s`:
  - approve: `p * A`
  - step-up: `c_r + (1 - p) * c_f + p * (1 - s) * A`
  - decline: `(1 - p) * c_d`
  - choose the action with the lowest expected cost
- Baseline: the best single approve/decline threshold, tuned on validation for the same cost function.
- Outputs: a Pareto curve of $ saved vs good customers bothered per 10K, "$X saved per 10K transactions vs the best single threshold" with CI, and a sensitivity heatmap over `c_f` and `s`, so the result doesn't rest on one cost guess.

### 3. Hidden label bias from the feedback loop
- Use simulator and ULB data, where the ground truth is known but hidden from the learner.
- Simulate rounds: a legacy model flags its top-k alerts per day, only reviewed alerts get labels, and unreviewed fraud surfaces later as chargebacks for a fraction `q`, after a delay.
- Compare three learners and estimators:
  - naive (train on observed labels only)
  - plus a 1% random exploration sample
  - IPW, weighting each label by `1 / P(reviewed | x)`; the propensity is known exactly from the logging policy, `1` above the cutoff and `epsilon` below, so the estimator is unbiased
- Measure the bias of the estimated fraud rate and model recall vs ground truth, the variance cost of IPW (and clipped or self-normalized IPW), and how model quality changes over rounds.
- Output: a plot of the naive estimate drifting away from the truth while the IPW estimate tracks it.

### 4. Analyst queue simulator
- Discrete-event simulation (`heapq`, no extra dependencies): alerts arrive at the simulator timestamps, `N` analysts each clear `mu` alerts per hour, with a 24-hour deadline.
- Queue orderings: FIFO, by fraud probability, and by expected $ loss (`p * A`).
- Metrics: backlog over time, p50 and p95 time to review, $ caught within 24 hours, and alerts expired.
- Sweep analyst headcount to produce a staffing curve ("$ caught vs analysts").
- This is the measured replacement for the old 90% claim.

### 5. Own simulator plus a cross-dataset leaderboard
- Simulator (`fraudlab/data/simulator/`):
  - entities: cards, customers (spend profile, home geo, active hours), merchants (MCC, risk), devices, IPs
  - normal behavior from per-customer Poisson arrival and lognormal amounts
  - attacks, each tagged with a `scenario` label: card-testing bursts, account takeover (new device, new geo, then cash-out), fraud rings sharing devices and IPs, merchant collusion (refund and bust-out patterns)
- Model zoo: LogReg, Random Forest, XGBoost, LightGBM, CatBoost, Isolation Forest, all behind one `fit` / `predict_proba` interface.
- Metrics per dataset: PR-AUC, recall at 1% false-positive rate, and $ cost under the experiment-2 policy, each with bootstrap CI.
- Output: a rank table across ULB, PaySim and the simulator, plus Kendall's tau between rankings. Target sentence: "Model X ranks first on one dataset and third on another."

## Add-ons (chosen for quant interviews)

1. **Offline/online feature parity**: velocity features (transactions per card in 1h and 24h, distinct devices per card in 24h, amount vs the card's 30-day median) defined once in `features/definitions.py`. They are computed with DuckDB window queries offline, and with Redis sorted sets (`ZADD` by event time, `ZCOUNT` over the window) online. A parity test replays the full simulator stream through Redis and asserts 0 mismatches against DuckDB. Edge cases to pin down: window boundary inclusivity, ties on the same timestamp, late events. CI uses `fakeredis`.
2. **Conformal false-alert control**: class-conditional split conformal on legitimate calibration scores. The threshold is the `ceil((n+1)(1-alpha))`-th order statistic, which guarantees a false-alert rate of at most `alpha`. Show empirical false-alert rates over 1,000 random splits staying under the bound, then show the guarantee breaking under simulated drift (an honest limitation).
3. **Red-team evasion**: a black-box attacker on simulator features. Only realistic features can change (amount, time, merchant category, splitting a purchase into smaller ones); history-based features stay fixed. Budget = query count and max change. Plot evasion rate vs budget, retrain with the adversarial examples, re-plot, and report the clean-accuracy cost of retraining.
4. **Explained alerts with a verified memo** (replaces the earlier "AI copilot" idea): SHAP top-k contributions become a structured facts packet. The LLM writes a case memo using only those facts, and a verifier (rule-based number and feature matching, plus an LLM judge) flags any claim not backed by the packet. Report the ungrounded-claim rate before and after the verifier, mirroring your 23/41 to 4/41 work. Without an API key, a template fallback keeps the public demo working.

Stretch (only after launch 3): hidden-holdout benchmark submissions via GitHub Actions, and an MCP server wrapper for `check_payment`. Champion/challenger, Kalshi surveillance and a Next.js frontend are cut (see Product decisions).

## Ideas kept from the earlier plan

- **Live transaction stream**: kept as an app page replaying the simulator test set, with the three-way decision shown per transaction and running $ blocked / $ lost / customers bothered counters.
- **SHAP**: merged into add-on 4.
- **Fraud ring graph**: kept as an app page (`networkx` + `pyvis`) built from the simulator's device-sharing rings; it also serves as a visual check of attack realism.
- **FastAPI + Docker + CI**: kept, now carrying the Redis online-feature path.
- **Next.js rewrite**: cut. Rigor and measured numbers matter more than a custom frontend, and it adds hosting complexity.

## Documentation: every decision explained

### Decision records (ADRs) in `docs/decisions/`

Each decision gets a short file, `ADR-NNN-title.md`, using one template:
- **Status**: accepted, superseded or revisit
- **Context**: what problem forced the decision
- **Options considered**: 2-4 alternatives, with honest pros and cons for each
- **Decision**: what was chosen and why
- **Why not the others**: one specific reason per rejected option
- **Evidence**: link to a benchmark, experiment or results JSON wherever possible (a decision backed by a number beats an opinion)
- **Consequences**: what this costs us, and the trade-offs accepted
- **When I would revisit**: the condition that would change the decision (for example, "data over 100 GB, so move from DuckDB to Spark")

Write each ADR during the milestone where the decision is made, not at the end.

Planned ADRs:

Evaluation and modeling:
- **ADR-001 Time-based split vs random split**: fraud patterns change over time, so a random split leaks future patterns into training. Evidence: experiment 1.
- **ADR-002 PR-AUC, recall at a fixed false-positive rate, and $ cost vs accuracy or ROC-AUC**: with 0.17% fraud, accuracy is about 99.8% for "approve everything", and ROC-AUC hides poor precision.
- **ADR-003 Isotonic vs Platt calibration**: compare Brier score and reliability curves; isotonic is non-parametric but needs enough data.
- **ADR-004 Three-way expected-cost policy vs a single threshold**: a threshold ignores transaction amount and the step-up option.
- **ADR-005 Gradient-boosted trees vs deep learning for tabular data**: cite tabular benchmark literature plus our own leaderboard.
- **ADR-006 Own simulator vs public datasets only**: ULB is PCA-anonymized with no card IDs, so behavior features are impossible; PaySim has no devices or merchants.
- **ADR-007 Exploration + IPW vs naive labels vs doubly robust estimation**: doubly robust is noted as future work.
- **ADR-008 Class-conditional split conformal vs tuning a threshold on validation**: a guarantee vs an estimate; the cost is that it assumes exchangeable data.
- **ADR-009 Grounded facts packet + verifier vs free-form LLM or RAG memos**: the memo can only state verifiable facts.
- **ADR-010 heapq discrete-event simulation vs SimPy**: no dependency and full control; SimPy is fine too.

Data engineering:
- **ADR-011 Redpanda vs Apache Kafka vs Kinesis**: Kafka API compatible, a single binary with no JVM or ZooKeeper, easy to run locally; trade-off: smaller ecosystem. The code stays portable to Kafka.
- **ADR-012 Dagster vs Airflow vs Prefect**: asset-based lineage, partitions and backfills, built-in asset checks, good local dev; trade-off: Airflow appears in more job postings.
- **ADR-013 DuckDB + Parquet vs Spark vs Postgres**: single-node data at this scale, no ops, reads Parquet natively; Spark is overkill under about 100 GB.
- **ADR-014 Plain Parquet vs Iceberg or Delta Lake**: simplicity now; Iceberg is the upgrade path for schema evolution and time travel.
- **ADR-015 dbt vs hand-written SQL or pandas**: tests, lineage and docs for free.
- **ADR-016 Pandera vs Great Expectations**: lightweight and dataframe-native.
- **ADR-017 At-least-once delivery + idempotent dedup vs exactly-once transactions**: simpler, and correctness is proven by the dedup and chaos tests.
- **ADR-018 Redis sorted sets vs Feast or another managed feature store**: shows the mechanics directly; Feast is noted as the production path.

Product and serving:
- **ADR-019 Streamlit on precomputed results vs a Next.js app vs live retraining**: fast to ship, cheap to host, deterministic numbers.
- **ADR-020 FastAPI vs Flask vs gRPC**: async, typed request schemas, auto-generated docs.

X-factor:
- **ADR-000 Product first, lab second, and the cut line** (why the flagship ships first and what was cut).
- **ADR-021 Agent payment firewall vs federated learning, graph neural networks, behavioral detection or private set intersection** (reasoning in the X-factor section).
- **ADR-022 Which agent payment spec to model (AP2 mandates vs x402 vs card-network agent tokens)**, and what we simplify.
- **ADR-023 Ed25519 vs ECDSA for mandate signatures**: speed, deterministic signatures, simple library support.
- **ADR-024 Rules-first intent verifier with an LLM only for ambiguous matches vs LLM-only**: latency, cost, determinism and testability.
- **ADR-025 Free-infrastructure-only policy**: what runs where (laptop vs free hosts), and why no paid LLM or database is allowed.
- **ADR-026 Canonical mandate schema plus adapters vs coding to one protocol**: survives spec churn.
- **ADR-027 Hash-chained decision log vs plain logging**: tamper evidence for audit.
- **ADR-028 In-process real demo vs hosted backend**: free, stateless, and honest.

Note: ADRs are written only for decisions actually made; the list above is the candidate set, about 15 are expected to be written.

### README structure (layered for three reading times)

1. Title, one-line pitch, live demo link, badges (CI, reproducible, coverage), 3-minute video
2. **Headline results**: auto-generated from `results/*.json`, each number with a CI and a link to its experiment
3. **30-second version**: the problem, what I built, the three most surprising findings
4. **Why my first fraud model lied**: the leaky vs honest story
5. **Architecture**: the pipeline and experiment diagrams
6. **Experiments**: one block each, covering question, pre-registered hypothesis, method, result, limitation, and a link to `docs/experiments/`
7. **Data pipeline**: flow, guarantees, benchmark numbers
8. **Key decisions**: one line each for "chose X because..." and "not Y because...", linking to the ADRs
9. **What didn't work**: negative results and dead ends
10. **Limitations and what would change my mind**
11. **If this ran at a real bank**: what transfers, what doesn't, what I'd do first
12. **Reproduce**: `make reproduce`, hardware used, runtime, expected output hashes
13. **Repo map** and **FAQ** (the questions I expect in interviews, with short answers)

## What makes it stand out (things most projects skip)

Rigor:
- **Pre-registration**: before running each experiment, commit its hypothesis, metric and success threshold under `docs/preregistration/`. The git timestamp proves the goalposts didn't move. Report misses honestly. Quant firms treat this as research hygiene.
- **README numbers are tested**: CI reruns a small, fast version of the experiments and fails if a README number no longer matches `results/`. The README can't drift from the code.
- **Provenance in every result**: each results JSON stores the git SHA, config hash, data hash, seed and runtime.
- **Multiple-comparison correction**: the leaderboard uses Holm-corrected paired bootstrap tests, so "model A beats model B" is a statistical claim, not a guess from one number.
- **Property-based tests** (Hypothesis): invariants such as "expected cost never decreases as fraud probability rises for approve", "the velocity count never goes negative" and "dedup is idempotent".

Operations (rare in student projects):
- **Chaos tests**: kill the consumer in the middle of a batch, restart the broker, replay the topic, and prove there is no data loss and no double counting.
- **SLOs and runbooks**: pipeline freshness and latency targets, error budgets, and a runbook entry for every Dagster check ("if this fails, do this").
- **One simulated incident with a blameless postmortem**: for example, a schema change upstream silently breaks a feature; show detection, impact in dollars, fix and prevention. Interviewers rarely see this from candidates.

Communication:
- **Model card** for the champion model and a **datasheet** for the simulator: what each is for, what it isn't, and the known biases.
- **Threat model**: who attacks the system, how, and which experiment covers each threat (links to the red-team results).
- **Lab notebook** (`docs/lab-notebook.md`): dated entries including dead ends; it shows how you think.
- **Technical report PDF**: an 8-10 page, arXiv-style write-up of the experiments. It's easy to attach to applications and stands out with research teams.
- **Tagged releases per milestone** (v0.1 ... v1.0) with a changelog, so the history reads as a deliberate project.
- **Glossary** for non-specialist readers (step-up, chargeback, propensity, conformal).

## Live deployment

- Streamlit Community Cloud: the app loads `results/*.json`, figures and a small simulator sample, so there are no large CSVs and no retraining at startup. Pages: **Agent Checkout Arena (landing page)**, Results overview, Leaky vs Honest, Leaderboard, Decision Lab (interactive cost sliders that recompute the policy on cached scores), Queue Simulator (headcount and ordering sliders), Live Stream, Fraud Rings, Alert Memos.
- The live app is stateless and free: it runs the real firewall in-process with an in-memory state store, plus precomputed results. Mirror it to a Hugging Face Space. No paid host, no database.
- Serving (local only): `docker-compose up` starts FastAPI and Redis. Report p50/p99 `/score` latency, including the feature lookup. It is not deployed publicly; the benchmark numbers and a recorded demo stand in for it.
- Package: publish `agentguard` to PyPI (free) once launch 1 passes its gate.

## Multi-agent operating model: three workers, one board

Three AI workers build this in parallel, back to back, with no human in the loop between tasks. This only works if they cannot collide and cannot skip tests, so the rules are enforced by files, scripts and CI, not by good intentions.

Assumptions: the two Claude workers are Claude Code sessions (terminal agents in full-auto mode) that can read and write the repo; the third is this Cursor chat. A claude.ai browser chat cannot touch the repo and would not work for this. Claude Code flags and Cursor CLI availability must be checked against your installed versions.

### Roles and tracks

- **Cursor chat = Integrator and Release Captain** (owns the shared surface and quality):
  - P0, M0 and `agent-ops` first, alone, before the others start (about 2-3 days). Nothing else begins until tag `v0.0-ready`.
  - Writes every pre-registration before the owning worker runs that experiment, so the person setting the goalposts is not the one measuring them.
  - Builds the Agent Checkout Arena and all app shell pages (X4, M7) once the firewall gate passes, plus README, ADR review, site, CI, release tags and the launch gates.
  - Reviews worker output, resolves integration problems, and runs the launch checklist.
- **Claude A = Product engine** (`agentguard/`): X1 agent simulator, X2 firewall and SDK, X3 evaluation and attacker, X5 protocol adapters, X6 upgrades.
- **Claude B = Lab and data** (`fraudlab/`, pipeline): M1 leaky vs honest, M2 simulator and parity, M2b streaming, dbt, quality and Dagster, M3 leaderboard, M4 policy and conformal, M5 bias and queue, M6 red-team and memos.

Order inside a track is strict: one task at a time, gate before the next. Tracks run in parallel because they touch different files. This replaces "nothing runs in parallel" from the old build rule with "nothing runs in parallel inside a track, and tracks never share files".

Dependencies between tracks (the only places a worker waits):
- Everyone waits for `v0.0-ready` (contracts and tooling).
- X3 and every lab experiment wait for their pre-registration from Cursor.
- X4 (Arena) waits for the X2 and X3 gates.
- X6 waits for M3 and M4 results from Claude B.
- Pipeline routing of agent events (launch 2) waits for X1's event output.

When blocked, a worker takes its next unblocked task; if none, it writes `idle` to the board and stops cleanly.

### Contract first (why they will not collide)

`contracts/` is defined once in `agent-ops` and is the only shared code. It holds JSON Schemas plus typed Python stubs for: the canonical `Mandate`, the `payment_attempt` event (with optional `agent_context`), the `Detector` model interface (`fit`, `predict_proba`), the `DecisionPolicy` interface, and the results-JSON envelope (git SHA, config hash, data hash, seed). Tracks code against these; changing a contract requires a request to Cursor and a version bump.

### File ownership (enforced, not suggested)

- **Cursor owns**: root files (`pyproject.toml`, `Makefile`, `.github/`), `contracts/`, `docs/` (ADRs, prereg, runbooks, glossary), `app/Home.py` and shared app shell, `site/`, `scripts/`, `.agents/` tooling, `README.md`.
- **Claude A owns**: `agentguard/**`, `tests/agentguard/**`, `experiments/x*`, `configs/agentguard/**`, `results/agentguard/**`, `mk/product.mk`, `app/pages/agent_*`.
- **Claude B owns**: `fraudlab/**`, `streaming/**`, `pipeline/**`, `dbt/**`, `tests/fraudlab/**`, `experiments/m*`, `configs/lab/**`, `results/lab/**`, `mk/lab.mk`, `docker-compose.lab.yml`, `app/pages/lab_*`.
- Dependencies: `pyproject.toml` pre-declares extras groups (`product`, `lab`, `app`, `dev`) containing every planned library, so workers rarely need edits. A missing package goes in `.agents/requests.md` for Cursor.
- `scripts/check_ownership.py` reads the branch name (`agent/<worker>/<task>`) and fails a commit or CI run that touches files outside that worker's paths.
- The root `Makefile` only includes `mk/product.mk` and `mk/lab.mk`, so no one edits the same file.

### Shared state: the board

All coordination goes through git-tracked files, so a fresh session can resume with zero memory:
- `.agents/board.json`: every task with `owner`, `depends_on`, `status` (todo, claimed, in_review, done, blocked), `attempts`, and `gate_evidence` path.
- `.agents/tasks/<id>.md`: one card per task, compiled from this plan: goal, files allowed, acceptance tests (copied from the milestone gate), whether a pre-registration is required, definition of done.
- `.agents/handoff/<worker>.md`: what was done, what is next, surprises, and open questions. Written at the end of every task.
- `.agents/DECISIONS_NEEDED.md`: questions only you can answer. Workers append and keep going on other tasks.
- `.agents/requests.md`: cross-owner change requests (dependencies, contract changes).
- `.agents/STOP`: if this file exists, every worker finishes its commit and exits.

Scripts that make the loop deterministic:
- `agent_next <worker>`: prints the next claimable task (right owner, dependencies done, pre-registration merged), or `idle`.
- `agent_claim <task>`: sets `claimed` and creates the branch `agent/<worker>/<task>` in that worker's own git worktree.
- `agent_done <task>`: refuses to mark `done` unless `results/gates/<task>.json` exists, says pass, and matches the current git SHA. Gate evidence comes from `make gate TASK=<id>`, which dispatches to the owner's `mk/*.mk`.

### The loop every worker runs (the "workhorse")

1. `scripts/agent_sync` (rebase onto main if the branch was never pushed, merge main in if it was); read this plan, the board and your handoff file.
2. `agent_next` to pick the next task; if `idle`, write it to the board and stop.
3. `agent_claim`; read the task card; write failing tests first.
4. Build until `make gate TASK=<id>` passes. Same failure three times: mark `blocked`, write the blocker and what was tried to the handoff, move to the next unblocked task.
5. Update ADR draft, lab notebook and results JSON (Cursor writes the finished ADR and README text); commit in small steps.
6. Bring the branch up to date with main again and re-run the gate on that exact commit, then push the branch once and open a PR for review. Only the merge queue merges: it re-runs the gate and the ownership check in a clean worktree and pushes main after each merge.
7. `agent_done`, write the handoff, then go straight back to step 1.

Hard rules: no force push, no deleting other workers' branches, no files outside ownership, no secrets, no paid service or API key, no skipping or weakening a test to get green (changing a gate test needs a request to Cursor), no claim in docs without a results file.

### Working in parallel without hiccups

Three workers merge into one `main` all day. This section was added after 2026-12-14, when GitHub PR checks were red
because GitHub's `main` was stale, shared files conflicted between parallel merges, a script rewrote finished
branches, gate specs measured the wrong files, two workers took the same request number, and one benchmark put a
timing-dependent count into the determinism hash (requests REQ-5 to REQ-13 in `.agents/requests.md`).

**Definition of "ready to merge" (all must hold at the moment of `agent_done`):**
1. The branch is current: `main` is an ancestor of the branch tip. `agent_done` refuses otherwise.
2. `make gate TASK=<id>` passed on that exact tip (the gate record's SHA is the tip, or only bookkeeping files changed
   after it). `agent_done` refuses otherwise.
3. Nothing outside the worker's paths changed relative to `main` (`scripts/check_ownership.py --base main`, also run by
   the gate).
4. Results files were produced at a clean commit (provenance `git_dirty: false`). The gate checks the committed results
   files with `scripts/check_results.py --require-clean` before it reproduces them.

**Only the merge queue merges, and it keeps one `main`.** `scripts/merge_queue.py` re-runs each finished branch's gate in
a clean worktree, merges it, and pushes `main` to GitHub after every merge (never forced). Nobody merges a PR by hand
and `agent_done` never enables auto-merge. Until a push succeeds (decision D-7), GitHub's `main` lags the local one and
its PR checks are informational only: the local merge queue's verdict is the check.

**Shared files are append-only and conflict-free by construction.**
- In shared files, one entry per line. Registries such as `LAB_REPRODUCE` get one line per entry
  (`LAB_REPRODUCE += experiments/<x>.py`), or one include file per task, never a shared wrapped line.
- Request and decision IDs carry the worker letter (A = claude-a, B = claude-b, C = cursor): `REQ-B-12`, `REQ-A-10`,
  `D-C-11`. Check main before taking a number: `scripts/agent_next_id REQ <worker>` (or `D`) reads main's copy and this
  checkout's copy and prints the next free one. REQ-1 to REQ-13 and D-1 to D-11 keep their old numbers.
- `.agents/status/<task>.json` is written only by the agent scripts. When `agent_sync` hits a conflict only in status
  files, it keeps the branch's own copy and carries on; any other conflict stops it cleanly.

**Branches are never rewritten after they are pushed.** `scripts/agent_sync` rebases a branch that was never pushed and
merges `main` into one that was; it leaves a branch whose task is done alone, because its gate record pins the commit.
Never force-push. The ownership hook understands that merge: in a merge commit it checks only the files that differ from
the merged-in `main` (`git diff --cached --name-only MERGE_HEAD`), not everything `main` brings in.

**Gate specs are checked when written.** A card's `coverage.paths` must name the task's own files, or a directory that
contains them, as paths (never module names). `scripts/build_board.py` refuses a board that breaks this. The gate
measures a listed file by path through a generated coverage config, so a file that is never imported counts as 0% and
nothing is imported early. A change to a gate spec or gate script is announced to the owners of the affected tasks in
`.agents/requests.md`.

**Determinism covers only what the seed fixes.** Any number that depends on clock time (latencies, throughputs, and
counts taken inside a time window) is a volatile timing metric: flag it `"volatile": true` and give it a timing name, so
it stays out of the results hash. Every benchmark task has a test that changes all of its timing metrics and asserts the
results hash does not move.

**Pre-PR checklist (every worker, every task):**
`scripts/agent_sync` -> `make gate TASK=<id>` (the gate runs ruff without a cache) -> results regenerated at a clean
commit -> handoff section committed -> `scripts/agent_sync` again; if `main` moved, re-run the gate -> `scripts/agent_done
<id>` (pushes once, opens the PR) -> the merge queue merges.

### Making it run back to back

- **Outer loop per Claude worker** (`scripts/run_agent.sh claude-a`): runs the headless Claude Code command with the loop prompt, then re-runs it, each run starting with a fresh context and recovering state from the board. The loop exits when `agent_next` says `idle`, when `.agents/STOP` exists, or after a per-run cap (for example 6 tasks or 4 hours). Fresh context per task avoids the quality decay of one giant session.
- **Cursor worker**: run this chat with the same loop prompt (Cursor role section). If your Cursor version has a headless CLI, `run_agent.sh cursor` can loop it the same way; otherwise re-prompt "continue the loop" after each stop.
- **Isolation**: each worker runs in its own git worktree (`../agentguard-claude-a`, `../agentguard-claude-b`, main checkout for Cursor) so they never edit the same working directory. Run full-auto workers inside a devcontainer or a throwaway VM, never with access to your home directory or credentials.
- **Guardrails against runaway**: per-task time limit, attempt limit of three, turn cap per run, and the `STOP` file. Check `.agents/DECISIONS_NEEDED.md` and the board once or twice a day; that is the only human touchpoint.

### The one-time master prompt (same text for all three; only the ROLE line changes)

Start order: paste into Cursor first. After Cursor reports tag `v0.0-ready`, paste the same prompt into each Claude Code session, started inside its own worktree. Cursor's `agent-ops` task saves this exact text as `.agents/PROMPT.md`, and `scripts/run_agent.sh` reuses it with the ROLE substituted, so after the first paste a worker only ever needs the word "continue".

```
ROLE = claude-a        <- change this one line per chat: cursor | claude-a | claude-b

You are one of three AI workers building AgentGuard, an open-source firewall and
benchmark for AI-agent payments, from the repo at /Users/shreyas/Desktop/fraudsimulator.
Work autonomously, back to back, until nothing is left for you. Do not ask me
questions unless the rules below say to; log them instead.

SOURCES OF TRUTH (read them first, every run, in this order)
1. docs/PLAN.md  (full build plan; copy of ~/.cursor/plans/fraudsimulator_live_upgrade_fafbc2fd.plan.md)
2. .agents/board.json, then your task cards in .agents/tasks/
3. .agents/handoff/<ROLE>.md  (your own notes from the last run)
If docs/PLAN.md or .agents/ is missing: ROLE=cursor must create them (agent-ops task);
any other ROLE must check `git tag` for v0.0-ready, and if absent print
"waiting for v0.0-ready" and stop.

WHO DOES WHAT
- cursor  = Integrator. Does P0, M0, agent-ops FIRST and alone, then tags v0.0-ready.
  Then: write each experiment's pre-registration BEFORE its owner runs it; build X4
  (Agent Checkout Arena), app shell, README, ADR review, site, CI, release tags;
  review merged work against task cards; run launch gates.
  Owns: root files, contracts/, docs/, app/Home.py + shell, site/, scripts/, .agents tooling, README.
- claude-a = Product engine. X1 agent simulator, X2 firewall + SDK, X3 evaluation and
  attacker, X5 adapters, X6 upgrades. Owns: agentguard/**, tests/agentguard/**,
  experiments/x*, configs/agentguard/**, results/agentguard/**, mk/product.mk, app/pages/agent_*.
- claude-b = Lab and data. M1, M2, M2b, M3, M4, M5, M6 (leaky vs honest, simulator,
  parity, Redpanda/dbt/Dagster pipeline, leaderboard, policy and conformal, bias,
  queue, red-team, memos). Owns: fraudlab/**, streaming/**, pipeline/**, dbt/**,
  tests/fraudlab/**, experiments/m*, configs/lab/**, results/lab/**, mk/lab.mk,
  docker-compose.lab.yml, app/pages/lab_*.
Never edit files outside your ownership. Need a dependency or contract change? Append it
to .agents/requests.md and move on.

SETUP
- claude-a works in ../agentguard-claude-a, claude-b in ../agentguard-claude-b (git
  worktrees). cursor works in the main checkout. Branch per task: agent/<ROLE>/<task-id>.

THE LOOP (repeat until idle)
1. git pull --rebase main. Re-read the sources of truth.
2. Run scripts/agent_next <ROLE>. If it prints "idle", write idle to the board, print
   your summary, and stop.
3. scripts/agent_claim <task-id>. Read the task card completely.
4. Write failing tests first (the card's acceptance tests), then build.
5. Run `make gate TASK=<task-id>` until it passes. Same failure 3 times: mark the task
   blocked, write what you tried into .agents/handoff/<ROLE>.md, take the next task.
6. Update ADR draft, lab notebook, results JSON as the card says. Commit in small steps.
7. Push the branch, open a PR (gh pr create). Auto-merge handles green PRs that stay
   inside your paths.
8. scripts/agent_done <task-id> (it refuses without a passing gate record for the
   current commit). Append a handoff note: done, next, surprises, open questions.
9. Go straight back to step 1. Do not wait for me.

HARD RULES
- One task at a time. Build, test, gate, then move on. Never start the next task early.
- Never skip, delete or weaken a test or gate to get green. A gate change goes through
  .agents/requests.md to cursor.
- Every number in any doc must come from a results/*.json file with provenance
  (git SHA, config hash, data hash, seed). No hand-typed results.
- $0 infrastructure: no paid service, no API key needed to run or reproduce. LLM features
  are optional plug-ins with cached outputs.
- No secrets, no force push, no deleting other workers' branches, no real payment or
  customer data. Simulated data only.
- Experiments need a merged pre-registration in docs/preregistration/ before you run them.
  If it is missing, take another task.
- Questions only the human can answer go in .agents/DECISIONS_NEEDED.md; keep working
  on other tasks.
- If the file .agents/STOP exists, finish and commit your current step, then exit.
- Per task limits: 3 gate attempts, about 90 minutes. Exceed either: mark blocked, move on.

WHEN YOU STOP, print: tasks done, tasks blocked (with reason), decisions needed,
and the next task you would take.

IF I SAY "continue": re-run THE LOOP from step 1.
```

Role detail for cursor beyond the master prompt: the first run does bootstrap in this order: P0 product brief and repo cleanup, M0 foundation, then agent-ops (tasks compiled from this plan, contracts, scripts, hooks, CI gate, branch protection, worktrees, `.agents/PROMPT.md`), then tag `v0.0-ready` and report the exact start commands for the two Claude sessions.

### Hand-offs at the launch gates

- **Launch 1** ready when: X1-X3 done (A), M1 done (B), X4 done (Cursor), `make reproduce` works on a fresh clone, and the README numbers test is green. Cursor tags `v1.0` and publishes.
- **Launches 2-4**: same rule. Claude B may build ahead of the public launch order, but nothing is announced until the earlier launch is tagged.

## Build rule: one feature at a time, gated by tests

No feature starts until the previous one in the same track passes its gate. Work proceeds strictly in to-do order within a track (the frontmatter list is sorted by the launch roadmap); tracks run in parallel under the multi-agent rules above, and never touch the same files. Each public launch is an additional gate: tests green, `make reproduce` works on a fresh clone, README numbers test green, and `make doctor` confirms $0 infrastructure.

### Loop for every feature

```mermaid
flowchart LR
    Prereg["Pre-register or write ADR draft"] --> Tests["Write tests first: acceptance criteria"]
    Tests --> Build[Build the feature]
    Build --> Run["Run unit, integration and acceptance tests"]
    Run -->|"fail"| Build
    Run -->|"pass"| CI["CI green: ruff, pytest, coverage"]
    CI --> Verify["Manual check: run it, inspect output or UI"]
    Verify --> Docs["Finalize ADR, lab notebook, results JSON"]
    Docs --> Commit["Commit and tag milestone"]
    Commit --> NextFeature[Next feature]
```

### Definition of done (every feature)

- Acceptance tests are written before or alongside the code, and all pass locally.
- CI is green: `ruff`, `pytest`, coverage of at least 80% on the new module, no skipped tests without a reason.
- The feature runs end to end through its public entry point (`make <target>`, the Dagster asset, the API endpoint or the app page), not just in a notebook.
- Results are deterministic: two runs with the same seed give identical output hashes.
- Docs updated: ADR finalized, pre-registration result filled in (hit or miss), lab notebook entry, and README section if the feature produces a headline number.
- Small commit history, with a tag at the end of each milestone (`v0.M`).
- I report the gate result to you (tests passed, key output, anything surprising) before moving on.

### Milestone gates (acceptance tests that must pass)

- **P0 product brief**: PRD committed with the north-star metric and its pre-registered threshold; `make doctor` fails if any paid service, secret or non-free dependency is required; fresh-clone `make reproduce` runs with no API keys.
- **X5 adapters**: the same canonical `Mandate` round-trips through each adapter (property test); each adapter passes the identical crypto and policy test suite; unknown `schema_version` is rejected cleanly.
- **M0 foundation**: `make test` and CI run green on an empty package; `scripts/download_data.py` verifies dataset checksums; `make lint` is clean.
- **M1 leaky vs honest**: a test asserts the honest pipeline never sees test rows during fitting (row-ID intersection is empty), and the scaler is fit on train only. The leaky PR-AUC exceeds the honest one, and the ablation's parts add up to the total inflation.
- **M2 simulator**: seeded runs are identical. Fraud rate, amount distribution and per-scenario counts fall within the configured tolerances. Every attack type appears with its `scenario` tag. Customer behavior statistics (arrival rate, amount) match the config within tolerance.
- **M2 features + parity**: unit tests on hand-built mini sequences (window boundaries, same-timestamp ties, late events). The parity test reports 0 mismatches between DuckDB and Redis over the full replay.
- **M2b streaming**: integration test with Redpanda in testcontainers: N events produced, N unique events in bronze, injected duplicates removed, malformed events in the dead-letter topic, offsets committed only after writes.
- **M2b dbt + quality**: all dbt tests pass. Pandera rejects deliberately corrupted fixtures. A bad batch lands in quarantine and the run still completes.
- **M2b Dagster**: a full partition materializes. Rerunning it gives an identical output hash. A three-day backfill succeeds. A failing asset check blocks downstream assets.
- **M2b chaos**: killing the consumer mid-batch and restarting gives exactly-once results in silver (no loss, no duplicates).
- **M3 leaderboard**: every model passes an interface contract test (`fit` / `predict_proba` shape and range). The bootstrap CI test passes on synthetic data with a known answer. The rank table is generated for all three datasets.
- **M4 decision**: property tests (each action's expected cost behaves correctly as fraud probability rises; the policy picks the lowest-cost action). The calibration test shows reliability error under the threshold. The three-way policy is never worse than the best single threshold on validation. Conformal: the empirical false-alert rate stays within `alpha` plus Monte Carlo tolerance over 1,000 splits.
- **M5 selection bias**: on simulated data with known propensities, the IPW estimate is unbiased within its CI and the naive estimate is not.
- **M5 queue**: tests against a known queueing result (an M/M/c queue's average wait matches theory within tolerance), deadline accounting, and correct ordering for each policy.
- **M6 red-team**: the attacker respects every constraint (property test). Evasion rate rises as the budget grows. Retraining reduces evasion at a fixed budget.
- **M6 memos**: the verifier catches 100% of planted false claims in a test set. Memos without an API key fall back to the template.
- **M7 app + serving**: Streamlit smoke test (`streamlit.testing.AppTest`) for every page. API contract tests. Latency benchmark recorded. The deployed URL loads without an upload.
- **M8 docs**: the README-numbers test passes, links are checked, and `make reproduce` works on a fresh clone.

## Milestone catalogue (roughly 15 weeks part-time; build order is set by the launch roadmap above, not by this list)

- M0 foundation (repo, CI, data scripts)
- M1 leaky vs honest: ship the README story early
- M2 simulator plus the DuckDB/Redis feature parity test
- M2b data pipeline: Redpanda streaming, bronze/silver/gold layers, dbt, data contracts, Dagster orchestration, pipeline benchmark (adds about 1.5-2 weeks)
- M3 cross-dataset leaderboard
- M4 calibration, three-way decision, conformal
- M5 selection bias plus queue simulator
- M6 red-team plus verified memos
- X1-X4 AgentGuard: agent simulator, layered firewall with SDK, pre-registered evaluation with adaptive attacker, Agent Checkout Arena, AgentPay-Bench (about 3 weeks; built FIRST, in launch 1, with simple versions of the decision policy, verifier and behavioral model that M4 and M6 later upgrade)
- X5 protocol adapters (launch 2)
- M7 Streamlit app plus serving
- M8 write-ups, README headline numbers, GitHub Pages write-up with Zenodo DOI, video, postmortem, resume bullets (launch 4)

Throughout: write ADRs and pre-registrations in the milestone where each decision or experiment happens; keep the lab notebook going from M0. Each milestone ends only when its gate passes (see "Build rule" above).

## README headline block (filled from results JSON)

The README opens with the X-factor (Agent Checkout Arena GIF plus its numbers), then the foundation results.

- AgentGuard north star: attack catch rate at a fixed friction budget (at most 2 human confirmations per 1,000 benign agent payments)
- AgentGuard: catch rate per attack type, false-block rate, p99 latency, evasion before and after hardening
- Infrastructure cost: $0 per month (verified by `make doctor` in CI)

- Leaky PR-AUC vs honest PR-AUC
- $ saved per 10K transactions vs the best single threshold
- Naive vs IPW bias in the estimated fraud rate
- $ caught within 24h: expected-$ queue ordering vs FIFO
- Leaderboard rank instability across 3 datasets (Kendall's tau)
- Feature parity: 0 mismatches over N events (streaming path vs batch path)
- Pipeline: events/sec sustained, end-to-end latency p50/p99, duplicates removed, late events recovered, backfill hash match
- Conformal: empirical false-alert rate vs stated bound
- Evasion rate at a fixed budget, before and after adversarial retraining
- Ungrounded memo claims before and after the verifier
