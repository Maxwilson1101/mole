#!/usr/bin/env bash
set -euo pipefail

RUN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(git -C "${RUN_DIR}" rev-parse --show-toplevel)"
ENV_FILE="${RUN_DIR}/.env"
DC=(docker compose -f "${ROOT_DIR}/docker-compose.yml" --env-file "${ROOT_DIR}/.env" --env-file "${ENV_FILE}")

ETH_RPC_URL="http://$("${DC[@]}" port eth-pos 8545)"
COSMOS_RPC_URL="http://$("${DC[@]}" port cosmos-pbft 26657)"
COSMOS_REST_URL="http://$("${DC[@]}" port cosmos-pbft 1317)"

cast_exec() {
  "${DC[@]}" exec -T eth-pos cast "$@"
}

hypd_exec() {
  "${DC[@]}" exec -T cosmos-pbft hypd "$@"
}

echo "[INFO] eth_rpc=${ETH_RPC_URL} cosmos_rpc=${COSMOS_RPC_URL} cosmos_rest=${COSMOS_REST_URL}"
echo "[INFO] eth block=$(cast_exec block-number --rpc-url http://127.0.0.1:8545)"
hypd_exec status --node http://127.0.0.1:26657 >/dev/null
echo "[PASS] Template scenario verified live chain connectivity."
