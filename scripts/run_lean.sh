#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./lib.sh
source "${SCRIPT_DIR}/lib.sh"

RUN_ID=""
RUN_DIR=""
ENTRY_MODULE="RunSpec"
DRAFT_REF=""
NO_WITNESS_CHECK=0
JSON_OUTPUT=0

usage() {
  cat >&2 <<'EOF'
Usage: scripts/run_lean.sh --run-id <id> [options]

Required:
  --run-id <id>           Unique run identifier (writes to research/runs/<id>/ by default)

Options:
  --run-dir <path>        Override run directory path
  --entry <ModuleName>    Entry Lean module under artifacts/spec/ (default: RunSpec)
  --draft-ref <path>      Optional related draft path recorded in meta.json
  --no-witness-check      Disable mandatory witness_* / *non_vacuous* check in checkmole
  --json                  Print final JSON summary to stdout

Exit codes:
  0  ACCEPTED (compiled, kernel-replayed, allowlist axioms only, witness valid)
  1  REJECTED (compile error, sorry, disallowed axiom, slop/missing witness, bad source_map)
  3  INFRA_FAULT (missing Mathlib cache, bad config, missing entry file, internal fault)
EOF
  exit 3
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --run-id)
      [[ $# -ge 2 ]] || usage
      RUN_ID="$2"
      shift 2
      ;;
    --run-dir)
      [[ $# -ge 2 ]] || usage
      RUN_DIR="$2"
      shift 2
      ;;
    --entry)
      [[ $# -ge 2 ]] || usage
      ENTRY_MODULE="$2"
      shift 2
      ;;
    --draft-ref)
      [[ $# -ge 2 ]] || usage
      DRAFT_REF="$2"
      shift 2
      ;;
    --no-witness-check)
      NO_WITNESS_CHECK=1
      shift
      ;;
    --json)
      JSON_OUTPUT=1
      shift
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "[INFRA_FAULT] Unknown argument: $1" >&2
      usage
      ;;
  esac
done

[[ -n "${RUN_ID}" ]] || usage

for cmd in python3 elan lake shasum; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "[INFRA_FAULT] Required command not found: ${cmd}" >&2
    exit 3
  fi
done

RUNNER_ARGS=(
  --repo-root "${MOLE_ROOT_DIR}"
  --run-id "${RUN_ID}"
  --entry "${ENTRY_MODULE}"
)
if [[ -n "${RUN_DIR}" ]]; then
  RUNNER_ARGS+=(--run-dir "${RUN_DIR}")
fi
if [[ -n "${DRAFT_REF}" ]]; then
  RUNNER_ARGS+=(--draft-ref "${DRAFT_REF}")
fi
if [[ "${NO_WITNESS_CHECK}" -eq 1 ]]; then
  RUNNER_ARGS+=(--no-witness-check)
fi
if [[ "${JSON_OUTPUT}" -eq 1 ]]; then
  RUNNER_ARGS+=(--json)
fi

exec python3 -I "${SCRIPT_DIR}/lean_runner.py" "${RUNNER_ARGS[@]}"
