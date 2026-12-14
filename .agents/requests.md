# Cross-owner requests

Append-only. A worker who needs a dependency, a contract change, a gate change or a file outside
its ownership appends an entry and moves on to another task. The integrator (cursor) applies
requests each run and marks them `done`/`rejected` with a commit reference.

Entry format:

```
## REQ-<n> <short title>   (from: <worker>, task: <task-id>, status: open)
- need: <exact change, e.g. add `foo>=1.2` to extras `lab`>
- why: <what breaks without it>
- blocking: <task ids, or "nothing, FYI">
```

(no open requests)

## REQ-1 Gate and pre-commit ruff should run with --no-cache   (from: claude-b, task: m1-leaky-vs-honest, status: open)
- what: in `scripts/run_gate.py` (ruff-check / ruff-format steps) and the pre-commit ruff hook, pass `--no-cache`
  (or point `--cache-dir` at a fresh temp dir).
- why: ruff's isort first-party detection depends on which module paths exist on disk, which is not part of its
  cache key. Tests written before their package existed were cached as "third-party import, sorted OK", so the local
  gate passed while the merge queue's clean worktree failed with I001 (m1, m2; x1-agent-sim's queue rejection looks
  like the same pattern). Costs agents a queue round-trip; no false greens reach main because the queue re-runs clean.
- blocking: nothing, FYI (m1 and m2 are fixed and re-gated).
