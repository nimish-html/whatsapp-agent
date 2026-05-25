#!/usr/bin/env bash
# Run AFTER creating an empty GitHub repo at github.com/nimish-html/hermes-kapso-fly
set -euo pipefail

ORG="${1:-nimish-html}"
REPO="${2:-hermes-kapso-fly}"
REMOTE="git@github.com:${ORG}/${REPO}.git"

if ! git rev-parse --verify hermes-kapso-fly-export >/dev/null 2>&1; then
  echo "Missing branch hermes-kapso-fly-export. Fetch from hermes-agent first:" >&2
  echo "  git fetch origin hermes-kapso-fly-export" >&2
  exit 1
fi

echo "Pushing hermes-kapso-fly-export → ${REMOTE} main"
git push "${REMOTE}" hermes-kapso-fly-export:main

echo ""
echo "Next: GitHub → ${ORG}/${REPO} → Settings → Template repository"
echo "Then close hermes-agent PR #1 without merging."
