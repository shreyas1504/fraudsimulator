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
