"""Single source of truth for the task graph. `python scripts/build_board.py` renders
.agents/board.json, .agents/tasks/*.md and .agents/PROMPT_*.md from this file.
Edit this file (integrator only), then rebuild. Acceptance tests are copied from the plan's
milestone gates (docs/PLAN.md, "Milestone gates" and "X-factor gate")."""

from __future__ import annotations

OWNERSHIP = {
    "cursor": ["**"],
    "claude-a": [
        "agentguard/**",
        "tests/agentguard/**",
        "experiments/x*",
        "experiments/x*/**",
        "configs/agentguard/**",
        "results/agentguard/**",
        "mk/product.mk",
        "app/pages/agent_*",
        "app/pages/agent_*/**",
    ],
    "claude-b": [
        "fraudlab/**",
        "streaming/**",
        "pipeline/**",
        "dbt/**",
        "tests/fraudlab/**",
        "experiments/m*",
        "experiments/m*/**",
        "configs/lab/**",
        "results/lab/**",
        "mk/lab.mk",
        "docker-compose.lab.yml",
        "app/pages/lab_*",
        "app/pages/lab_*/**",
    ],
}

# Human-readable ownership of the integrator (the machine rule is "**": it may apply requests).
CURSOR_SURFACE = [
    "Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*",
    "contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**",
    "app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml",
    "scripts/**, .agents/** tooling, tests/root/**",
]

WORKER_SETUP = {
    "claude-a": "make setup",
    "claude-b": "make setup && make setup-lab",
    "cursor": "make setup && make setup-lab && make setup-app",
}

COMMON_DONE = [
    "Acceptance tests were written first, are listed in this card, and all pass.",
    "`make gate TASK=<id>` is green on the final commit (ruff, task tests, regression, >= 80% coverage on the task's modules).",
    "Runs end to end through its public entry point (`make` target, Dagster asset, API route or app page), not only a notebook.",
    "Deterministic: two runs with the same seed give identical results hashes.",
    "Every number written anywhere comes from a results JSON with provenance (see contracts/results.py).",
    "ADR draft and lab-notebook entry saved under .agents/handoff/drafts/<worker>/ (the integrator finalizes them into docs/).",
    "PR is open from agent/<worker>/<task>, `scripts/agent_done <id>` succeeded, and a `## <id>` handoff section exists.",
]

# Task fields: id, title, owner, launch, depends_on, goal, files (task specific), acceptance, adr,
# prereg (True => a `prereg-<id>` task owned by cursor is created and becomes a dependency),
# results, reproduce, cov (coverage paths), min_tests, extra_done, notes.
T: list[dict] = []


def task(**kw):
    kw.setdefault("depends_on", [])
    kw.setdefault("acceptance", [])
    kw.setdefault("files", [])
    kw.setdefault("adr", [])
    kw.setdefault("results", [])
    kw.setdefault("extra_done", [])
    kw.setdefault("prereg", False)
    kw.setdefault("min_tests", 5)
    T.append(kw)


# ------------------------------------------------------------------ integrator bootstrap (done at v0.0-ready)

task(
    id="p0-product-brief",
    title="P0 product brief, licenses, repo hygiene, package split",
    owner="cursor",
    launch=0,
    boot=True,
    goal="PRD with the pre-registered north star, Apache-2.0 + CC-BY, duplicate .gitignore and __pycache__ gone, agentguard/ and fraudlab/ split, rename instructions.",
    acceptance=["tests/root/test_p0_product_brief.py"],
    gate_tests=["tests/root/test_p0_product_brief.py"],
    min_tests=8,
)
task(
    id="m0-foundation",
    title="M0 foundation: pyproject extras, Makefile, ruff, pytest, pre-commit, CI, data script, doctor",
    owner="cursor",
    launch=0,
    boot=True,
    depends_on=["p0-product-brief"],
    goal="`make test`, `make lint`, `make doctor`, CI and dataset checksum verification all work on an empty package.",
    acceptance=["tests/root/test_m0_foundation.py"],
    gate_tests=["tests/root/test_m0_foundation.py"],
    min_tests=30,
)
task(
    id="agent-ops",
    title="agent-ops: contracts, board, scripts, ownership hook, CI gate, worktrees",
    owner="cursor",
    launch=0,
    boot=True,
    depends_on=["m0-foundation"],
    goal="The multi-agent operating system: contracts, board and cards, claim/next/done/block scripts, ownership check, run_agent.sh, worker prompts.",
    acceptance=["tests/root/test_contracts.py", "tests/root/test_agent_ops.py"],
    gate_tests=["tests/root/test_contracts.py", "tests/root/test_agent_ops.py"],
    min_tests=60,
)

task(
    id="contracts-v1-1",
    title="Contracts 1.1.0: attack variant id in ground_truth",
    owner="cursor",
    launch=1,
    depends_on=["agent-ops"],
    goal="Additive contract change required by the X3 pre-registration (held-out attack variants): optional integer `ground_truth.variant` in 1..5. Bumps CONTRACT_VERSION to 1.1.0 and the schema lock.",
    files=["contracts/**", "tests/root/test_contracts.py"],
    acceptance=[
        "ground_truth.variant accepts integers 1..5 and rejects 0, 6 and non-integers; events without it still validate.",
        "CONTRACT_VERSION and schemas.lock.json agree (1.1.0).",
    ],
    gate_tests=["tests/root/test_contracts.py"],
    min_tests=30,
)

task(
    id="resolve-reqs-1",
    title="Resolve REQ-1..3: gate ruff without cache, volatile timing metrics in the determinism hash, disclosed-miss rule, X2b",
    owner="cursor",
    launch=1,
    depends_on=["agent-ops"],
    goal="REQ-1 (ruff --no-cache in the gate and hooks), REQ-2 (metrics flagged volatile and named like a timing are excluded from results_hash), REQ-3 (x2-firewall test discloses the pre-registered miss instead of asserting the bound; new task x2b-intent-v2 with its own pre-registration).",
    files=[
        "contracts/results.py",
        "scripts/run_gate.py",
        "scripts/hook.sh",
        "scripts/board_spec.py",
        "docs/readme_headlines.yaml",
        "tests/root/test_results_hash.py",
    ],
    acceptance=[
        "A volatile timing metric changing does not change results_hash; a non-volatile metric, a volatile non-timing metric, and removal of the volatile flag all do.",
        "The ruff steps of the gate and hooks pass --no-cache.",
        "The board is regenerated and x3-eval depends on x2b-intent-v2.",
    ],
    gate_tests=["tests/root/test_results_hash.py", "tests/root/test_agent_ops.py"],
    min_tests=8,
)

task(
    id="resolve-reqs-2",
    title="Resolve REQ-5: gate coverage measures single-file paths",
    owner="cursor",
    launch=1,
    depends_on=["agent-ops"],
    goal="scripts/run_gate.py turns a coverage path that is a file into its module name before passing it to pytest-cov (directories unchanged), so file-only coverage is really measured.",
    files=["scripts/run_gate.py", "tests/root/test_run_gate_cov.py"],
    acceptance=[
        "cov_target maps pkg/mod.py to pkg.mod, a file in a non-package dir to its bare module, and leaves directories and module names alone.",
        "An end-to-end pytest-cov run on the mapped target measures the file (no 'never imported' warning) and enforces the floor.",
    ],
    gate_tests=["tests/root/test_run_gate_cov.py"],
    min_tests=5,
)

task(
    id="resolve-reqs-3",
    title="Resolve REQ-6, REQ-7, REQ-8: portable fixture hash task, task-scoped coverage, agent_sync leaves done branches alone",
    owner="cursor",
    launch=2,
    depends_on=["agent-ops"],
    goal="REQ-7 (m2b-metrics and m2b-chaos measure coverage of their own modules only), REQ-8 (scripts/agent_sync does not rebase a branch whose task is done), REQ-6 (new claude-a task x2b-portable-fixture-hash).",
    files=[
        "scripts/agent_sync",
        "scripts/board_spec.py",
        "tests/root/test_agent_ops.py",
        "tests/root/test_resolve_reqs_3.py",
    ],
    acceptance=[
        "The m2b-metrics gate measures coverage of pipeline/bench.py and the m2b-chaos gate of streaming/chaos.py; the 80% floor is unchanged.",
        "agent_sync on a branch whose task is done leaves HEAD where the gate record pins it and the merge queue still merges it; a claimed branch is still rebased.",
        "The board has the new claude-a task x2b-portable-fixture-hash with a card.",
    ],
    gate_tests=["tests/root/test_resolve_reqs_3.py", "tests/root/test_agent_ops.py"],
    min_tests=30,
)
task(
    id="resolve-reqs-4",
    title="Resolve REQ-9 and REQ-12: dated pre-registration amendments, pinned data, real-data rerun tasks",
    owner="cursor",
    launch=2,
    depends_on=["agent-ops"],
    goal="REQ-9 (amendment A1 of the m5-queue pre-registration, with a checker for dated amendments), REQ-12 (rerun tasks for claude-b on the real ULB and PaySim data, a stated PaySim rule in m3-leaderboard amendment A1, the data visible to the clean gate worktree, data/manifest.json pinned).",
    files=[
        "scripts/check_prereg.py",
        "scripts/merge_queue.py",
        "scripts/board_spec.py",
        "scripts/build_board.py",
        "data/manifest.json",
        "docs/preregistration/m5-queue.md",
        "docs/preregistration/m3-leaderboard.md",
        "tests/root/test_resolve_reqs_4.py",
    ],
    acceptance=[
        "check_prereg accepts a dated amendment (authorised by, reason, results seen, changes, unchanged) placed after Result and rejects incomplete, undated or misplaced ones; an amendment is not counted as moving the goalposts.",
        "The m5-queue amendment fixes the new validity check and says what was seen before it; the m3-leaderboard amendment fixes the PaySim rule before any real run.",
        "Four claude-b tasks exist (m5-queue-rerun, m1-real-ulb, m3-real-data, m4-real-data), write new results files for real data, and depend on this task.",
        "The merge queue's clean gate worktree sees data/raw by symlink when the main checkout has it, and nothing otherwise.",
    ],
    gate_tests=["tests/root/test_resolve_reqs_4.py"],
    min_tests=30,
)
task(
    id="resolve-reqs-5",
    title="Resolve REQ-10 and REQ-11: single-file coverage by path, x6 acceptance with the upgrades on, X6b",
    owner="cursor",
    launch=2,
    depends_on=["agent-ops"],
    goal="REQ-10 (the gate measures a single-file coverage path through a generated coverage config, never by importing the module), REQ-11 (x6 acceptance 1 records failures with the upgrades on, x6 pre-registration Result filled with the regression, new pre-registered task x6b-upgrades-e3).",
    files=[
        "scripts/run_gate.py",
        "scripts/board_spec.py",
        "scripts/build_board.py",
        "docs/preregistration/x6-upgrades.md",
        ".gitignore",
        "tests/root/test_resolve_reqs_5.py",
    ],
    acceptance=[
        "A card listing a file measures that file by path: covered passes, barely covered fails, never imported counts as 0% (not 'no data'), siblings are not counted, and NumPy tests collect (the REQ-10 reproduction).",
        "Directory-only cards get the same flags as before.",
        "The data/raw symlink the merge queue puts in its clean worktree is ignored by git, so the clean-tree check passes.",
        "The x6 card's acceptance 1 is 'unchanged with the upgrades off; failures with them on recorded', the x6 Result says missed with the regression, and x6b-upgrades-e3 exists with its own pre-registration task.",
    ],
    gate_tests=["tests/root/test_resolve_reqs_5.py", "tests/root/test_run_gate_cov.py"],
    min_tests=15,
)
task(
    id="parallel-safe-workflow",
    title="REQ-13: working in parallel without hiccups (plan section, prompt rules, tooling)",
    owner="cursor",
    launch=2,
    depends_on=["agent-ops"],
    goal="Add the 'Working in parallel without hiccups' section to docs/PLAN.md, the PARALLEL RULES to the three prompts, and the tooling: agent_done currency and gate-SHA check, merge queue pushes main after each merge, merge-aware ownership hook, agent_sync merges main into pushed branches and resolves status-file conflicts, worker-prefixed REQ/D IDs with scripts/agent_next_id, coverage-path validation in build_board, results from a clean commit.",
    files=[
        "docs/PLAN.md",
        "scripts/agentcli.py",
        "scripts/agent_done",
        "scripts/agent_sync",
        "scripts/agent_next_id",
        "scripts/merge_queue.py",
        "scripts/check_ownership.py",
        "scripts/check_results.py",
        "scripts/run_gate.py",
        "scripts/build_board.py",
        "scripts/board_spec.py",
        "scripts/sync_remote.sh",
        ".agents/PROMPT_*.md",
        ".agents/requests.md",
        ".agents/DECISIONS_NEEDED.md",
        "tests/root/test_parallel_workflow.py",
    ],
    acceptance=[
        "agent_done refuses a branch that is behind main or whose gate predates the sync, and never enables auto-merge.",
        "The merge queue pushes main after each merge (never forced); --no-push and a failed push leave the local merge in place.",
        "In a merge commit the ownership hook checks only files that differ from MERGE_HEAD, and still catches a worker edit inside the merge.",
        "agent_sync rebases an unpushed branch, merges main into a pushed one without rewriting it, resolves status-file-only conflicts to the branch copy, and stops on real conflicts.",
        "scripts/agent_next_id prints the next worker-prefixed ID from main and the local copy; the templates ask for prefixed IDs.",
        "build_board refuses coverage paths outside the task's files or written as module names; the real board passes.",
        "The gate checks committed results with check_results --require-clean before reproducing them.",
        "docs/PLAN.md has the section right after the worker loop; every prompt carries the PARALLEL RULES verbatim.",
    ],
    gate_tests=["tests/root/test_parallel_workflow.py", "tests/root/test_agent_ops.py"],
    min_tests=30,
)
task(
    id="ci-full-history",
    title="GitHub CI: full git history in every job, ownership against the current main, job time limits",
    owner="cursor",
    launch=3,
    depends_on=["parallel-safe-workflow"],
    goal="GitHub CI is red for two reasons that are not the workers' code. lint-test checks out one commit, so check_results reads every pre-registration as edited after its results. The ownership job compares a PR with the base SHA saved when the PR was opened, so a re-run after main is pushed still sees the stale main. Fetch full history everywhere, compare ownership with origin/main fetched at run time, make check_results say plainly when history is shallow, and give every job a time limit so a hang fails within the hour instead of after six.",
    files=[
        ".github/workflows/ci.yml",
        "scripts/check_results.py",
        "scripts/board_spec.py",
        "scripts/build_board.py",
        "tests/root/test_ci_history.py",
    ],
    acceptance=[
        "Every CI job that runs git-history checks (lint-test, doctor-reproduce, ownership, gate) checks out with fetch-depth 0.",
        "The ownership job fetches origin/main when it runs and checks the PR against it, not against the PR's saved base SHA.",
        "Every CI job has a timeout-minutes limit.",
        "In a shallow clone check_results reports that history is shallow (and how to fix it) instead of 'goalposts moved'; in a full clone the real check is unchanged.",
    ],
    gate_tests=["tests/root/test_ci_history.py"],
    min_tests=6,
)
task(
    id="resolve-reqs-6",
    title="REQ-15 (a gate stands when main moved elsewhere; the queue gates the merge), REQ-A-2, close D-3 and D-7",
    owner="cursor",
    launch=3,
    depends_on=["ci-full-history"],
    goal="Long gates loop forever when main keeps moving. Let agent_done accept a gate when main's newer commits leave the task's paths alone and the branch merges cleanly, and make the merge queue gate the exact merge commit and land it by compare-and-swap. Close D-3 and D-7, align setup_github.sh with 'only the merge queue merges', and give doctor-reproduce room (REQ-A-2).",
    files=[
        "scripts/agentlib.py",
        "scripts/agentcli.py",
        "scripts/merge_queue.py",
        "scripts/setup_github.sh",
        "scripts/board_spec.py",
        "scripts/build_board.py",
        ".github/workflows/ci.yml",
        ".agents/requests.md",
        ".agents/DECISIONS_NEEDED.md",
        "tests/root/test_resolve_reqs_6.py",
        "tests/root/test_parallel_workflow.py",
        "tests/root/test_ci_history.py",
    ],
    acceptance=[
        "agent_done accepts a gate when main moved outside the card's files and the owner's paths and the merge is clean; it refuses, naming the files or the conflict, otherwise.",
        "The merge queue re-runs the gate on the prepared merge commit, not the branch tip, and a main change that breaks the branch is rejected.",
        "main moves to exactly the gated commit by compare-and-swap; if main moved during the check the branch waits, and no branch is ever merged twice.",
        "With --no-rerun the queue applies the agent_done rule to a branch that is behind main.",
        "setup_github.sh never enables auto-merge and never requires PRs; main is protected against force-push and deletion.",
        "D-3 and D-7 are closed in .agents/DECISIONS_NEEDED.md.",
    ],
    gate_tests=[
        "tests/root/test_resolve_reqs_6.py",
        "tests/root/test_parallel_workflow.py",
        "tests/root/test_agent_ops.py",
    ],
    min_tests=15,
)
task(
    id="x2b-portable-fixture-hash",
    title="Make the x2b v2 fixture hash platform independent (CI on Linux is red)",
    owner="claude-a",
    launch=2,
    depends_on=["x2b-intent-v2"],
    goal=(
        "The v2 fixture's manifest sha256 covers the gzip bytes, which differ between zlib builds, so "
        "test_generator_is_deterministic_and_reproduces_the_manifest fails on GitHub's Linux runners "
        "(regenerated 67de9b70 against manifest 8dde69da) and the required lint-test check is red. Hash the "
        "decompressed JSONL instead. The fixture content and the verifier do not change."
    ),
    files=[
        "experiments/x2_fixtures_v2.py",
        "experiments/x2_fixtures.py",
        "experiments/x2b_intent_v2.py",
        "tests/agentguard/fixtures/intent_v2/MANIFEST.json",
        "tests/agentguard/fixtures/intent/MANIFEST.json",
        "tests/agentguard/x2b_intent_v2/**",
        "tests/agentguard/x2b_portable_fixture_hash/**",
    ],
    acceptance=[
        "The manifest gains `content_sha256`, the sha256 of the decompressed JSONL bytes. The existing `sha256` of the committed .gz file is kept unchanged as a record of the file as built, so results/agentguard/x2b_intent_v2.json and its hash do not change.",
        "The fixture test and experiments/x2b_intent_v2.py check `content_sha256` (portable) and never the .gz bytes; regenerating the fixture under a different gzip implementation (a test monkeypatches gzip.compress to use another compresslevel) still reproduces `content_sha256`.",
        "The same fix is applied to the v1 fixtures if their test hashes gzip bytes; the committed fixture contents are byte-for-byte unchanged when decompressed, and the x2b freeze-order test still passes.",
        "On the next push the GitHub lint-test check is green for this test (the integrator confirms after merge).",
    ],
    min_tests=5,
)

# ------------------------------------------------------------------ integrator: pre-registrations first
# (prereg tasks are generated from `prereg=True` on the task they unlock; order below sets priority)

PREREG_ORDER = [
    "m1-leaky-vs-honest",
    "x2-firewall",
    "x2b-intent-v2",
    "x3-eval",
    "m3-leaderboard",
    "m4-decision",
    "m4-conformal",
    "m5-selection-bias",
    "m5-queue",
    "m6-redteam",
    "m6-memos",
    "m2b-metrics",
    "x6-upgrades",
    "x6b-upgrades-e3",
]

# ------------------------------------------------------------------ claude-a: product engine

task(
    id="x1-agent-sim",
    title="X1 agent commerce simulator",
    owner="claude-a",
    launch=1,
    depends_on=["agent-ops", "contracts-v1-1"],
    goal=(
        "In-process, seeded simulator: users issue Ed25519-signed intent mandates, agents shop simulated "
        "merchants, build cart mandates bound to the intent by hash, and pay. Benign sessions plus the 7 attack "
        "types (prompt injection hidden in a merchant page, mandate tampering, replay, hijacked credentials, "
        "scope creep via split purchases, typosquatted merchant, runaway retry loop), each with ground truth and "
        "taxonomy tags (contracts.events.ATTACK_TAXONOMY). Emits `payment_attempt` events (source=agent)."
    ),
    files=[
        "agentguard/mandate_keys.py (key generation, sign)",
        "agentguard/sim/** (agents, merchants, users, attacks/ packs)",
        "configs/agentguard/sim.yaml",
        "experiments/x1_sim_sample.py (writes the small sample used by the app)",
    ],
    acceptance=[
        "Seeded runs are identical (same seed => byte-identical event stream hash; different seed => different).",
        "Every emitted event and mandate validates against contracts schemas (payment_attempt, mandate).",
        "Every one of the 7 attack types is generated, each event carries ground_truth.attack_type and the taxonomy tags from contracts.events.ATTACK_TAXONOMY; benign sessions carry is_fraud=false.",
        "Signatures: valid mandates verify with the user's public key; the cart's intent_mandate_hash equals Mandate.hash() of the intent.",
        "Attack parameters (rates, amounts) come from configs/agentguard/sim.yaml; fraud mix within configured tolerance over 10k sessions.",
        "The generator only emits simulated sessions against simulated merchants (a test asserts all merchant ids end in .example).",
        "Throughput: >= 2,000 sessions per second on a laptop (bench test, loose bound).",
        "Each attack type has 5 generator variants; every attack event carries ground_truth.variant in 1..5 (contracts 1.1.0). X3's pre-registration holds variants 4 and 5 out of development, so the generator must support selecting variants by id.",
        "When X1's gate is done, tag the merge commit `x1-frozen` (git tag x1-frozen): the generators are frozen from then on (X3 pre-registration).",
    ],
    adr=[
        "ADR-022 which agent payment spec to model (AP2 vs x402 vs card-network tokens) and what we simplify",
        "ADR-023 Ed25519 vs ECDSA for mandate signatures",
    ],
    cov=["agentguard/sim", "agentguard/mandate_keys.py"],
    min_tests=12,
)
task(
    id="x2-firewall",
    title="X2 layered firewall with 3-line SDK",
    owner="claude-a",
    launch=1,
    depends_on=["x1-agent-sim"],
    prereg=True,
    goal=(
        "L1 crypto (signature, nonce replay cache, expiry, cart-hash binding), L2 policy-as-code YAML, L3 rules-first "
        "intent verifier (LLM judge optional, template fallback), L4 behavioral model on in-process agent-session "
        "features; minimal expected-cost approve/step-up/decline policy; reason trace on every decision; hash-chained "
        "tamper-evident decision log; pluggable StateStore (memory default, Redis optional via fakeredis in tests). "
        "SDK: `from agentguard import Firewall; fw = Firewall.default(); fw.check(mandate, cart, context)`."
    ),
    files=[
        "agentguard/{firewall,decision,decision_log,mandate}.py",
        "agentguard/layers/**",
        "agentguard/state/**",
        "agentguard/policy.yaml + schema",
        "configs/agentguard/policy.yaml",
        "tests/agentguard/x2_firewall/**",
    ],
    acceptance=[
        "Signature, replay, expiry and hash-binding tests: every tampered mandate rejected, every valid one accepted (Hypothesis property tests with random mutations).",
        "Policy rules: unit tests per rule, including the split-purchase cumulative case (each fits the limit, together exceed it).",
        "Intent verifier catches 100% of planted mismatches in a fixed test set. Its false-mismatch rate on the frozen benign fixture is measured and DISCLOSED, not asserted: the test checks that results/agentguard/x2_latency.json carries intent_false_mismatch_rate with its Wilson CI and a boolean preregistered_thresholds_met.intent_false_mismatch equal to (rate <= the 0.01 bound in docs/preregistration/x2-firewall.md). A miss is a recorded result (the pre-registration forbids retuning against the frozen fixtures); the integrator fills the pre-registration Result section.",
        "Every decision (approve, step_up, decline) carries a non-empty reason trace naming the layer that fired (validates against contracts decision schema).",
        "Hash-chained log: any edit, deletion or reorder of a past entry is detected by verify(); property test over random tampering.",
        "StateStore contract tests run against both the memory store and a fakeredis store (identical behaviour).",
        "Works with zero API keys; the LLM judge is a plug-in whose absence is the default and is covered by a test.",
        'p99 decision latency measured on 10k benign + attack decisions is under 50 ms (excluding any LLM call); the measured value is written to results/agentguard/x2_latency.json with provenance. Latency metrics carry `"volatile": true` so the determinism hash ignores their measured value (contracts.results.results_hash); every other metric must still be byte-identical across two runs.',
        "SDK example from the README (3 lines) runs as a doctest/test.",
    ],
    results=["results/agentguard/x2_latency.json"],
    reproduce="{python} experiments/x2_latency.py --seed 42",
    adr=[
        "ADR-024 rules-first intent verifier, LLM only for ambiguous matches",
        "ADR-026 canonical mandate schema plus adapters",
        "ADR-027 hash-chained decision log vs plain logging",
    ],
    cov=[
        "agentguard/firewall.py",
        "agentguard/layers",
        "agentguard/decision.py",
        "agentguard/decision_log.py",
        "agentguard/state",
    ],
    min_tests=25,
)
task(
    id="x2b-intent-v2",
    title="X2b intent verifier v2: fresh pre-registered benign fixture, then fix the verifier gaps",
    owner="claude-a",
    launch=1,
    depends_on=["x2-firewall"],
    prereg=True,
    goal=(
        "X2 recorded a miss: the intent verifier flagged 461 of 5,000 benign carts on the v1 fixture (bound 0.01), about half from "
        "generator bugs (suffix and plural ordering) and half from real gaps (filler word checked before stemming; short-token "
        "plurals; a detached 's' token). The v1 miss stays reported. Build a v2 benign fixture (new seeds, generator bugs fixed) "
        "and freeze it, with its hash, BEFORE touching the verifier; then fix the verifier gaps and measure on v2 only."
    ),
    files=[
        "agentguard/layers/intent*.py",
        "experiments/x2_fixtures_v2.py",
        "experiments/x2b_intent_v2.py",
        "tests/agentguard/x2b_intent_v2/**",
        "tests/agentguard/fixtures/intent_v2/**",
        "results/agentguard/x2b_intent_v2.json",
    ],
    acceptance=[
        "The v2 fixture is generated by a deterministic script (experiments/x2_fixtures_v2.py, seed 44) and committed with tests/agentguard/fixtures/intent_v2/MANIFEST.json (sha256, seed, counts) in its own commit BEFORE any commit touching agentguard/layers/intent*.py; a test recomputes the sha256 and checks that git order. Allowed variation and the three pre-registered verifier fixes are listed in docs/preregistration/x2b-intent-v2.md.",
        "A test replays the planted-mismatch set and the v1 benign fixture unchanged: planted catch stays 1.000 and the v1 rate is recomputed and reported next to v2 (never overwritten).",
        "No verifier parameter or word list is tuned on the v2 fixture beyond the pre-registered fixes (each fix is a stemming or tokenisation rule with a unit test, not a per-example exception).",
        "Results file carries intent_false_mismatch_rate_v2, intent_catch_rate_planted_v2 and intent_false_mismatch_rate_v1 with Wilson CIs; a miss is recorded as a miss.",
        "No regression: all x2_firewall tests still pass.",
    ],
    results=["results/agentguard/x2b_intent_v2.json"],
    reproduce="{python} experiments/x2b_intent_v2.py --seed 42",
    adr=[],
    min_tests=8,
)
task(
    id="x3-eval",
    title="X3 pre-registered evaluation and adaptive attacker",
    owner="claude-a",
    launch=1,
    depends_on=["x2-firewall", "x2b-intent-v2"],
    prereg=True,
    goal=(
        "Run the pre-registered evaluation: catch rate per attack type per layer (ablation heatmap), catch rate at the fixed "
        "friction budget (north star: <= 2 human confirmations per 1,000 benign agent payments), false blocks on benign, "
        "confirmations per 1K payments, p99 latency; a search-based adaptive attacker (LLM variant optional, outputs cached "
        "in the repo) with the evasion-vs-budget curve before and after hardening. Provides the AgentPay-Bench scoring "
        "script (agentguard/bench/score.py) and the benchmark generator."
    ),
    files=[
        "agentguard/bench/** (score.py, taxonomy.py, generate.py)",
        "agentguard/sim/attacks/adaptive.py",
        "experiments/x3_eval.py",
        "experiments/x3_adaptive.py",
        "configs/agentguard/eval.yaml",
        "results/agentguard/** (JSON + figures)",
    ],
    acceptance=[
        "Results JSON (envelope + provenance) exist for: per-attack per-layer catch rates, north-star at the friction budget, false-block rate, confirmations per 1K, p99 latency, evasion-vs-budget before and after hardening.",
        "The threshold bookkeeping follows docs/preregistration/x3-eval.md exactly (same metric definitions, same bootstrap CI, same friction-budget calibration on a separate calibration split); misses are reported as misses.",
        "Determinism: two runs of `make reproduce` entries for X3 give identical results hashes.",
        "The adaptive attacker respects its budget and constraints (property test); evasion rate is non-decreasing in budget; hardening reduces evasion at a fixed budget (or the result is recorded as a miss).",
        "Ablation: the full firewall's macro-average catch rate is compared to each single layer and to the named baselines (approve-all, amount-threshold rule).",
        "AgentPay-Bench scoring script reproduces the published numbers from the released dataset on a fresh clone (test runs it on a regenerated bench).",
        "Heatmap and curve figures are generated from the results JSON only (a test regenerates them from JSON).",
        "No API key is needed; any LLM-attacker outputs are cached files under configs/agentguard/llm_cache/ and replayed.",
    ],
    results=["results/agentguard/x3_eval.json", "results/agentguard/x3_adaptive.json"],
    reproduce="{python} experiments/x3_eval.py --seed 42 && {python} experiments/x3_adaptive.py --seed 42",
    adr=[
        "ADR-021 agent payment firewall vs other frontier options (evidence section)",
        "ADR-025 free-infrastructure-only policy (evidence)",
    ],
    cov=["agentguard/bench", "agentguard/sim/attacks/adaptive.py"],
    min_tests=15,
)
task(
    id="x5-adapters",
    title="X5 protocol adapters onto the canonical Mandate",
    owner="claude-a",
    launch=2,
    depends_on=["x2-firewall"],
    goal=(
        "Adapters: AP2 first; x402 and the Agentic Commerce Protocol next. VERIFY each spec's current public state before "
        "implementing and record what you checked and when in the ADR draft (specs change; do not code from memory). "
        "schema_version + crypto-agility field, semver. Stretch: MCP server exposing check_payment."
    ),
    files=["agentguard/adapters/{ap2,x402,acp}.py", "tests/agentguard/x5_adapters/**"],
    acceptance=[
        "The same canonical Mandate round-trips through each adapter (property test).",
        "Each adapter passes the identical crypto and policy test suite (one parametrized suite, three adapters).",
        "An unknown schema_version is rejected cleanly (contracts.mandate.UnknownSchemaVersion); an unsupported algorithm likewise.",
        "Adapter docs state which spec version/date was verified and which fields are simplified.",
    ],
    adr=["ADR-022 (update with the verified spec states)", "ADR-026"],
    cov=["agentguard/adapters"],
    min_tests=12,
)
task(
    id="x6-upgrades",
    title="X6 swap in the lab's upgraded behavioral model, cost policy and verifier",
    owner="claude-a",
    launch=3,
    depends_on=["x3-eval", "m3-leaderboard", "m4-decision", "m6-memos"],
    prereg=True,
    goal=(
        "Replace AgentGuard's simple behavioral model, minimal cost policy and rules-only verifier with the lab's upgraded versions "
        "(leaderboard winner, calibrated three-way policy, grounded verifier) behind the same interfaces, and report the measured "
        "improvement versus launch 1 on the same pre-registered evaluation."
    ),
    files=[
        "agentguard/layers/behavior.py (swap)",
        "agentguard/decision.py (swap)",
        "agentguard/layers/intent.py (swap)",
        "experiments/x6_upgrades.py",
    ],
    acceptance=[
        "Interfaces unchanged with the upgrades off (the default): all X2 and X3 tests pass. With the upgrades on, the same X2 and X3 tests are run and every failure is recorded in the results file (test id and mechanism); the upgrades stay off by default while any such failure or a regression stands (REQ-11).",
        "Improvement vs launch 1 (north-star catch rate at the same friction budget, latency, false blocks) is a results JSON with CIs; a null or negative result is reported as such.",
        "p99 latency still under 50 ms with the upgrades on.",
    ],
    results=["results/agentguard/x6_upgrades.json"],
    reproduce="{python} experiments/x6_upgrades.py --seed 42",
    cov=["agentguard/layers", "agentguard/decision.py"],
    min_tests=10,
)

task(
    id="x6b-upgrades-e3",
    title="X6b upgrades re-tested on a fresh split E3 with the three pre-registered fixes",
    owner="claude-a",
    launch=3,
    depends_on=["x6-upgrades"],
    prereg=True,
    goal=(
        "X6 was a pre-registered regression on E2 (REQ-11), so its upgrades stay off. Fix the three mechanisms found in the X6 lab "
        "notebook, each fixed in the X6b pre-registration before any run: rule-floor step-ups counted separately in the friction "
        "budget, the isotonic calibrator fitted at a stated deployment base rate instead of the 77%-fraud calibration split, and "
        "monotone constraints on the XGBoost risk features. Evaluate once on a new split E3 with new seeds; E2 is never reused."
    ),
    files=[
        "agentguard/layers/l4_behavior.py",
        "agentguard/decision.py",
        "agentguard/layers/l3_intent.py",
        "experiments/x6b_upgrades_e3.py",
        "results/agentguard/x6b_upgrades_e3.json",
    ],
    acceptance=[
        "The E3 split is generated with seeds not used by X3 or X6 and is committed (manifest with hashes) before any upgrade code changes.",
        "Each of the three fixes is a unit-tested rule fixed by the pre-registration; nothing is chosen on E3.",
        "With the upgrades off every X2 and X3 test passes; with them on, the X2 and X3 tests pass or each failure is recorded.",
        "The results file reports non-inferiority, improvement, confirmations, false blocks and p99 latency against launch 1 on E3, with CIs; a regression is reported as one.",
    ],
    results=["results/agentguard/x6b_upgrades_e3.json"],
    reproduce="{python} experiments/x6b_upgrades_e3.py --seed 42",
    cov=["agentguard/decision.py"],
    min_tests=10,
)

# ------------------------------------------------------------------ claude-b: lab and data

task(
    id="m1-leaky-vs-honest",
    title="M1 leaky vs honest: why my first fraud model lied",
    owner="claude-b",
    launch=1,
    depends_on=["agent-ops"],
    prereg=True,
    goal=(
        "Leaky pipeline = a copy of legacy/fraud_engine.py (label-copy mode, scaler fit on all rows, random split, scored on all "
        "rows, threshold picked on test). Honest pipeline = time-ordered split on `Time` (train, validation, test), scaling inside "
        "an sklearn Pipeline, threshold chosen on validation, metrics on test only, 1,000-sample bootstrap CI. Ablation adds one "
        "fix at a time. Output: leaky PR-AUC vs honest PR-AUC with CI and a waterfall of inflation by cause. Dataset: ULB "
        "(`python scripts/download_data.py verify ulb`; if absent use the documented synthetic stand-in generator with the same "
        "shape for CI and clearly label results `data_kind=simulated`; real-data results are produced locally when the file is present)."
    ),
    files=[
        "fraudlab/eval/{leaky,honest,bootstrap}.py",
        "experiments/m01_leaky_vs_honest.py",
        "configs/lab/m1.yaml",
        "results/lab/m1_leaky_vs_honest.json (+ figures)",
    ],
    acceptance=[
        "The honest pipeline never sees test rows during fitting: a test asserts the row-ID intersection of fit data and test data is empty, and that the scaler's fit data is the training split only.",
        "The leaky PR-AUC exceeds the honest PR-AUC on the same data.",
        "The ablation's per-fix parts add up to the total inflation (within a tiny float tolerance).",
        "The legacy label-copy bug is reproduced in the leaky path and detected by a test (predicted_fraud == Class).",
        "Bootstrap CI helper passes a synthetic known-answer test.",
        "Results JSON carries provenance and data_kind; the experiment is deterministic for a seed.",
        "Waterfall figure is generated from the results JSON only.",
    ],
    results=["results/lab/m1_leaky_vs_honest.json"],
    reproduce="{python} experiments/m01_leaky_vs_honest.py --seed 42",
    adr=[
        "ADR-001 time-based split vs random split",
        "ADR-002 PR-AUC / recall at fixed FPR / $ cost vs accuracy or ROC-AUC",
    ],
    cov=["fraudlab/eval"],
    min_tests=10,
)
task(
    id="m2-simulator",
    title="M2 card transaction simulator",
    owner="claude-b",
    launch=2,
    depends_on=["agent-ops"],
    goal=(
        "Seeded simulator of cards, customers (spend profile, home geo, active hours), merchants (MCC, risk), devices, IPs; Poisson "
        "arrivals and lognormal amounts; attacks tagged with `scenario`: card-testing bursts, account takeover (new device, new geo, "
        "cash-out), fraud rings sharing devices/IPs, merchant collusion (refund and bust-out). Emits contracts payment_attempt events "
        "(source=card) with ground_truth."
    ),
    files=[
        "fraudlab/data/simulator/{entities,behavior,attacks}.py",
        "configs/lab/simulator.yaml",
        "docs drafts: simulator datasheet draft",
    ],
    acceptance=[
        "Seeded runs are identical.",
        "Fraud rate, amount distribution and per-scenario counts fall within the configured tolerances.",
        "Every attack type appears with its `scenario` tag.",
        "Customer behavior statistics (arrival rate, amount) match the config within tolerance.",
        "Events validate against the payment_attempt schema.",
    ],
    adr=["ADR-006 own simulator vs public datasets only"],
    cov=["fraudlab/data/simulator"],
    min_tests=10,
)
task(
    id="m2-features-parity",
    title="M2 behavioral features in DuckDB (offline) and Redis (online) with parity test",
    owner="claude-b",
    launch=2,
    depends_on=["m2-simulator"],
    goal=(
        "Velocity features defined once in features/definitions.py (tx per card in 1h and 24h, distinct devices per card in 24h, amount vs "
        "card's 30-day median). Offline with DuckDB window queries; online with Redis sorted sets (ZADD by event time, ZCOUNT over the window). "
        "CI uses fakeredis. Pin down window boundary inclusivity, ties on equal timestamps, late events."
    ),
    files=["fraudlab/features/{definitions,offline_duckdb,online_redis}.py"],
    acceptance=[
        "Unit tests on hand-built mini sequences cover window boundaries, same-timestamp ties and late events.",
        "The parity test replays the full simulator stream through Redis (fakeredis) and reports 0 mismatches vs DuckDB.",
        "Hypothesis property tests: velocity count is never negative; features are invariant to input order of equal timestamps.",
    ],
    results=["results/lab/m2_parity.json"],
    reproduce="{python} experiments/m02_parity.py --seed 42",
    adr=["ADR-018 Redis sorted sets vs Feast"],
    cov=["fraudlab/features"],
    min_tests=10,
)
task(
    id="m2b-streaming",
    title="M2b Kafka-API streaming: producer, bronze sink, feature consumer, dead-letter topic",
    owner="claude-b",
    launch=2,
    depends_on=["m2-simulator"],
    goal=(
        "Producer publishes simulator events to a Kafka-API topic (injecting ~0.5% duplicates, ~2% late events up to 6 h out of order, ~0.1% "
        "malformed). Bronze sink batches Parquet by event_date with at-least-once delivery, committing offsets only after each write. Feature "
        "consumer updates Redis in event time; malformed events go to `transactions.dlq`. BROKER: use the Apache-2.0 `apache/kafka` image "
        "(KRaft) in docker-compose.lab.yml, NOT Redpanda (Business Source Licence, rejected by `make doctor`; Kafka API compatible, so the code "
        "is portable). Unit tests use an in-memory fake broker; integration tests use testcontainers and skip when Docker is absent."
    ),
    files=["streaming/**", "docker-compose.lab.yml"],
    acceptance=[
        "Integration test (testcontainers, apache/kafka): N events produced, N unique events land in bronze, injected duplicates still present in bronze (removed in silver), malformed events in the dead-letter topic, offsets committed only after writes.",
        "Unit tests with the fake broker cover the same assertions so CI runs them without Docker.",
        "`make doctor` passes with docker-compose.lab.yml present.",
    ],
    adr=[
        "ADR-011 Redpanda vs Apache Kafka vs Kinesis (record the BSL finding and the Apache Kafka decision)",
        "ADR-017 at-least-once + idempotent dedup",
    ],
    cov=["streaming"],
    min_tests=10,
)
task(
    id="m2b-lakehouse-dbt",
    title="M2b bronze/silver/gold in DuckDB with dbt",
    owner="claude-b",
    launch=2,
    depends_on=["m2b-streaming"],
    goal="Bronze/silver/gold Parquet layers; dbt-duckdb models for dedup on event_id, schema enforcement, late-event routing by watermark, and gold features/labels with realistic chargeback delay; dbt tests and docs lineage.",
    files=["dbt/**", "pipeline/lakehouse.py", "lake/ (git-ignored)"],
    acceptance=[
        "All dbt tests pass (unique, not_null, accepted_values, custom range tests).",
        "Silver has exactly the unique event ids; duplicates removed count is reported; late events land in the correct partition.",
        "Gold labels respect the chargeback delay (no label visible before its delay).",
    ],
    adr=["ADR-013 DuckDB+Parquet", "ADR-014 plain Parquet vs Iceberg/Delta", "ADR-015 dbt"],
    cov=["pipeline/lakehouse.py"],
    min_tests=8,
)
task(
    id="m2b-quality",
    title="M2b Pandera data contracts and quarantine",
    owner="claude-b",
    launch=2,
    depends_on=["m2b-lakehouse-dbt"],
    goal="Pandera contracts at ingestion plus asset checks for null rates, amount ranges, freshness, row-count anomalies and label delay; failing records go to a quarantine table instead of breaking the run.",
    files=["streaming/schemas.py", "pipeline/checks/**"],
    acceptance=[
        "Pandera rejects deliberately corrupted fixtures (one per rule).",
        "A bad batch lands in quarantine and the run still completes.",
    ],
    adr=["ADR-016 Pandera vs Great Expectations"],
    cov=["streaming/schemas.py", "pipeline/checks"],
    min_tests=8,
)
task(
    id="m2b-dagster",
    title="M2b Dagster orchestration",
    owner="claude-b",
    launch=2,
    depends_on=["m2b-quality"],
    goal="Daily-partitioned assets: ingest -> dbt silver/gold -> train -> score -> policy -> queue sim; idempotent reruns, backfills, asset checks that block downstream assets.",
    files=["pipeline/**"],
    acceptance=[
        "A full partition materializes.",
        "Rerunning it gives an identical output hash.",
        "A three-day backfill succeeds.",
        "A failing asset check blocks downstream assets.",
    ],
    adr=["ADR-012 Dagster vs Airflow vs Prefect"],
    cov=["pipeline"],
    min_tests=8,
)
task(
    id="m2b-agent-routing",
    title="M2b route AgentGuard agent events through the same pipeline",
    owner="claude-b",
    launch=2,
    depends_on=["m2b-dagster", "x1-agent-sim"],
    goal="X1's agent sessions (payment_attempt, source=agent) flow through the stream, bronze, silver and gold exactly like card events (one event schema, one pipeline).",
    files=["streaming/**", "pipeline/**", "dbt/**"],
    acceptance=[
        "Every one of the 7 attack types is produced, flows through the pipeline and appears in gold with ground truth intact.",
        "Agent and card events share silver/gold tables distinguished by `source`.",
    ],
    cov=["pipeline"],
    min_tests=6,
)
task(
    id="m2b-metrics",
    title="M2b pipeline benchmark",
    owner="claude-b",
    launch=2,
    depends_on=["m2b-agent-routing"],
    prereg=True,
    goal="Measure sustained events/sec, end-to-end latency p50/p99 (event produced to feature visible in Redis), duplicates removed, late events recovered, records quarantined, backfill hash match.",
    files=[
        "pipeline/bench.py",
        "experiments/m02b_pipeline_bench.py",
        "results/lab/m2b_pipeline.json",
    ],
    acceptance=[
        "Results JSON with every metric above and provenance.",
        "Backfill hash match is true.",
        "Targets follow docs/preregistration/m2b-metrics.md; misses are reported.",
    ],
    results=["results/lab/m2b_pipeline.json"],
    reproduce="{python} experiments/m02b_pipeline_bench.py --seed 42",
    cov=["pipeline/bench.py"],
    min_tests=5,
)
task(
    id="m2b-chaos",
    title="M2b chaos test: kill the consumer mid-batch",
    owner="claude-b",
    launch=2,
    depends_on=["m2b-streaming", "m2b-lakehouse-dbt"],
    goal="One chaos scenario: kill the bronze consumer mid-batch, restart, replay; prove no loss and no double counting in silver. Runbook entry draft for each Dagster check.",
    files=["streaming/chaos.py", "tests/fraudlab/m2b_chaos/**"],
    acceptance=[
        "Killing the consumer mid-batch and restarting gives exactly-once results in silver (no loss, no duplicates), asserted against the fake broker in CI and Kafka in the integration test."
    ],
    cov=["streaming/chaos.py"],
    min_tests=5,
)
task(
    id="m3-leaderboard",
    title="M3 model zoo and cross-dataset leaderboard",
    owner="claude-b",
    launch=3,
    depends_on=["m2-simulator"],
    prereg=True,
    goal="LogReg, Random Forest, XGBoost, LightGBM, Isolation Forest behind contracts.detector.Detector, ranked on ULB, PaySim and the simulator by PR-AUC, recall at 1% FPR and $ cost with bootstrap CIs, Holm-corrected paired bootstrap tests, Kendall's tau rank stability.",
    files=[
        "fraudlab/models/zoo.py",
        "fraudlab/eval/leaderboard.py",
        "experiments/m03_leaderboard.py",
    ],
    acceptance=[
        "Every model passes contracts.detector.check_detector_contract.",
        "The bootstrap CI test passes on synthetic data with a known answer; Holm correction matches a hand-computed example.",
        "The rank table is generated for all three datasets (ULB and PaySim parts skip cleanly with a message when the files are absent; the simulator part always runs).",
    ],
    results=["results/lab/m3_leaderboard.json"],
    reproduce="{python} experiments/m03_leaderboard.py --seed 42",
    adr=["ADR-005 gradient-boosted trees vs deep learning for tabular"],
    cov=["fraudlab/models", "fraudlab/eval/leaderboard.py"],
    min_tests=12,
)
task(
    id="m4-decision",
    title="M4 calibration and three-way expected-cost policy",
    owner="claude-b",
    launch=3,
    depends_on=["m3-leaderboard"],
    prereg=True,
    goal="Isotonic vs Platt calibration with reliability curves and Brier score; approve / step-up / decline expected-cost policy vs the best single threshold; Pareto curve, sensitivity heatmap over c_f and s, '$X saved per 10K' with CI. Must implement contracts.policy.DecisionPolicy so AgentGuard can adopt it (X6).",
    files=[
        "fraudlab/models/calibrate.py",
        "fraudlab/decision/{costs,policy}.py",
        "configs/lab/costs.yaml",
        "experiments/m04_decision.py",
    ],
    acceptance=[
        "Property tests: each action's expected cost behaves correctly as fraud probability rises; the policy picks the lowest-cost action.",
        "The calibration test shows reliability error under the threshold in the pre-registration.",
        "The three-way policy is never worse than the best single threshold on validation.",
    ],
    results=["results/lab/m4_decision.json"],
    reproduce="{python} experiments/m04_decision.py --seed 42",
    adr=["ADR-003 isotonic vs Platt", "ADR-004 three-way policy vs single threshold"],
    cov=["fraudlab/decision", "fraudlab/models/calibrate.py"],
    min_tests=12,
)
task(
    id="m4-conformal",
    title="M4 conformal false-alert control",
    owner="claude-b",
    launch=3,
    depends_on=["m4-decision"],
    prereg=True,
    goal="Class-conditional split conformal on legitimate calibration scores (threshold = ceil((n+1)(1-alpha))-th order statistic); empirical false-alert rate over 1,000 splits; a drift failure demo.",
    files=["fraudlab/models/conformal.py", "experiments/m04_conformal.py"],
    acceptance=[
        "The empirical false-alert rate stays within alpha plus Monte Carlo tolerance over 1,000 splits.",
        "Under simulated drift the guarantee visibly breaks (the demo is a test with a recorded result).",
    ],
    results=["results/lab/m4_conformal.json"],
    reproduce="{python} experiments/m04_conformal.py --seed 42",
    adr=["ADR-008 class-conditional split conformal vs tuned threshold"],
    cov=["fraudlab/models/conformal.py"],
    min_tests=8,
)
task(
    id="m5-selection-bias",
    title="M5 hidden label bias from the feedback loop",
    owner="claude-b",
    launch=3,
    depends_on=["m2-simulator"],
    prereg=True,
    goal="Rounds of a legacy model flagging top-k alerts, only reviewed alerts get labels, unreviewed fraud surfaces later as chargebacks for a fraction q. Compare naive, 1% random exploration, and IPW (clipped and self-normalized) against ground truth.",
    files=["fraudlab/bias/{feedback_loop,ipw}.py", "experiments/m05_selection_bias.py"],
    acceptance=[
        "On simulated data with known propensities, the IPW estimate is unbiased within its CI and the naive estimate is not.",
        "The variance cost of IPW (and clipped / self-normalized variants) is reported.",
    ],
    results=["results/lab/m5_selection_bias.json"],
    reproduce="{python} experiments/m05_selection_bias.py --seed 42",
    adr=["ADR-007 exploration + IPW vs naive vs doubly robust"],
    cov=["fraudlab/bias"],
    min_tests=8,
)
task(
    id="m5-queue",
    title="M5 analyst queue simulator",
    owner="claude-b",
    launch=3,
    depends_on=["m2-simulator"],
    prereg=True,
    goal="heapq discrete-event simulation: N analysts clear mu alerts per hour with a 24 h deadline; FIFO vs probability vs expected $ loss ordering; backlog, p50/p95 time to review, $ caught within 24 h, expired alerts; staffing curve.",
    files=[
        "fraudlab/queue/{des,policies}.py",
        "experiments/m05_queue.py",
        "configs/lab/queue.yaml",
    ],
    acceptance=[
        "Tests against a known queueing result (an M/M/c queue's average wait matches theory within tolerance).",
        "Deadline accounting and correct ordering for each policy.",
    ],
    results=["results/lab/m5_queue.json"],
    reproduce="{python} experiments/m05_queue.py --seed 42",
    adr=["ADR-010 heapq discrete-event simulation vs SimPy"],
    cov=["fraudlab/queue"],
    min_tests=8,
)
task(
    id="m6-redteam",
    title="M6 constrained black-box evasion attacker (card features)",
    owner="claude-b",
    launch=3,
    depends_on=["m3-leaderboard"],
    prereg=True,
    goal="Black-box attacker on simulator features; only realistic features change (amount, time, merchant category, splitting a purchase); history features fixed. Budget = query count and max change. Evasion vs budget, adversarial retraining, clean-accuracy cost.",
    files=["fraudlab/redteam/{attacker,constraints}.py", "experiments/m06_redteam.py"],
    acceptance=[
        "The attacker respects every constraint (property test).",
        "Evasion rate rises as the budget grows.",
        "Retraining reduces evasion at a fixed budget (or the miss is reported).",
    ],
    results=["results/lab/m6_redteam.json"],
    reproduce="{python} experiments/m06_redteam.py --seed 42",
    cov=["fraudlab/redteam"],
    min_tests=8,
)
task(
    id="m6-memos",
    title="M6 SHAP facts packet and verified memos",
    owner="claude-b",
    launch=3,
    depends_on=["m3-leaderboard"],
    prereg=True,
    goal="SHAP top-k contributions become a structured facts packet; the memo is written only from that packet (LLM optional, template fallback default); a rule-based verifier (number and feature matching, optional LLM judge) flags unbacked claims. Report the ungrounded-claim rate before and after the verifier. The verifier must be reusable by AgentGuard's intent layer (X6).",
    files=[
        "fraudlab/explain/{shap_facts,memo,verifier}.py",
        "experiments/m06_memos.py",
        "configs/lab/llm_cache/**",
    ],
    acceptance=[
        "The verifier catches 100% of planted false claims in a test set.",
        "Memos without an API key fall back to the template; no key is ever required.",
    ],
    results=["results/lab/m6_memos.json"],
    reproduce="{python} experiments/m06_memos.py --seed 42",
    adr=["ADR-009 grounded facts packet + verifier vs free-form LLM or RAG"],
    cov=["fraudlab/explain"],
    min_tests=8,
)

# ------------------------------------------------------------------ claude-b: reruns (REQ-9, REQ-12)
# Real-data runs write NEW results files (`*_ulb.json`, `*_real.json`); the simulator results stay as merged.
# M5 selection bias and M6 are pre-registered on simulated data only, so they have no real-data rerun here.

task(
    id="m5-queue-rerun",
    title="M5 analyst queue: rerun with the amended validity check (REQ-9)",
    owner="claude-b",
    launch=3,
    depends_on=["m5-queue", "resolve-reqs-4"],
    goal=(
        "Implement the validity check exactly as in amendment A1 of docs/preregistration/m5-queue.md (5 independent runs of "
        "2,000,000 arrivals, 10,000 warm-up, validity seeds 4000 to 4004, mean signed relative error within +/-5% of Erlang-C "
        "at utilisation 0.5, 0.8 and 0.95), then rerun the experiment and report the policy results. If validity still fails, "
        "report that and no policy result. A miss at utilisation 1.0 is published as a miss."
    ),
    files=[
        "fraudlab/queue/**",
        "experiments/m05_queue.py",
        "configs/lab/queue.yaml",
        "results/lab/m5_queue.json",
        "results/lab/figures/m5_queue.png",
    ],
    acceptance=[
        "The validity check follows amendment A1 (run counts, arrivals, warm-up, seeds, pass rule) and the config pins them; a test fails if any of them is changed.",
        "The results file records each validity run's signed error, the mean and its standard error, and the amendment id it was run under.",
        "Policy seeds stay 2000 to 2099 and criteria 2 to 4 are evaluated unchanged; the withheld-table logic only applies when the amended validity check fails.",
        "The rerun overwrites results/lab/m5_queue.json; the earlier failed official run stays in git history and is quoted in the amendment.",
    ],
    results=["results/lab/m5_queue.json"],
    reproduce="{python} experiments/m05_queue.py --seed 42",
    cov=["fraudlab/queue"],
    min_tests=8,
)
task(
    id="m1-real-ulb",
    title="M1 rerun on the real ULB credit-card data (REQ-12)",
    owner="claude-b",
    launch=3,
    depends_on=["m1-leaky-vs-honest", "resolve-reqs-4"],
    goal=(
        "Evaluate the five pre-registered M1 conditions on the real ULB file (data/raw/creditcard.csv, pinned in data/manifest.json), "
        "exactly as docs/preregistration/m1-leaky-vs-honest.md already says. The simulator result is not replaced."
    ),
    files=[
        "fraudlab/eval/m1.py",
        "fraudlab/data/ulb.py",
        "experiments/m01_leaky_vs_honest.py",
        "configs/lab/m1.yaml",
        "results/lab/m1_leaky_vs_honest_ulb.json",
        "results/lab/figures/m1_waterfall_ulb.png",
    ],
    acceptance=[
        "`--data ulb` writes results/lab/m1_leaky_vs_honest_ulb.json with data_kind `real`, the file's sha256 equal to data/manifest.json, and the same metric keys as the simulator file.",
        "All five pre-registered conditions are evaluated and reported as met or missed; nothing is retuned after seeing them. The ablation order is unchanged.",
        "Missing data skips with a message (CI has no ULB file); the test that needs the real file is marked to skip, never to pass.",
        "Two runs give the same results hash.",
    ],
    results=["results/lab/m1_leaky_vs_honest_ulb.json"],
    reproduce="{python} experiments/m01_leaky_vs_honest.py --seed 42 --data ulb",
    cov=["fraudlab/eval/m1.py"],
    min_tests=5,
)
task(
    id="m3-real-data",
    title="M3 leaderboard on ULB and PaySim (REQ-12)",
    owner="claude-b",
    launch=3,
    depends_on=["m3-leaderboard", "resolve-reqs-4"],
    goal=(
        "Run the pre-registered M3 leaderboard on ULB and PaySim as well as the simulator, under amendment A1 of "
        "docs/preregistration/m3-leaderboard.md: PaySim training rows are reduced after the time split to all frauds plus 20 legitimate "
        "rows per fraud (seed 42), for every model alike; validation and test are used in full. Budget: the whole run should take "
        "under 60 minutes on the owner's machine; if it cannot, mark the task blocked with the measured time, do not change the rule."
    ),
    files=[
        "fraudlab/models/zoo.py",
        "fraudlab/eval/leaderboard.py",
        "fraudlab/data/paysim.py",
        "fraudlab/data/ulb.py",
        "experiments/m03_leaderboard.py",
        "configs/lab/m3_real.yaml",
        "results/lab/m3_leaderboard_real.json",
        "results/lab/figures/m3_leaderboard_real.png",
    ],
    acceptance=[
        "A test checks the PaySim rule on a small frame: all train frauds kept, legitimate rows at 20 per fraud, deterministic for the seed, validation and test untouched, split made before subsampling.",
        "results/lab/m3_leaderboard_real.json has ULB, PaySim and simulator parts with data_kind per part, the dataset sha256 from data/manifest.json, train row counts before and after, and the PaySim rows labelled as trained on a subsample.",
        "Every pre-registered threshold (1 to 5) is evaluated per dataset and reported as met or missed; misses are not retuned. The simulator part must equal the merged simulator results for the same seed.",
        "Missing data skips cleanly with a message; real-data tests skip when the files are absent.",
        "The winner per dataset is written to the results file for M4 to read.",
    ],
    results=["results/lab/m3_leaderboard_real.json"],
    reproduce="{python} experiments/m03_leaderboard.py --seed 42 --config configs/lab/m3_real.yaml --out results/lab/m3_leaderboard_real.json --figure results/lab/figures/m3_leaderboard_real.png",
    cov=["fraudlab/data/paysim.py"],
    min_tests=8,
)
task(
    id="m4-real-data",
    title="M4 decision policy and conformal on the real datasets (REQ-12)",
    owner="claude-b",
    launch=3,
    depends_on=["m3-real-data", "m4-decision", "m4-conformal", "resolve-reqs-4"],
    goal=(
        "Run M4 (calibration and three-way policy, then class-conditional conformal) on ULB and PaySim with the M3 winner of each "
        "dataset from results/lab/m3_leaderboard_real.json, exactly as the m4-decision and m4-conformal pre-registrations say "
        "(time-ordered 60/20/20, calibration fitted on validation). Probabilities from PaySim models trained on the subsample are "
        "recalibrated here, which is what M4 is for."
    ),
    files=[
        "fraudlab/decision/**",
        "fraudlab/models/calibrate.py",
        "fraudlab/models/conformal.py",
        "experiments/m04_decision.py",
        "experiments/m04_conformal.py",
        "configs/lab/m4_real.yaml",
        "results/lab/m4_decision_real.json",
        "results/lab/m4_conformal_real.json",
    ],
    acceptance=[
        "Both results files have ULB and PaySim parts with data_kind real, the dataset sha256, and the model (M3 winner) named per dataset; they are read from the M3 real results file, not retyped.",
        "Every pre-registered threshold of m4-decision and m4-conformal is evaluated per dataset and reported as met or missed; misses are not retuned.",
        "A dataset without a pinned file is skipped with a message; the simulator results are not replaced.",
    ],
    results=["results/lab/m4_decision_real.json", "results/lab/m4_conformal_real.json"],
    reproduce="{python} experiments/m04_decision.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_decision_real.json && {python} experiments/m04_conformal.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_conformal_real.json",
    cov=["fraudlab/decision"],
    min_tests=8,
)

# ------------------------------------------------------------------ cursor: product surface, docs, launches

task(
    id="app-shell",
    title="App shell: Home.py, navigation, results loader, honesty banner",
    owner="cursor",
    launch=1,
    depends_on=["agent-ops"],
    prio_group="shell",
    goal="Streamlit multipage shell that reads results/*.json (never hard-coded numbers), shows the 'all data is simulated' banner on every page, and runs without any upload.",
    files=["app/Home.py", "app/shell/**", "tests/root/app_shell/**"],
    acceptance=[
        "streamlit.testing.AppTest smoke test for Home and for every page that exists.",
        "Every number rendered comes from a results file (test greps for numeric literals).",
        "The banner is on every page.",
    ],
    gate_tests=["tests/root/app_shell"],
    min_tests=5,
    cov=["app/shell"],
)
task(
    id="readme-numbers",
    title="README generator and README-numbers drift test",
    owner="cursor",
    launch=1,
    depends_on=["agent-ops"],
    prio_group="shell",
    goal="`scripts/gen_readme.py` renders the headline block from results/**/*.json; CI fails if any README number no longer matches results/. Layered README (30-second, 5-minute, deep-dive).",
    files=["README.md", "scripts/gen_readme.py", "tests/root/readme_numbers/**"],
    acceptance=[
        "The README numbers test fails when a results value is changed and passes when regenerated.",
        "Missing results render as 'pending', never a made-up number.",
        "Every number in README.md and docs/*.md that looks like a result is traceable to a results file.",
    ],
    gate_tests=["tests/root/readme_numbers"],
    min_tests=5,
    cov=["scripts/gen_readme.py"],
)
task(
    id="x4-arena",
    title="X4 Agent Checkout Arena (runs the real firewall in-process)",
    owner="cursor",
    launch=1,
    depends_on=["x2-firewall", "x3-eval", "app-shell"],
    goal="Landing page: type an intent, watch the agent shop step by step, toggle an attack (e.g. inject a hidden prompt into a merchant page), watch the four layers light up with the decision, reason trace and a short verified memo. REAL firewall, in-memory state store, no backend, no replay. Cold start under 15 s. Wake-up message for sleeping free hosts.",
    files=[
        "app/Home.py",
        "app/pages/agent_arena.py (integrator override of the A glob)",
        "app/shell/**",
        "docs/arena.md",
    ],
    acceptance=[
        "AppTest: every one of the 7 attacks can be toggled. Six yield a non-approve decision with the expected layer lit, for every variant. Hijacked credentials is the X3 miss (catch rate 0.008): the page must say 'not caught' and quote the rate from results/agentguard/x3_eval.json, never fake a catch.",
        "Benign flow approves.",
        "The page imports agentguard and calls Firewall.check (a test patches check and sees it called: no replay).",
        "No network access and no API key needed (test runs with sockets disabled).",
        "Cold start (import + first decision) measured and recorded in results/arena_coldstart.json.",
    ],
    gate_tests=["tests/root/x4_arena"],
    min_tests=10,
    cov=["app/shell/arena.py"],
    results=["results/arena_coldstart.json"],
    reproduce="{python} scripts/arena_coldstart.py --keep-if-same",
)
task(
    id="x4-bench-release",
    title="X4 AgentPay-Bench v1.0 packaging, scoring docs, contribution guide",
    owner="cursor",
    launch=1,
    depends_on=["x3-eval", "x4-arena"],
    goal="Package the frozen v1.0 benchmark (dataset files, generator, scoring script, taxonomy mapping, dataset card, CITATION.cff, attack-pack contribution guide). Publishing to Hugging Face Datasets and Zenodo needs the owner's accounts: prepare everything, log the exact publish steps in .agents/DECISIONS_NEEDED.md.",
    files=[
        "docs/bench/**",
        "CITATION.cff",
        "scripts/package_bench.py",
        "tests/root/x4_bench_release/**",
    ],
    acceptance=[
        "Scoring script reproduces the published numbers from the packaged dataset on a fresh clone (test).",
        "Dataset card and CC-BY notice present; checksums recorded.",
        "Contribution guide's example attack pack validates.",
    ],
    gate_tests=["tests/root/x4_bench_release"],
    min_tests=6,
)
task(
    id="adrs-launch1",
    title="ADRs for launch 1",
    owner="cursor",
    launch=1,
    depends_on=["x3-eval", "m1-leaky-vs-honest"],
    goal="Finalize ADR-000, 001, 002, 021-028 from worker drafts with evidence links to results JSON.",
    files=["docs/decisions/**"],
    acceptance=[
        "Every ADR uses the template (status, context, options, decision, why not, evidence, consequences, revisit); evidence links resolve to existing results files."
    ],
    gate_tests=["tests/root/adrs"],
    min_tests=3,
)
task(
    id="launch1-gate",
    title="LAUNCH 1 gate: tag v1.0",
    owner="cursor",
    launch=1,
    depends_on=[
        "x1-agent-sim",
        "x2-firewall",
        "x3-eval",
        "m1-leaky-vs-honest",
        "x4-arena",
        "x4-bench-release",
        "readme-numbers",
        "adrs-launch1",
    ],
    goal="Go/no-go: all tests green, `make reproduce` works on a fresh clone (no keys), README numbers test green, `make doctor` green, ADRs and prereg results filled (hit or miss). Then tag v1.0 and write the release notes.",
    files=["docs/launch/launch1.md", "CHANGELOG.md"],
    acceptance=[
        "scripts/launch_gate.py passes on a fresh clone in a temp dir with an empty environment.",
        "Every prereg file has a Result section linking its results JSON.",
    ],
    gate_tests=["tests/root/launch1"],
    min_tests=3,
)
task(
    id="m7-serving",
    title="M7 FastAPI /score with Redis online features",
    owner="cursor",
    launch=4,
    depends_on=["m2-features-parity", "m4-decision"],
    goal="FastAPI service using Redis online features, docker-compose (valkey or redis 7.2 image), latency benchmark p50/p99 including feature lookup.",
    files=["api/**", "docker-compose.yml", "Makefile", "results/serving/m7_serving.json"],
    acceptance=[
        "API contract tests (schema in, schema out): /score accepts a payment_attempt event (the shared schema) and returns a decision with action, probability, expected costs, features and a reason trace; invalid events get 422.",
        "Features come from the Redis online store (the M2 definitions); scoring a card's second payment sees the first.",
        "Latency benchmark recorded in results JSON: p50 and p99 including the feature lookup (volatile), with deterministic model and decision metrics, reproducible by seed.",
    ],
    gate_tests=["tests/root/m7_serving"],
    min_tests=6,
    cov=["api"],
    results=["results/serving/m7_serving.json"],
    reproduce="{python} -m api.bench --seed 42",
)
task(
    id="m7-app",
    title="M7 remaining app pages (lab_* and agent_* assembly), deploy docs",
    owner="cursor",
    launch=4,
    depends_on=["app-shell", "m3-leaderboard", "m4-decision", "m5-queue"],
    goal="Assemble Results overview, Leaky vs Honest, Leaderboard, Decision Lab, Queue Simulator pages (page code from claude-b under app/pages/lab_*; integrate and smoke-test), Streamlit Community Cloud and Hugging Face Space deploy docs.",
    files=[
        "app/**",
        "app/pages/lab_*.py (integrator override of the B glob: no claude-b task builds them)",
        "docs/deploy.md",
        ".agents/DECISIONS_NEEDED.md",
    ],
    acceptance=[
        "AppTest smoke test for every page, with the committed results and with an empty results folder.",
        "Each lab page shows its numbers straight from results/lab/*.json (a changed file changes the page) with provenance; no hard-coded numbers.",
        "The Decision Lab recomputes the cheapest action from the M4 cost functions when the costs change.",
        "The deployed URL loads without an upload: no page asks for a file, deploy files for Streamlit Community Cloud and a Hugging Face Space exist (manual step logged to DECISIONS_NEEDED).",
    ],
    gate_tests=["tests/root/m7_app"],
    min_tests=6,
    cov=["app/shell/lab.py"],
)
task(
    id="launch2-gate",
    title="LAUNCH 2 gate: data engineering story and adapters, tag v2.0",
    owner="cursor",
    launch=2,
    depends_on=["launch1-gate", "m2b-metrics", "m2b-chaos", "x5-adapters", "m2-features-parity"],
    goal="Same launch checklist; includes the chaos runbook and pipeline numbers.",
    files=["docs/launch/launch2.md", "CHANGELOG.md"],
    acceptance=["scripts/launch_gate.py --launch 2 passes."],
    gate_tests=["tests/root/launch2"],
    min_tests=3,
)
task(
    id="launch3-gate",
    title="LAUNCH 3 gate: evidence base upgrades AgentGuard, tag v3.0",
    owner="cursor",
    launch=3,
    depends_on=[
        "launch2-gate",
        "x6-upgrades",
        "m4-conformal",
        "m5-selection-bias",
        "m5-queue",
        "m6-redteam",
    ],
    goal="Same launch checklist; includes the measured improvement of X6.",
    files=["docs/launch/launch3.md", "CHANGELOG.md"],
    acceptance=["scripts/launch_gate.py --launch 3 passes."],
    gate_tests=["tests/root/launch3"],
    min_tests=3,
)
task(
    id="launch4-gate",
    title="LAUNCH 4 gate: write-up, model card, datasheet, threat model, postmortem, tag v4.0",
    owner="cursor",
    launch=4,
    depends_on=["launch3-gate", "m7-app", "m7-serving"],
    goal="GitHub Pages write-up (mkdocs), model card, simulator datasheet, threat model, lab notebook, glossary, one simulated incident with blameless postmortem, resume bullets, 3-minute video script. Zenodo DOI and video upload are owner steps logged in DECISIONS_NEEDED.",
    files=[
        "site/**",
        "docs/**",
        "mkdocs.yml",
        "api/incident.py",
        "api/monitor.py",
        "results/serving/m7_incident.json",
        "scripts/gen_site.py",
        "scripts/site_hooks.py",
        "scripts/check_links.py",
        "scripts/launch_gate.py",
        "scripts/gen_readme.py",
        "Makefile",
        ".github/workflows/**",
        "CHANGELOG.md",
        "README.md",
    ],
    acceptance=[
        "mkdocs build --strict succeeds.",
        "Link check passes.",
        "scripts/launch_gate.py --launch 4 passes.",
        "The simulated incident is replayed through /score from a fixed seed; the postmortem's numbers trace to its results file.",
    ],
    gate_tests=["tests/root/launch4"],
    min_tests=3,
    cov=["api/incident.py", "api/monitor.py", "scripts/gen_site.py", "scripts/check_links.py"],
    results=["results/serving/m7_incident.json"],
    reproduce="{python} -m api.incident --seed 42",
)
