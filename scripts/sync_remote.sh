#!/usr/bin/env bash
# Publish local main to GitHub once your token can push workflow files. Run this by hand (it uses YOUR credentials).
#   gh auth refresh -h github.com -s workflow     # one-time, opens a browser
#   scripts/sync_remote.sh                        # pushes main + tags, then applies repo settings
# Never force-pushes. After this the merge queue pushes main after every merge, so GitHub checks become meaningful.
# The merge queue stays the only thing that merges.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
git fetch origin main
if ! git merge-base --is-ancestor origin/main main; then
  echo "origin/main has commits that local main lacks; merge or rebase them first (no force push)." >&2
  exit 1
fi
git push origin main
git push origin --tags
scripts/setup_github.sh
