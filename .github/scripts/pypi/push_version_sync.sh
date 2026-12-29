#!/usr/bin/env bash

# Push the current HEAD to a branch. When the remote branch moved, fetch it,
# rebase the local commit onto that tip, and push again. Never force-push.
#
# Usage:
#   push_version_sync.sh <remote> <branch> [max_attempts]

set -euo pipefail

remote="${1:?remote required}"
branch="${2:?branch required}"
max_attempts="${3:-3}"

if ! [[ "${max_attempts}" =~ ^[1-9][0-9]*$ ]]; then
  echo "ERROR: max_attempts must be a positive integer." >&2
  exit 2
fi

fetch_branch() {
  local shallow
  shallow="$(git rev-parse --is-shallow-repository)"
  if [[ "${shallow}" == "true" ]]; then
    git fetch --deepen=50 "${remote}" "${branch}"
  else
    git fetch "${remote}" "${branch}"
  fi
}

reject_pattern='(fetch first|non-fast-forward|\[rejected\])'
attempt=1

while true; do
  set +e
  output="$(git push "${remote}" "HEAD:${branch}" 2>&1)"
  exit_code=$?
  set -e
  printf '%s\n' "${output}"

  if [[ "${exit_code}" -eq 0 ]]; then
    exit 0
  fi

  if [[ "${attempt}" -ge "${max_attempts}" ]] || ! printf '%s\n' "${output}" | grep -Eq "${reject_pattern}"; then
    if printf '%s\n' "${output}" | grep -Eq "${reject_pattern}"; then
      echo "ERROR: ${remote}/${branch} moved and the version sync was not pushed after ${max_attempts} attempts." >&2
    fi
    exit "${exit_code}"
  fi

  echo "Remote ${branch} moved. Rebase onto ${remote}/${branch} and retry (${attempt}/${max_attempts})."
  fetch_branch
  if ! git rebase "${remote}/${branch}"; then
    git rebase --abort || true
    echo "ERROR: version sync commit conflicts with ${remote}/${branch}." >&2
    exit 1
  fi
  attempt=$((attempt + 1))
done
