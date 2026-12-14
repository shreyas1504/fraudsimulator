# x2b-portable-fixture-hash: Make the x2b v2 fixture hash platform independent (CI on Linux is red)

## Owner
claude-a  (launch 2, priority 1)

## Depends on
- x2b-intent-v2

## Goal
The v2 fixture's manifest sha256 covers the gzip bytes, which differ between zlib builds, so test_generator_is_deterministic_and_reproduces_the_manifest fails on GitHub's Linux runners (regenerated 67de9b70 against manifest 8dde69da) and the required lint-test check is red. Hash the decompressed JSONL instead. The fixture content and the verifier do not change.

## Files allowed
Task focus:
- experiments/x2_fixtures_v2.py
- experiments/x2_fixtures.py
- experiments/x2b_intent_v2.py
- tests/agentguard/fixtures/intent_v2/MANIFEST.json
- tests/agentguard/fixtures/intent/MANIFEST.json
- tests/agentguard/x2b_intent_v2/**
- tests/agentguard/x2b_portable_fixture_hash/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x2b-portable-fixture-hash`):
- `agentguard/**`
- `tests/agentguard/**`
- `experiments/x*`
- `experiments/x*/**`
- `configs/agentguard/**`
- `results/agentguard/**`
- `mk/product.mk`
- `app/pages/agent_*`
- `app/pages/agent_*/**`
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/claude-a.md`, `.agents/handoff/drafts/claude-a/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x2b_portable_fixture_hash`.
1. The manifest gains `content_sha256`, the sha256 of the decompressed JSONL bytes. The existing `sha256` of the committed .gz file is kept unchanged as a record of the file as built, so results/agentguard/x2b_intent_v2.json and its hash do not change.
2. The fixture test and experiments/x2b_intent_v2.py check `content_sha256` (portable) and never the .gz bytes; regenerating the fixture under a different gzip implementation (a test monkeypatches gzip.compress to use another compresslevel) still reproduces `content_sha256`.
3. The same fix is applied to the v1 fixtures if their test hashes gzip bytes; the committed fixture contents are byte-for-byte unchanged when decompressed, and the x2b freeze-order test still passes.
4. On the next push the GitHub lint-test check is green for this test (the integrator confirms after merge).

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=x2b-portable-fixture-hash`)
```json
{
  "tests": [
    "tests/agentguard/x2b_portable_fixture_hash"
  ],
  "min_tests": 5,
  "regression": [
    "tests/agentguard"
  ],
  "lint": [
    "agentguard",
    "tests/agentguard",
    "experiments"
  ]
}
```

## Definition of done
- Acceptance tests were written first, are listed in this card, and all pass.
- `make gate TASK=<id>` is green on the final commit (ruff, task tests, regression, >= 80% coverage on the task's modules).
- Runs end to end through its public entry point (`make` target, Dagster asset, API route or app page), not only a notebook.
- Deterministic: two runs with the same seed give identical results hashes.
- Every number written anywhere comes from a results JSON with provenance (see contracts/results.py).
- ADR draft and lab-notebook entry saved under .agents/handoff/drafts/<worker>/ (the integrator finalizes them into docs/).
- PR is open from agent/<worker>/<task>, `scripts/agent_done <id>` succeeded, and a `## <id>` handoff section exists.
