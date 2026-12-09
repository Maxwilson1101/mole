#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../../scripts/lib.sh
source "${SCRIPT_DIR}/../../scripts/lib.sh"

require_cmd docker jq curl python3
load_dotenv

RUN_ID=""
RUN_DIR="${RUN_DIR:-}"
PROJECT_NAME="${PROJECT_NAME:-}"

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
[[ -n "${COSMOS_REST_URL:-}" ]] || die "COSMOS_REST_URL is not set (missing endpoints.json)."

ETH_JSON="${RUN_DIR}/artifacts/addresses/eth.json"
COSMOS_JSON="${RUN_DIR}/artifacts/addresses/cosmos.json"

ETH_DOMAIN="$(jq -r '.domainId' "${ETH_JSON}")"
ETH_BRIDGE="$(jq -r '.testWarpBridge' "${ETH_JSON}")"
WARP_TOKEN_ID="$(jq -r '.warpTokenId' "${COSMOS_JSON}")"

# Left-pad 20-byte Ethereum bridge address to 32-byte lowercase hex
ETH_BRIDGE_BYTES32="0x000000000000000000000000$(echo "${ETH_BRIDGE#0x}" | tr '[:upper:]' '[:lower:]')"

echo "[INFO] Enrolling Ethereum TestWarpBridge (${ETH_BRIDGE_BYTES32}) on Cosmos warp token ${WARP_TOKEN_ID}..."
TX_OUT="$(hypd_exec tx hyperlane-transfer enroll-remote-router \
  "${WARP_TOKEN_ID}" "${ETH_DOMAIN}" "${ETH_BRIDGE_BYTES32}" 100000 \
  --home /home/foundry/.hypd --chain-id hyperlane-local --keyring-backend test \
  --from alice --fees 100000uhyp --gas 400000 -y -o json)"

TX_HASH="$(echo "${TX_OUT}" | jq -r '.txhash')"
for ((attempt = 1; attempt <= 30; attempt++)); do
  if RES="$(curl -sf "${COSMOS_REST_URL}/cosmos/tx/v1beta1/txs/${TX_HASH}" 2>/dev/null)"; then
    CODE="$(echo "${RES}" | jq -r '.tx_response.code // 0')"
    if [[ "${CODE}" != "0" ]]; then
      die "Enroll router tx failed: $(echo "${RES}" | jq -r '.tx_response.raw_log')"
    fi
    echo "[OK] Enrolled Ethereum router on Cosmos (tx=${TX_HASH})."
    exit 0
  fi
  sleep 1
done

die "Timed out waiting for enroll-remote-router tx ${TX_HASH}"
