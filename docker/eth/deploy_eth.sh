#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../../scripts/lib.sh
source "${SCRIPT_DIR}/../../scripts/lib.sh"

require_cmd docker jq python3
load_dotenv

RUN_ID=""
RUN_DIR="${RUN_DIR:-}"
PROJECT_NAME="${PROJECT_NAME:-}"
INTERNAL_RPC_URL="http://eth-pos:8545"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --run-id)
      [[ $# -ge 2 ]] || die "Usage: $0 [--run-id <id> | --run-dir <path>]"
      RUN_ID="$2"
      shift 2
      ;;
    --run-dir)
      [[ $# -ge 2 ]] || die "Usage: $0 [--run-id <id> | --run-dir <path>]"
      RUN_DIR="$2"
      shift 2
      ;;
    *)
      die "Unknown argument: $1"
      ;;
  esac
done

RUN_DIR="$(resolve_run_dir_from_args "${RUN_ID}" "${RUN_DIR}")"
load_run_context "${RUN_DIR}"

mkdir -p \
  "${RUN_DIR}/artifacts/addresses" \
  "${RUN_DIR}/work/foundry-out" \
  "${RUN_DIR}/work/foundry-cache" \
  "${RUN_DIR}/work/foundry-broadcast" \
  "${MOLE_ROOT_DIR}/vendor/.svm-cache"

echo "[INFO] Deploying Hyperlane core contracts to eth-pos (${INTERNAL_RPC_URL}, project=${PROJECT_NAME})..."
dc --profile tools run --rm --entrypoint forge foundry \
  script script/DeployHyperlane.s.sol:DeployHyperlane \
  --rpc-url "${INTERNAL_RPC_URL}" \
  --broadcast \
  -vv

if [[ ! -f "${RUN_DIR}/artifacts/addresses/eth.json" ]]; then
  die "Expected ${RUN_DIR}/artifacts/addresses/eth.json was not written."
fi

echo "[INFO] Running mandatory on-chain wiring & ISM cryptographic smoke test (DeploySmoke)..."
dc --profile tools run --rm --entrypoint forge foundry \
  script script/DeploySmoke.s.sol:DeploySmoke \
  --rpc-url "${INTERNAL_RPC_URL}" \
  -vv

echo "[OK] eth-pos deployment and smoke test succeeded."
