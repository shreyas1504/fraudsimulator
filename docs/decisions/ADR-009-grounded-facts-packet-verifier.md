# ADR-009: a grounded facts packet plus a rule verifier, not free-form LLM memos or RAG

- Status: accepted
- Date: 2026-12-16
- Task: m6-memos

## Context
Analysts read an investigation memo per alert. A memo that states a number, feature or direction the model did not
produce is worse than no memo. The default path must also run with no API key and no network.

## Options considered
- A free-form LLM memo.
- Retrieval-augmented generation over case notes.
- Exact-string verification against the canonical template.
- A facts packet per alert, memos written only from the packet, and a closed-world rule verifier.

## Decision
Build a facts packet per alert (transaction id, score, threshold, amount, action and the top exact SHAP contributions).
Write memos only from the packet: a template with several phrasings by default, with an LLM as an optional plug-in that
is never required. Pass every memo through a closed-world rule verifier (`fraudlab/explain/verifier.py`): each line must
parse as a supported claim and match the packet at the precision it is written in; anything else is flagged, and a
flagged LLM draft falls back to the template memo.

## Why not the others
- Free-form LLM memo: fluent, but unbacked claims slip through, and it needs a key and the network.
- RAG over case notes: more context, but the claims are no longer checkable against model evidence.
- Exact-string verification: catches every planted claim but rejects any paraphrase; it flagged 99.5% of grounded memos
  (`results/lab/m6_memos.json#metrics.baselines`).

## Evidence
- Frozen sets committed before the verifier existed (`results/lab/m6_memos.json`): every planted false claim caught
  (`results/lab/m6_memos.json#metrics.planted_catch_rate`), no grounded memo falsely flagged
  (`results/lab/m6_memos.json#metrics.grounded_false_flag_rate`), and ungrounded memos from the embellishing writer
  went from 0.311 to 0.000 after the verifier (`results/lab/m6_memos.json#metrics.embellishing_writer`).

## Consequences
Closed world means an LLM that phrases claims differently is flagged and falls back; widening the grammar is a code
change with tests, not a prompt change. The interface mirrors AgentGuard's L3 verifier, so X6 can reuse it.

## Revisit when
Revisit if analysts need claims the grammar cannot express, or if a real LLM writer is evaluated on the same frozen sets
and its fallback rate makes the plug-in pointless.
