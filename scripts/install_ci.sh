#!/usr/bin/env bash
# One-time, run by the repo owner: activate CI.
#
# GitHub refuses pushes that create .github/workflows/* unless the token has the `workflow` scope.
# The agents' token deliberately does not have it (least privilege: workers can never change CI),
# so the workflow ships as ci/ci.yml and you install it once:
#
#   gh auth refresh -h github.com -s workflow     # approve in the browser
#   scripts/install_ci.sh                         # opens a PR that moves ci/ci.yml into place
#   scripts/setup_github.sh                       # then require the checks (see that script)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
[ -f ci/ci.yml ] || { echo "ci/ci.yml not found (already installed?)"; exit 1; }
git fetch origin main --quiet
git switch -c ci/install-workflow origin/main
mkdir -p .github/workflows
git mv ci/ci.yml .github/workflows/ci.yml
git commit -m "ci: install GitHub Actions workflow"
git push -u origin ci/install-workflow
gh pr create --fill --base main --head ci/install-workflow
echo "Merge that PR, then run scripts/setup_github.sh to require the checks."
