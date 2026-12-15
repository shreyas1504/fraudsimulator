# Proposed PLAN.md section: "Working in parallel without hiccups" (draft by claude-b for cursor, REQ-13)

Insert after "### The loop every worker runs" in docs/PLAN.md. Written from what went wrong on 2026-12-14:
GitHub PR checks were red for a stale remote, shared files conflicted between parallel merges, a script
rewrote finished branches, gate specs measured the wrong files, request numbers collided, and one benchmark
put a timing-dependent count into the determinism hash.

### Working in parallel without hiccups

**Definition of "ready to merge" (all must hold at the moment of `agent_done`):**
1. The branch is current: `main` is an ancestor of the branch tip (rebase or merge main in first).
2. `make gate TASK=<id>` passed on that exact tip (the gate record's SHA is the tip, or only bookkeeping
   files changed after it).
3. Nothing outside the worker's paths changed relative to `main` (`check_ownership --base main`).
4. Results files were produced at a clean commit (provenance `git_dirty: false`).
`agent_done` refuses if 1 or 2 fails (tooling change below).

**One source of truth for `main`.** Every local merge-queue merge is pushed to GitHub right away
(`merge_queue.py` runs `git push origin main` after each merge once D-7 is done). Until then, GitHub PR
checks are informational only and nobody acts on them; the local queue's verdict is the check.

**Shared files are append-only and conflict-free by construction.**
- Registries such as `LAB_REPRODUCE` get one line per entry (`LAB_REPRODUCE += experiments/<x>.py`), or one
  include file per task (`mk/lab.d/<task>.mk`), never a shared wrapped line.
- Request and decision IDs carry the worker: `REQ-B-12`, `REQ-A-10`, `D-CUR-11`, so two workers never pick
  the same number.
- `.agents/status/<task>.json` is written only by the agent scripts; on a conflict the branch's own copy wins
  (the scripts do this automatically instead of stopping).

**Branches are never rewritten after they are pushed.** Push a task branch once, after its final gate. To
bring a pushed branch up to date, merge `main` into it. The ownership hook must allow that merge: in a merge
commit it checks only files that differ from the merged-in `main` (`git diff --cached --name-only
MERGE_HEAD`), not everything main brings in. `agent_sync` never rebases a branch that exists on the remote.

**Gate specs are checked when written.** A card's `coverage.paths` must name the task's own modules and is
validated by `build_board.py` (the path exists after the task, and single files are converted to modules
correctly). Any change to a gate spec or gate script notifies the owners of affected tasks in their handoff.

**Determinism covers only what the seed fixes.** Any number that depends on wall-clock time (latencies,
throughputs, and counts taken inside a time window) is a volatile timing metric. Every benchmark task has a
test that changes all timing metrics and asserts the results hash is unchanged.

**Pre-PR checklist (every worker, every task):**
`git fetch && git rebase origin/main` (unpushed branch) or `git merge main` (pushed branch) ->
`rm -rf .ruff_cache` -> `make gate TASK=<id>` -> results regenerated at a clean commit ->
`check_ownership --base main` -> push once -> PR -> `agent_done`.

**Tooling changes (cursor):** `agent_done` checks currency and gate SHA; `merge_queue.py` pushes main after
each merge; ownership hook handles merge commits as above; `agent_sync` skips remote branches; worker-prefixed
request IDs in `.agents/requests.md`'s template; `build_board.py` validates coverage paths; status-file
conflicts auto-resolved by the scripts.
