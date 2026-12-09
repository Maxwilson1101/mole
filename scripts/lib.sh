# shellcheck shell=bash
# Shared helpers for Mole isolated Docker Compose runs and scenario scripts.

MOLE_ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

die() {
  echo "[ERROR] $*" >&2
  exit 1
}

require_cmd() {
  local cmd
  for cmd in "$@"; do
    command -v "${cmd}" >/dev/null 2>&1 || die "Required command not found: ${cmd}"
  done
}

# Load .env defaults without overriding variables already exported by the caller.
load_dotenv() {
  local env_file="${MOLE_ROOT_DIR}/.env"
  [[ -f "${env_file}" ]] || return 0
  local line key val
  while IFS= read -r line || [[ -n "${line}" ]]; do
    [[ -z "${line}" || "${line}" == \#* ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    if [[ -z "${!key+x}" ]]; then
      export "${key}=${val}"
    fi
  done < "${env_file}"
}

abs_path() {
  python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$1"
}

now_utc_iso() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

git_head_sha() {
  git -C "${MOLE_ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || echo "uncommitted"
}

sanitize_project_name() {
  local raw="$1"
  local cleaned
  cleaned="$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9_-]+/-/g; s/^-+//; s/-+$//')"
  [[ -n "${cleaned}" ]] || die "Invalid --run-id '${raw}': must contain alphanumeric characters."
  printf 'mole-%s\n' "${cleaned}"
}

resolve_run_dir_from_args() {
  local run_id="$1"
  local run_dir="$2"
  if [[ -n "${run_dir}" ]]; then
    abs_path "${run_dir}"
  elif [[ -n "${run_id}" ]]; then
    abs_path "${MOLE_ROOT_DIR}/research/runs/${run_id}"
  else
    die "Must provide --run-id <id> or --run-dir <path>."
  fi
}

dc() {
  [[ -n "${PROJECT_NAME:-}" ]] || die "PROJECT_NAME is not set."
  [[ -n "${RUN_DIR:-}" ]] || die "RUN_DIR is not set."
  RUN_DIR="${RUN_DIR}" docker compose -p "${PROJECT_NAME}" -f "${MOLE_ROOT_DIR}/docker-compose.yml" "$@"
}

dc_host_port() {
  local service="$1"
  local container_port="$2"
  local binding
  binding="$(dc port "${service}" "${container_port}" 2>/dev/null | head -n 1)"
  [[ -n "${binding}" ]] || die "Failed to resolve published host port for ${service}:${container_port} in project ${PROJECT_NAME}."
  printf '%s\n' "${binding##*:}"
}

cast_exec() {
  dc exec -T eth-pos cast "$@"
}

hypd_exec() {
  dc exec -T cosmos-pbft hypd "$@"
}

load_run_context() {
  local target_dir="$1"
  RUN_DIR="$(abs_path "${target_dir}")"
  local runtime_file="${RUN_DIR}/artifacts/runtime.json"
  local ep_file="${RUN_DIR}/artifacts/endpoints.json"

  if [[ -f "${runtime_file}" ]]; then
    RUN_ID="${RUN_ID:-$(jq -r '.run_id // empty' "${runtime_file}")}"
    PROJECT_NAME="${PROJECT_NAME:-$(jq -r '.project_name // empty' "${runtime_file}")}"
  fi

  if [[ -f "${ep_file}" ]]; then
    PROJECT_NAME="${PROJECT_NAME:-$(jq -r '.projectName // empty' "${ep_file}")}"
    ETH_RPC_URL="${ETH_RPC_URL:-$(jq -r '.ethRpc // empty' "${ep_file}")}"
    COSMOS_RPC_URL="${COSMOS_RPC_URL:-$(jq -r '.cosmosRpc // empty' "${ep_file}")}"
    COSMOS_REST_URL="${COSMOS_REST_URL:-$(jq -r '.cosmosRest // empty' "${ep_file}")}"
    COSMOS_GRPC_URL="${COSMOS_GRPC_URL:-$(jq -r '.cosmosGrpc // empty' "${ep_file}")}"
  fi

  RUN_ID="${RUN_ID:-$(basename "${RUN_DIR}")}"
  export RUN_DIR RUN_ID PROJECT_NAME ETH_RPC_URL COSMOS_RPC_URL COSMOS_REST_URL COSMOS_GRPC_URL
}

cosmos_balance() {
  local addr="$1"
  local denom="$2"
  [[ -n "${COSMOS_REST_URL:-}" ]] || die "COSMOS_REST_URL is not set."
  curl -sf "${COSMOS_REST_URL}/cosmos/bank/v1beta1/balances/${addr}" \
    | jq -r --arg d "${denom}" '(.balances[] | select(.denom == $d) | .amount) // "0"'
}

save_compose_logs() {
  local target_dir="$1"
  local log_dir="${target_dir}/artifacts/logs"
  mkdir -p "${log_dir}"
  local services svc
  services="$(dc ps -a --services 2>/dev/null || true)"
  [[ -n "${services}" ]] || return 0
  while IFS= read -r svc; do
    [[ -n "${svc}" ]] || continue
    dc logs --no-color "${svc}" > "${log_dir}/${svc}.log" 2>&1 || true
  done <<< "${services}"
}

set_runtime_status() {
  local runtime_file="$1"
  local status="$2"
  local exit_code="${3:-null}"
  local duration_sec="${4:-null}"
  local finished_at="${5:-}"
  [[ -f "${runtime_file}" ]] || return 0
  jq \
    --arg status "${status}" \
    --arg finished_at "${finished_at}" \
    --argjson exit_code "${exit_code}" \
    --argjson duration_sec "${duration_sec}" \
    '.status = $status
     | (if $exit_code != null then .exit_code = $exit_code else . end)
     | (if $duration_sec != null then .duration_sec = $duration_sec else . end)
     | (if $finished_at != "" then .finished_at = $finished_at else . end)' \
    "${runtime_file}" > "${runtime_file}.tmp"
  mv -f "${runtime_file}.tmp" "${runtime_file}"
}

mark_runtime_stopped() {
  local runtime_file="$1"
  local finished_at="$2"
  [[ -f "${runtime_file}" ]] || return 0
  jq \
    --arg finished_at "${finished_at}" \
    '.finished_at = (.finished_at // $finished_at)
     | if .status == "running" then .status = "stopped" else . end' \
    "${runtime_file}" > "${runtime_file}.tmp"
  mv -f "${runtime_file}.tmp" "${runtime_file}"
}
