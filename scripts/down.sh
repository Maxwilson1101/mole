#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./lib.sh
source "${SCRIPT_DIR}/lib.sh"

require_cmd docker jq python3
load_dotenv

RUN_ID=""
RUN_DIR=""
PROJECT_NAME=""
SAVE_LOGS=1

usage() {
  cat >&2 <<'EOF'
Usage: scripts/down.sh (--run-id <id> | --run-dir <path> | --project <name>) [--no-save-logs]
EOF
  exit 1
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
    --project)
      [[ $# -ge 2 ]] || usage
      PROJECT_NAME="$2"
      shift 2
      ;;
    --no-save-logs)
      SAVE_LOGS=0
      shift
      ;;
    -h|--help)
      usage
      ;;
    *)
      usage
      ;;
  esac
done

if [[ -n "${RUN_DIR}" || -n "${RUN_ID}" ]]; then
  RUN_DIR="$(resolve_run_dir_from_args "${RUN_ID}" "${RUN_DIR}")"
  load_run_context "${RUN_DIR}"
fi

if [[ -z "${PROJECT_NAME}" && -n "${RUN_ID}" ]]; then
  PROJECT_NAME="$(sanitize_project_name "${RUN_ID}")"
fi

[[ -n "${PROJECT_NAME}" ]] || usage

if [[ -z "${RUN_DIR}" ]]; then
  RUN_DIR="/tmp/mole-down"
fi
export RUN_DIR PROJECT_NAME

if [[ "${SAVE_LOGS}" -eq 1 && -d "${RUN_DIR}/artifacts" ]]; then
  echo "[INFO] Exporting container logs to ${RUN_DIR}/artifacts/logs/..."
  save_compose_logs "${RUN_DIR}"
fi

echo "[INFO] Stopping and removing containers and networks for project ${PROJECT_NAME}..."
dc --profile agents --profile tools down --remove-orphans --volumes

if [[ -f "${RUN_DIR}/artifacts/runtime.json" ]]; then
  FINISHED_AT="$(now_utc_iso)"
  mark_runtime_stopped "${RUN_DIR}/artifacts/runtime.json" "${FINISHED_AT}"
fi

echo "[OK] Testbed torn down cleanly (project=${PROJECT_NAME})."
