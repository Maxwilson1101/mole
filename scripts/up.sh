#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./lib.sh
source "${SCRIPT_DIR}/lib.sh"

require_cmd docker jq curl python3 git
load_dotenv

RUN_ID=""
RUN_DIR=""
PROJECT_NAME=""
DRAFT_REF=""
ETH_REORG_PERIOD="0"
COSMOS_REORG_PERIOD="1"
ETH_ONLY=0
SKIP_AGENTS=0
JSON_OUTPUT=0

usage() {
  cat >&2 <<'EOF'
Usage: scripts/up.sh --run-id <id> [options]

Required:
  --run-id <id>                 Unique run identifier (writes to research/runs/<id>/ by default)

Options:
  --run-dir <path>              Override output run directory path
  --project <name>              Override Docker Compose project name (default: mole-<run-id>)
  --draft-ref <path>            Optional related draft path recorded in meta.json
  --eth-reorg-period <val>      Integer blocks or 'finalized'/'safe' (default: 0)
  --cosmos-reorg-period <int>   Cosmos reorgPeriod blocks (default: 1)
  --eth-only                    Start only eth-pos (Anvil) without Cosmos or Hyperlane agents
  --skip-agents                 Start both chains and deploy contracts, but do not start agents
  --json                        Emit machine-readable JSON summary on stdout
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
    --draft-ref)
      [[ $# -ge 2 ]] || usage
      DRAFT_REF="$2"
      shift 2
      ;;
    --eth-reorg-period)
      [[ $# -ge 2 ]] || usage
      ETH_REORG_PERIOD="$2"
      shift 2
      ;;
    --cosmos-reorg-period)
      [[ $# -ge 2 ]] || usage
      COSMOS_REORG_PERIOD="$2"
      shift 2
      ;;
    --eth-only)
      ETH_ONLY=1
      shift
      ;;
    --skip-agents)
      SKIP_AGENTS=1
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
      usage
      ;;
  esac
done

[[ -n "${RUN_ID}" ]] || {
  echo "[ERROR] --run-id is required." >&2
  usage
}

RUN_DIR="$(resolve_run_dir_from_args "${RUN_ID}" "${RUN_DIR}")"
if [[ -z "${PROJECT_NAME}" ]]; then
  PROJECT_NAME="$(sanitize_project_name "${RUN_ID}")"
fi
export RUN_ID RUN_DIR PROJECT_NAME

STARTED_AT="$(now_utc_iso)"
START_EPOCH="$(date +%s)"
GIT_SHA="$(git_head_sha)"
META_FILE="${RUN_DIR}/meta.json"
ENDPOINTS_FILE="${RUN_DIR}/artifacts/endpoints.json"

log() {
  if [[ "${JSON_OUTPUT}" -eq 1 ]]; then
    echo "$*" >&2
  else
    echo "$*"
  fi
}

log "[STEP 1/7] Checking Docker daemon..."
if ! docker info >/dev/null 2>&1; then
  die "Docker daemon is not running. Please start OrbStack/Docker and retry."
fi

log "[STEP 2/7] Syncing top-level vendor git submodules..."
git -C "${MOLE_ROOT_DIR}" submodule update --init >&2

log "[STEP 3/7] Preparing isolated run directory (${RUN_DIR}, project=${PROJECT_NAME})..."
dc --profile agents --profile tools down --remove-orphans --volumes >/dev/null 2>&1 || true
rm -rf "${RUN_DIR}/artifacts/addresses" "${RUN_DIR}/artifacts/configs" "${RUN_DIR}/artifacts/signatures" "${RUN_DIR}/work"
mkdir -p \
  "${RUN_DIR}/artifacts/addresses" \
  "${RUN_DIR}/artifacts/configs" \
  "${RUN_DIR}/artifacts/signatures" \
  "${RUN_DIR}/artifacts/logs" \
  "${RUN_DIR}/work/db" \
  "${RUN_DIR}/work/foundry-out" \
  "${RUN_DIR}/work/foundry-cache" \
  "${RUN_DIR}/work/foundry-broadcast"

jq -n \
  --arg schema_version "1.0" \
  --arg run_id "${RUN_ID}" \
  --arg tool_kind "docker_testbed" \
  --arg draft_ref "${DRAFT_REF}" \
  --arg project_name "${PROJECT_NAME}" \
  --arg git_sha "${GIT_SHA}" \
  --arg eth_reorg "${ETH_REORG_PERIOD}" \
  --arg cosmos_reorg "${COSMOS_REORG_PERIOD}" \
  --argjson eth_only "$( [[ "${ETH_ONLY}" -eq 1 ]] && echo true || echo false )" \
  --argjson skip_agents "$( [[ "${SKIP_AGENTS}" -eq 1 ]] && echo true || echo false )" \
  --arg started_at "${STARTED_AT}" \
  '{
    schema_version: $schema_version,
    run_id: $run_id,
    tool_kind: $tool_kind,
    draft_ref: (if $draft_ref == "" then null else $draft_ref end),
    project_name: $project_name,
    git_sha: $git_sha,
    params: {
      eth_reorg_period: $eth_reorg,
      cosmos_reorg_period: $cosmos_reorg,
      eth_only: $eth_only,
      skip_agents: $skip_agents
    },
    started_at: $started_at,
    finished_at: null,
    duration_sec: null,
    status: "starting",
    exit_code: null
  }' > "${META_FILE}.tmp"
mv -f "${META_FILE}.tmp" "${META_FILE}"

if [[ "${ETH_ONLY}" -eq 1 ]]; then
  log "[STEP 4/7] Starting eth-pos only (project=${PROJECT_NAME})..."
  dc up -d --wait eth-pos >&2
  ETH_PORT="$(dc_host_port eth-pos 8545)"
  ETH_RPC_URL="http://127.0.0.1:${ETH_PORT}"
  jq -n \
    --arg project "${PROJECT_NAME}" \
    --arg ethRpc "${ETH_RPC_URL}" \
    '{projectName: $project, ethRpc: $ethRpc}' > "${ENDPOINTS_FILE}.tmp"
  mv -f "${ENDPOINTS_FILE}.tmp" "${ENDPOINTS_FILE}"

  set_meta_status "${META_FILE}" "running"
  log "[PASS] eth-pos is up at ${ETH_RPC_URL} (run_dir=${RUN_DIR})."
  if [[ "${JSON_OUTPUT}" -eq 1 ]]; then
    jq -n \
      --arg run_id "${RUN_ID}" \
      --arg run_dir "${RUN_DIR}" \
      --arg project_name "${PROJECT_NAME}" \
      --arg eth_rpc "${ETH_RPC_URL}" \
      --arg status "running" \
      '{run_id: $run_id, run_dir: $run_dir, project_name: $project_name, eth_rpc: $eth_rpc, status: $status}'
  fi
  exit 0
fi

log "[STEP 4/7] Starting eth-pos (Anvil PoS) and cosmos-pbft (CometBFT hypd)..."
dc up -d --wait eth-pos cosmos-pbft >&2

ETH_PORT="$(dc_host_port eth-pos 8545)"
COSMOS_RPC_PORT="$(dc_host_port cosmos-pbft 26657)"
COSMOS_REST_PORT="$(dc_host_port cosmos-pbft 1317)"
COSMOS_GRPC_PORT="$(dc_host_port cosmos-pbft 9090)"

ETH_RPC_URL="http://127.0.0.1:${ETH_PORT}"
COSMOS_RPC_URL="http://127.0.0.1:${COSMOS_RPC_PORT}"
COSMOS_REST_URL="http://127.0.0.1:${COSMOS_REST_PORT}"
COSMOS_GRPC_URL="127.0.0.1:${COSMOS_GRPC_PORT}"
export ETH_RPC_URL COSMOS_RPC_URL COSMOS_REST_URL COSMOS_GRPC_URL

jq -n \
  --arg project "${PROJECT_NAME}" \
  --arg ethRpc "${ETH_RPC_URL}" \
  --arg cosmosRpc "${COSMOS_RPC_URL}" \
  --arg cosmosRest "${COSMOS_REST_URL}" \
  --arg cosmosGrpc "${COSMOS_GRPC_URL}" \
  '{
    projectName: $project,
    ethRpc: $ethRpc,
    cosmosRpc: $cosmosRpc,
    cosmosRest: $cosmosRest,
    cosmosGrpc: $cosmosGrpc
  }' > "${ENDPOINTS_FILE}.tmp"
mv -f "${ENDPOINTS_FILE}.tmp" "${ENDPOINTS_FILE}"

log "[STEP 5/7] Deploying Ethereum Hyperlane contracts + running Foundry wiring smoke test..."
bash "${MOLE_ROOT_DIR}/docker/eth/deploy_eth.sh" --run-dir "${RUN_DIR}" >&2

log "[STEP 6/7] Enrolling Ethereum TestWarpBridge router on Cosmos x/warp..."
bash "${MOLE_ROOT_DIR}/docker/cosmos/enroll_eth_router.sh" --run-dir "${RUN_DIR}" >&2

log "[STEP 7/7] Generating agent configs (eth.reorgPeriod=${ETH_REORG_PERIOD}, cosmos.reorgPeriod=${COSMOS_REORG_PERIOD})..."
python3 "${MOLE_ROOT_DIR}/scripts/gen_agent_config.py" \
  --run-dir "${RUN_DIR}" \
  --eth-reorg-period "${ETH_REORG_PERIOD}" \
  --cosmos-reorg-period "${COSMOS_REORG_PERIOD}" >&2

if [[ "${SKIP_AGENTS}" -eq 0 ]]; then
  dc --profile agents up -d >&2

  log "[INFO] Verifying all 9 containers stay running..."
  STABLE=0
  for ((attempt = 1; attempt <= 6; attempt++)); do
    EXITED="$(dc --profile agents ps --status exited -q)"
    if [[ -n "${EXITED}" ]]; then
      echo "[ERROR] One or more containers exited unexpectedly:" >&2
      dc --profile agents ps --status exited >&2
      save_compose_logs "${RUN_DIR}"
      set_meta_status "${META_FILE}" "failed" 1
      exit 1
    fi
    RUNNING_COUNT="$(dc --profile agents ps --status running -q | wc -l | tr -d ' ')"
    if [[ "${attempt}" -ge 3 && "${RUNNING_COUNT}" -eq 9 ]]; then
      STABLE=1
      break
    fi
    sleep 2
  done

  if [[ "${STABLE}" -ne 1 ]]; then
    echo "[ERROR] Expected 9 running containers, got:" >&2
    dc --profile agents ps >&2
    save_compose_logs "${RUN_DIR}"
    set_meta_status "${META_FILE}" "failed" 1
    exit 1
  fi
fi

ELAPSED="$(( $(date +%s) - START_EPOCH ))"
set_meta_status "${META_FILE}" "running" "null" "${ELAPSED}"

if [[ "${JSON_OUTPUT}" -eq 1 ]]; then
  jq -n \
    --arg run_id "${RUN_ID}" \
    --arg run_dir "${RUN_DIR}" \
    --arg project_name "${PROJECT_NAME}" \
    --arg eth_rpc "${ETH_RPC_URL}" \
    --arg cosmos_rpc "${COSMOS_RPC_URL}" \
    --arg cosmos_rest "${COSMOS_REST_URL}" \
    --arg cosmos_grpc "${COSMOS_GRPC_URL}" \
    --argjson startup_sec "${ELAPSED}" \
    --arg status "running" \
    '{
      run_id: $run_id,
      run_dir: $run_dir,
      project_name: $project_name,
      endpoints: {
        ethRpc: $eth_rpc,
        cosmosRpc: $cosmos_rpc,
        cosmosRest: $cosmos_rest,
        cosmosGrpc: $cosmos_grpc
      },
      startup_sec: $startup_sec,
      status: $status
    }'
else
  dc --profile agents ps
  echo "[PASS] Testbed is up (project=${PROJECT_NAME}, run_dir=${RUN_DIR}, eth=${ETH_RPC_URL}, cosmos_rest=${COSMOS_REST_URL})."
fi
