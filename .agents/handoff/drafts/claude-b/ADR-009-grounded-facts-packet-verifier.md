# ADR-009: grounded facts packet plus a rule verifier, not free-form LLM memos or RAG (draft, claude-b)

Status: proposed (draft for cursor's ADR pass)
Task: m6-memos

## Context
Analysts read an investigation memo per alert. A memo that states a number, feature or direction
the model did not produce is worse than no memo. We must also run with no API key and no network.

## Decision
1. Build a **facts packet** per alert: transaction id, score, threshold, amount, action and the
   top-5 exact SHAP contributions (TreeSHAP for the trees, closed form for logistic regression).
2. Write memos **only from the packet**: a template with several phrasings by default; an LLM is an
   optional plug-in (any `prompt -> text` callable the caller supplies), never required.
3. Pass every memo through a **closed-world rule verifier** (`fraudlab/explain/verifier.py`): each
   line must parse as a supported claim and match the packet at the precision it is written in;
   anything else is flagged. A flagged LLM draft falls back to the template memo.

## Alternatives
- **Free-form LLM memo**: fluent, but unbacked claims slip through and it needs a key and network.
- **RAG over case notes**: more context, but the claims are no longer checkable against model evidence.
- **Exact-string verification against the canonical template**: catches every planted claim but
  rejects any paraphrase: it flagged 99.5% of grounded memos (`results/lab/m6_memos.json`).

## Consequences
- Measured on frozen sets (committed before the verifier existed): 300/300 planted false claims
  caught, 0/1,000 grounded memos falsely flagged, ungrounded memos from the embellishing writer
  0.311 -> 0.000 after the verifier.
- Closed world means an LLM that phrases claims differently is flagged and falls back; widening the
  grammar is a code change with tests, not a prompt change.
- The interface mirrors AgentGuard's L3 verifier (`verify(...) -> verdict, findings[(rule, detail)],
  score`; optional `judge(...) -> (Verdict, score, rationale)` only after the rules pass), so X6 can
  reuse it.
