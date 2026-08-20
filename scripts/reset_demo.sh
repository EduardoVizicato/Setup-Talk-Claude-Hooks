#!/bin/bash
# Returns the repo to the pre-demo state. Run this between rehearsals.
# Checks out master, deletes local feature branches, closes open PRs
# authored by the current user, clears .claude/work and .claude/logs.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== git status before reset =="
git status --porcelain

if [ -n "$(git status --porcelain)" ]; then
  echo "Working tree is not clean. Commit or stash before resetting." >&2
  exit 1
fi

echo "== checking out master =="
git checkout master
git pull --ff-only origin master 2>&1 || echo "  (pull skipped — offline or no upstream)"

echo "== deleting local feature branches =="
for b in $(git branch --list 'feature/*' 'fix/*' 'chore/*' 'bench/*' | tr -d ' *'); do
  echo "  deleting $b"
  git branch -D "$b"
done

echo "== closing open PRs from feature branches =="
gh pr list --state open --json number,headRefName \
  --jq '.[] | select(.headRefName | test("^(feature|fix|chore)/")) | .number' 2>/dev/null | \
while read -r n; do
  echo "  closing PR #$n"
  gh pr close "$n" --delete-branch 2>&1 || true
done

echo "== clearing .claude/work and .claude/logs =="
rm -rf .claude/work .claude/logs .claude/.dod-attempts .claude/.format-markers

echo "== done. repo is at pre-demo state on master. =="
