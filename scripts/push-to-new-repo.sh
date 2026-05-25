#!/usr/bin/env bash
# Push template export branch to the public whatsapp-agent repo.
set -euo pipefail

ORG="${1:-nimish-html}"
REPO="${2:-whatsapp-agent}"
REMOTE="git@github.com:${ORG}/${REPO}.git"
BRANCH="${3:-hermes-kapso-fly-export}"

if ! git rev-parse --verify "${BRANCH}" >/dev/null 2>&1; then
  echo "Missing branch ${BRANCH}. Fetch from hermes-agent first:" >&2
  echo "  git fetch origin hermes-kapso-fly-export" >&2
  exit 1
fi

echo "Pushing ${BRANCH} → ${REMOTE} main"
git push "${REMOTE}" "${BRANCH}:main"

echo ""
echo "Done: https://github.com/${ORG}/${REPO}"
echo "Next: Settings → Template repository"
