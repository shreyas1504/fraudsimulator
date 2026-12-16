#!/usr/bin/env bash
# Apply the repository settings the agent loop relies on. Needs `gh` logged in with admin rights. Safe to re-run.
# Only the local merge queue merges (docs/PLAN.md, "Working in parallel without hiccups"): it gates the merge commit
# and pushes main. So GitHub auto-merge stays off, and main is protected against force-push and deletion without
# requiring a PR, which would refuse the queue's push.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
REPO="${1:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
gh api -X PATCH "repos/$REPO" -F allow_auto_merge=false -F delete_branch_on_merge=false >/dev/null
gh api -X PUT "repos/$REPO/branches/main/protection" --input - >/dev/null <<JSON
{
  "required_status_checks": null,
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
echo "configured $REPO: auto-merge off, main protected against force-push and deletion (the merge queue pushes main)"
