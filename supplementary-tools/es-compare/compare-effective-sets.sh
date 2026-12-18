#!/usr/bin/env bash
# Compare effective sets from two local EnvGene instance repositories.
set -euo pipefail

usage() {
  cat <<'EOF' >&2
Usage: compare-effective-sets.sh <first_instance_repo> <first_cluster> <first_environment> <second_instance_repo> <second_cluster> <second_environment> [compare_effective_sets.py options]

Builds the effective-set paths, persists exclusions in the second instance
repository, and writes tmp/effective-set-comparison.xlsx by default. If present,
comparison-deployment-postfixes.yaml in the second repository is applied.

Example:
  ./compare-effective-sets.sh \
    /path/to/instance-before cluster-a env-a \
    /path/to/instance-after cluster-b env-b

Extra options are passed to compare_effective_sets.py, for example:
  --output /tmp/comparison.xlsx
  --catalog-dir /path/to/helm-parameter-catalog
EOF
}

if [[ $# -eq 1 && ( "$1" == "-h" || "$1" == "--help" ) ]]; then
  usage
  exit 0
fi
if [[ $# -lt 6 ]]; then
  usage
  exit 1
fi

FIRST_INSTANCE_REPO="$(cd "$1" && pwd)"
FIRST_CLUSTER="$2"
FIRST_ENVIRONMENT="$3"
SECOND_INSTANCE_REPO="$(cd "$4" && pwd)"
SECOND_CLUSTER="$5"
SECOND_ENVIRONMENT="$6"
shift 6

FIRST_EFFECTIVE_SET="${FIRST_INSTANCE_REPO}/environments/${FIRST_CLUSTER}/${FIRST_ENVIRONMENT}/effective-set"
SECOND_EFFECTIVE_SET="${SECOND_INSTANCE_REPO}/environments/${SECOND_CLUSTER}/${SECOND_ENVIRONMENT}/effective-set"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
POSTFIX_MAPPING_FILE="${SECOND_INSTANCE_REPO}/comparison-deployment-postfixes.yaml"

if [[ ! -d "${FIRST_EFFECTIVE_SET}" || ! -d "${SECOND_EFFECTIVE_SET}" ]]; then
  echo "Both effective sets must exist:" >&2
  echo "  first:  ${FIRST_EFFECTIVE_SET}" >&2
  echo "  second: ${SECOND_EFFECTIVE_SET}" >&2
  exit 1
fi

ARGS=(
  "${FIRST_EFFECTIVE_SET}"
  "${SECOND_EFFECTIVE_SET}"
  --first-env "${FIRST_CLUSTER}/${FIRST_ENVIRONMENT}"
  --second-env "${SECOND_CLUSTER}/${SECOND_ENVIRONMENT}"
  --exclusions-file "${SECOND_INSTANCE_REPO}/comparison-exclusions.yaml"
)
if [[ -f "${POSTFIX_MAPPING_FILE}" ]]; then
  ARGS+=(--deployment-postfix-mapping-file "${POSTFIX_MAPPING_FILE}")
fi

exec "${PYTHON_BIN}" "${SCRIPT_DIR}/compare_effective_sets.py" \
  "${ARGS[@]}" \
  "$@"
