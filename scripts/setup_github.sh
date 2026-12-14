#!/usr/bin/env bash
# Apply the repository settings the agent loop relies on (auto-merge, branch cleanup, protection of main).
# Needs `gh` logged in with admin rights on the repo. Safe to re-run.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
REPO="${1:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
gh api -X PATCH "repos/$REPO" -f allow_auto_merge=true -f delete_branch_on_merge=true \
  -f allow_squash_merge=true -f allow_merge_commit=false -f allow_rebase_merge=false >/dev/null
# Require a PR and the CI jobs; forbid force-push and deletion. enforce_admins=false keeps you able to hotfix.
gh api -X PUT "repos/$REPO/branches/main/protection" --input - >/dev/null <<JSON
{
  "required_status_checks": {"strict": true, "contexts": ["lint-test", "doctor-reproduce", "ownership", "gate"]},
  "enforce_admins": false,
  "required_pull_request_reviews": {"required_approving_review_count": 0},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
echo "configured $REPO: auto-merge on, squash only, main protected (PR + checks: lint-test doctor-reproduce ownership gate)"
