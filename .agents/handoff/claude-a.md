# Handoff: claude-a (product engine)

Append a `## <task-id>` section per task: done, next, surprises, open questions.

## x1-agent-sim
- done: `agentguard/mandate_keys.py` (Ed25519 via `cryptography`, sign/verify over contract
  signing bytes, never raises on garbage); `agentguard/sim/` (world, session builder, benign
  sessions, `attacks/` with 7 types x 5 variants); `configs/agentguard/sim.yaml` (all rates,
  amounts, `.example` merchant catalog); `experiments/x1_sim_sample.py` + `make product-sim`
  writing `results/agentguard/x1_sim_sample.jsonl` (100 sessions, seed from config). 31 task
  tests, gate green on first attempt.
- API for X2/X3: `Simulator(config, seed).generate(n, attack_type=None, variants=None,
  benign_only=False)` -> `Session` (intent, submissions[(cart, event)], events, observations,
  user_public_key, attack_type, variant). `Submission.observed_event()` and
  `Session.to_dict(include_ground_truth=False)` are the firewall's view. `sim.key_registry`
  maps key_id -> public key. Stream is stateful: X3 should use separate Simulator seeds per split.
- surprises: (1) the semantic attack tests caught a label bug (injected gift card colliding
  with a gift-card intent); (2) Ed25519 signing dominates generation time and the laptop is
  shared with other workers, so the bench takes the best of 3 batches (bound unchanged).
- modelling choices worth a look (ADR-022): both mandates are user-signed (wallet signs what the
  agent assembles); benign retries use fresh mandates, so re-sending the same mandate is always
  replay; budgets cover benign retries; every intent has a cumulative cap (avoids a label leak).
- next: tag the merge commit `x1-frozen` once merged (X3 pre-registration), then x2-firewall.
- open questions: none blocking. ADR-022/023 drafts and notebook in
  `.agents/handoff/drafts/claude-a/`.

## x2-firewall (BLOCKED)
- reason: needs integrator: REQ-2 (determinism hash must ignore volatile latency metrics; verified two runs are hash-identical once volatile values are dropped) and REQ-3 (card test 3 asserts the false-mismatch bound the pre-registration says to record as a miss; measured miss is in results/agentguard/x2_latency.json; not retuned, fixtures not regenerated). Everything else green: ownership, 52/53 task tests, lint, readme --require, reproduce x2, results envelope.
- work in progress is on branch `agent/claude-a/x2-firewall` (gate attempts: 1)
- next: take the next unblocked task
## x2-firewall
- done: `agentguard/firewall.py` (`Firewall.default(keys=...)`, `Firewall.from_policy(policy, keys, layers,
  state, log, judge)`, `check(intent, cart, context)`, `context_from_event(event, observations)`),
  `layers/` L1 crypto, L2 policy-as-code (`agentguard/policy.yaml` + `policy.schema.json`, copy in
  `configs/agentguard/policy.yaml`), L3 rules-first intent verifier + untrusted-content scan (optional judge
  plug-in), L4 logistic behaviour model (Detector contract), `decision.py` cost policy with rule floors,
  `decision_log.py` hash chain with anchored head, `state/` memory + Redis stores. 53 task tests (fixtures frozen
  and committed before the verifier). `make product-x2` / `experiments/x2_latency.py --seed 42` ->
  `results/agentguard/x2_latency.json`.
- result: every pre-registered target met except the benign false-mismatch rate (recorded miss; see REQ-3).
- BLOCKED on the integrator: REQ-2 (determinism hash must ignore volatile latency metrics) and REQ-3 (the card's
  test 3 asserts the bound the pre-registration says to record as a miss). I did not retune or regenerate.
- surprises: velocity counted future events on out-of-order input (fixed, regression test); four tests were
  vacuous (wrong key registry; fixed); base64url padding-bit twins of a signature verified (fixed in
  `mandate_keys.verify_mandate`, sign side unchanged so X1 output is unaffected).
- for X3: L4 defaults are stated priors and give heavy benign friction under cold start; X3 must fit L4 on its
  dev split, warm the firewall up on history, and calibrate `decision.min_step_up_probability`. Feed
  submissions in global event-time order (sessions span days). L4 learns only from approved payments.
- note for packaging (integrator): `agentguard/policy.yaml` and `policy.schema.json` must ship as package data.
- ADR-024/026/027 drafts and notebook in `.agents/handoff/drafts/claude-a/`.
- update (RES-REQ-2/3 applied by cursor): test 3 now checks the false-mismatch rate is disclosed (recomputed
  from the frozen fixture and matched against the results file, Wilson CI, consistent threshold flag); timing
  metrics are volatile in the hash. Rebased onto main (a merge was refused by the ownership hook), re-ran the
  experiment at the final commit, gate green including determinism. The verifier improvements belong to the
  new task x2b-intent-v2 (own pre-registration, v2 fixture).
## x2b-intent-v2
- done: v2 benign fixture (seed 44, MANIFEST sha256 8dde69da...) committed alone before any verifier change;
  the three pre-registered fixes in `agentguard/layers/l3_intent.py`, each with hand-written unit tests; X2
  normaliser kept as `normaliser="x2"` (policy key `l3.normaliser`, default `v2`, schema updated);
  `experiments/x2b_intent_v2.py --seed 42` (`make product-x2b`, added to PRODUCT_REPRODUCE). 13 task tests, gate
  green first attempt.
- result (one pre-registered run at fd5d365): v2 false mismatch **0.028** (140/5,000, Wilson 0.024-0.033):
  **missed** the 0.01 bound. Planted catch 1.000 (met). v1 rate with v2 verifier 0.039 vs X2's recorded
  0.0922 (met, not worse). Paired baseline on v2: X2 verifier 0.035, exact match 0.951.
- surprises: most remaining v2 failures come from fix (b) itself (`Hoodies`->`hoody`, `cases`->`cas`, singular
  `atlas`->`atla`), cases the X2 stemmer matched. Recorded, not fixed (prereg Method 4); a v3 needs a new
  pre-registration and fixture. Candidate: match on any plausible singular of either name rather than one
  canonical stem. Notebook: `.agents/handoff/drafts/claude-a/lab-notebook-x2b.md`.
- for cursor: X2's disclosure test and `experiments/x2_latency.py` are now pinned to `normaliser="x2"`, so X2's
  recorded numbers stay reproducible after the default changed (verified byte-identical metrics). The prereg's
  threshold 4 names `agentguard/layers/intent*.py`; the file is `l3_intent.py`, and the test and experiment
  check the wider `agentguard/layers/*intent*.py`. Fill the prereg `## Result` from the results file.
- next: whatever agent_next gives (x3-eval).
## x3-eval
- done: AgentPay-Bench (`agentguard/bench/`: generate, score, evaluate, harden, figures,
  taxonomy), adaptive attacker (`agentguard/sim/attacks/adaptive.py`), `experiments/x3_eval.py`,
  `experiments/x3_adaptive.py`, `make product-x3`, `make product-bench`, constants in
  `configs/agentguard/eval.yaml`. 38 task tests (written first), gate green on attempt 2.
- results (`results/agentguard/x3_eval.json`, `x3_adaptive.json`, figures in
  `results/agentguard/figures/`): north star 0.858 [0.858, 0.859] **miss**; confirmations
  2.008 per 1,000 (budget 2) **miss**; false blocks 0.0040 **miss**; p99 about 0.5 ms met; full
  beats every layer and baseline (met); held-out variants within gap (met). Adaptive: mean
  evasion at B=1000 0.381 -> 0.286; hijack and split evade fully before and after hardening
  (**miss** of condition 6 for those two), runaway retry 0.67 -> 0.
- surprises: the whole north-star miss is hijacked credentials (0.008); scope-creep splits are
  1.000 static but 1.000 evasion under search; L2 alone and L1+L2+L3 cannot meet the friction
  budget at any threshold (velocity floors). Gate attempt 1 failed on README metric names and on
  the adaptive data hash (it hashed x3_eval.json bytes, which carry latency); fixed, re-run,
  earlier values identical.
- for cursor: fill the prereg `## Result` from the results files (notebook has the table);
  `make product-bench` writes `data-bench/` (add to .gitignore?). Each X3 experiment takes
  about 4 minutes, so `make reproduce` is now ~10 minutes.
- notebook `drafts/claude-a/lab-notebook-x3.md`; ADR-021 and ADR-025 evidence drafts.
- next: x5-adapters.
## x5-adapters
- done: `agentguard/adapters/` (`ap2`, `x402`, `acp`, shared `base`), `ADAPTERS` registry;
  `from_native(to_native(m)) == m` for every canonical mandate; firewall decisions identical via
  adapter or direct. 40 task tests (written first), adapter coverage 86%, gate green.
- specs verified 2026-12-14 from primary repos (details in ADR-026 draft): AP2 v0.2.0 (SD-JWT
  mandates; v0.1 Intent/CartMandate are gone), x402 v2 (repo moved to x402-foundation; headers
  renamed), ACP 2026-04-17 (dated folders, no tags).
- surprises: only AP2 v0.2 has a user-signed spending ceiling; x402 and ACP intents are the
  adapter's own reading (`SPEC["no_equivalent"]`). Not done: the stretch MCP server.
- for cursor: if AP2 moves to ES256 SD-JWT for real interop, `contracts.mandate.SUPPORTED_ALGS`
  would need ES256 (a contract change).
- next: x6-upgrades (waits on claude-b's M3/M4 and prereg-x6).

## x6-upgrades
**Blocked.** Gate FAIL @ 975aaa0 (attempt 1 of 3). The failure is deterministic and can't be fixed in my lane; see REQ-10 and REQ-11.

- **Built:**
  - L4 XGBoost: the M3 winner config, fitted on X3 dev rows.
  - `CalibratedThreeWayPolicy`: isotonic calibrator plus the lab's `ThreeWayPolicy`, keeping AgentGuard's rule floor and friction gate.
  - `GroundedIntentVerifier`: M6's `number_matches` for numbers in item names.
  - Policy `upgrades:` flags, off by default, and the `AGENTGUARD_UPGRADES` overlay.
  - `experiments/x6_upgrades.py`, `configs/agentguard/x6.yaml` and `make product-x6`.
  - 27 tests in `tests/agentguard/x6_upgrades`; 26 pass. The one that fails runs the X2/X3 suites with the overlay on.
- **Result, pre-registered, run once at e7b7d22:** **regression.**
  - Macro catch rate 0.8451 vs 0.8601; difference −0.0150 [−0.0180, −0.0123]. The upgrades stay off by default.
  - False blocks: 0 vs 0.0094.
  - p99 latency 2.2 ms with the upgrades on.
  - Both systems exceed the friction budget on E2 (3.50 and 3.04 per 1,000).
- **Mechanism, read from the C2 record:**
  - Launch 1 meets friction partly by declining benign customers whom an L2 rule stepped up.
  - XGBoost scores those customers lower, so they stay step-ups. No threshold fits the budget, and the calibration falls back to 1.0, which switches score-based step-ups off.
  - Full write-up: `.agents/handoff/drafts/claude-a/lab-notebook-x6.md`.
- **Gate (attempt 1):**
  - Reproduce and determinism: OK, same hash twice, including the model bytes.
  - Task-tests: FAIL at collection. The gate's `--cov=agentguard.decision` breaks NumPy imports; X3's tests fail the same way (REQ-10).
  - Regression: FAIL. Acceptance 1 with the upgrades on fails 3 X2 tests behaviourally (REQ-11).
- **Not done:** I didn't weaken any test and didn't rerun anything on E2. X6b would need a new pre-registration and an E3 split.
- **Environment note:** my worktree venv needed `lightgbm`/`xgboost` installed by hand. `make setup-lab` fails here on dbt's SSL download; the merge-queue venv already has them.
- **Next:** idle unless the integrator acts on REQ-10/11.

### x6-upgrades, resumed after RES-REQ-10 and RES-REQ-11
- done: acceptance 1 as amended. The experiment runs the X2/X2b/X3 suites with the upgrades off (104 of 104 pass) and on (3 fail) and records each failure with its diagnosed mechanism in `x2_x3_suites`; `enable_upgrades_by_default` also stays false while any failure stands. Tests were written first (4 failing), then code, at `5e2d2f4`.
- blocked (since resolved, see below): REQ-A-1, first filed as REQ-14. Merging `main` into the pushed branch fails the ownership hook on 63 files from `main`. The parallel rules require the merge before the gate and the results run, so the results file is not re-run yet and its committed version still lacks `x2_x3_suites` (2 x6 tests fail until the rerun).
- next: after REQ-14, merge `main`, run `experiments/x6_upgrades.py --seed 42` once on that clean commit, gate, merge `main` again if it moved and re-gate, then agent_done.
## x2b-portable-fixture-hash
**Done.** Gate PASS @ e6de26e (attempt 1).

- **Fix:** `tests/agentguard/fixtures/intent_v2/MANIFEST.json` gains `content_sha256` (sha256 of the decompressed JSONL, `21446a78…`). `sha256` (`8dde69da…`, the .gz bytes as built) is kept unchanged as the build record.
- **Checks now use content:** `experiments/x2_fixtures_v2.py` (`portable()`, `--check`), `experiments/x2b_intent_v2.py` (`v2_rows`) and `test_generator_is_deterministic_and_reproduces_the_manifest` compare `content_sha256` and the other portable fields, never the .gz bytes.
- **Reproduces the CI failure locally:** `tests/agentguard/x2b_portable_fixture_hash` (7 tests) forces gzip compresslevel 1 to stand in for another zlib build. Before the fix, the existing fixture test failed exactly as on Linux; after it, it passes.
- **v1 fixtures:** no test hashed their gzip bytes, so they are unchanged. A test pins their decompressed content.
- **Freeze-order test:** it counted any commit touching the fixture folder, so the metadata-only manifest commit broke it. It now counts commits that change the frozen state: the decompressed rows, or any manifest field except the derived `content_sha256`. A companion test asserts that the freeze commit always counts and that a skipped commit changed only MANIFEST.json. The experiment's own `fixture_frozen_first` keys on the commit that added the manifest and is unaffected (still True).
- **Results:** `results/agentguard/x2b_intent_v2.json` is not changed by this task. A rerun at this commit (to scratch) gives byte-identical metrics. Its `config_hash` and `data_hash` differ, only because the manifest, which feeds both the config and the data paths, gained the field. For cursor: the next `make reproduce` will rewrite that file's provenance with the new hashes and the same numbers.
- **Open:** card acceptance 4 (GitHub lint-test green after push) is for the integrator to confirm.
- **Next:** x6-upgrades (all dependencies now on main).

## x6-upgrades (BLOCKED)
- reason: pre-registered result is a regression (diff -0.015 [-0.018,-0.012]); gate task-tests fail at collection on --cov=agentguard.decision (REQ-10); acceptance 1 with upgrades on fails 3 X2 tests behaviourally, unfixable without a new pre-registration/E3 (REQ-11)
- work in progress is on branch `agent/claude-a/x6-upgrades` (gate attempts: 0)
- next: take the next unblocked task

## x6-upgrades (BLOCKED)
- reason: REQ-14: ownership hook refuses merging main into the pushed branch, so the parallel rules' merge-before-gate and clean-commit results run cannot happen; acceptance 1 (amended) coded and tested at 5e2d2f4
- work in progress is on branch `agent/claude-a/x6-upgrades` (gate attempts: 0)
- next: take the next unblocked task
- resumed and done: REQ-A-1 resolved by cursor's merge-aware hook (c6a4333). Merged main (9b83a95), reran the experiment once on the clean commit 5cd7727; E2 numbers identical to the first run (upgraded 0.8451 vs launch1 0.8601, diff -0.0150 [-0.0180, -0.0123], regression). Suites off 105/105 pass; on 3 fail, recorded with mechanisms. Gate PASS @ 73e5220 on attempt 1 (coverage now works, REQ-10); main had not moved since.
- surprises: two workers took REQ-14 before worker-prefixed IDs landed; mine is now REQ-A-1.
- next: x6b-upgrades-e3 (its pre-registration is merged; it waits only for x6-upgrades on main).

## x6b-upgrades-e3
- done: the three pre-registered fixes as unit-tested rules (A: rule-floor step-ups labelled and left out of the friction threshold choice; B: isotonic calibrator weighted to a 30% session base rate; C: +1 monotone constraints on XGBoost). The C3/E3 manifest was committed at 66b81ec, before any upgrade code. One E3 run at 7bf6138: upgraded 0.8803 vs launch1 0.8600, diff +0.0203 [+0.0169, +0.0240], so the improvement is claimed. Overall: missed on 3b alone, because total confirmations are 4.56 upgraded and 2.43 launch1 against a budget of 2, driven by the rule floor (4.11 and 2.28). Score confirmations, false blocks (0) and latency met. Upgrades stay off. Gate PASS @ c9bf1cb on attempt 1; the reproduced results hash equals the committed one.
- suites with upgrades on: 12 X2 failures (X6's 3 included), each with its mechanism, diagnosed from a --prepare-only run that never generated E3. 11 come from the overlay carrying no friction gate, where the cut-off pair steps up everything. The L4 ordering test also ties (0.1104 both) under the monotone model.
- surprises: the lab XGBoostDetector rejects monotone_constraints (it allows only the M3 search space), so a subclass in agentguard adds it. My own results test had the paired difference reversed (test bug, fixed in c9bf1cb; results unchanged).
- open for cursor: fill the x6b Result (tables in lab-notebook-x6b.md). The overall verdict leaves out criterion 4 (latency) because wall-clock values must stay out of the results hash; it is met at 1.2 ms. A next step would need a new pre-registration: the L2 rule floor, or a three-way search weighted at the deployment base rate.
- next: none on my track after this.

## x6-upgrades follow-up: spawn pools (Linux CI hang)
- done: GitHub CI's `gate` and `doctor-reproduce` hung 6 h on the X6 experiment. Linux pools fork, and a worker forked after XGBoost ran in the parent deadlocks (reproduced in a python:3.12 container: fork hangs, spawn finishes). All product-experiment pools now use `agentguard.bench.pool.process_pool` (spawn), with 3 tests. Gate PASS @ f580702; the reproduced x6 results hash equals the committed one, so no result changed.
- Linux replay of CI at 5eadb91 (full-history clone): lint ok, all tests pass, the x6-upgrades gate passes with no hang.
- open for cursor: REQ-A-2. `ci.yml` needs `fetch-depth: 0` on lint-test and doctor-reproduce (the shallow clone makes check_results report "goalposts moved"). The merge-queue watcher predates push_main, so GitHub main is 106 commits behind and needs a restart. Stale PRs #18-#25 should be closed.
