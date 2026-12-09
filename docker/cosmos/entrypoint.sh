#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="${HYPD_HOME:-/home/foundry/.hypd}"
CHAIN_ID="hyperlane-local"
COSMOS_DOMAIN="133717"
KEYS_FILE="/scripts/testbed_keys.json"
OUT_FILE="/runtime/addresses/cosmos.json"
LOG_FILE="/tmp/hypd.log"
TX_FLAGS=(
  --home "${HOME_DIR}"
  --chain-id "${CHAIN_ID}"
  --keyring-backend test
  --from alice
  --fees 100000uhyp
  --gas 400000
  -y
  -o json
)

mkdir -p /runtime/addresses
rm -f "${OUT_FILE}" "${OUT_FILE}.tmp"

# Always initialize a clean deterministic sample chain on container start
rm -rf "${HOME_DIR}"
hypd init-sample-chain --home "${HOME_DIR}"

# Expose gRPC and RPC to other Docker containers on the isolated project network
sed -i 's/address = "localhost:9090"/address = "0.0.0.0:9090"/g' "${HOME_DIR}/config/app.toml"
sed -i 's|tcp://127.0.0.1:26657|tcp://0.0.0.0:26657|g' "${HOME_DIR}/config/config.toml"

echo "[INFO] Starting hypd (CometBFT instant-finality chain)..."
: > "${LOG_FILE}"
hypd start --home "${HOME_DIR}" >> "${LOG_FILE}" 2>&1 &
HYPD_PID=$!
tail -n +1 -F "${LOG_FILE}" &
TAIL_PID=$!

cleanup() {
  trap - TERM INT
  if [[ -n "${HYPD_PID:-}" ]]; then
    kill -TERM "${HYPD_PID}" 2>/dev/null || true
    wait "${HYPD_PID}" 2>/dev/null || true
  fi
  if [[ -n "${TAIL_PID:-}" ]]; then
    kill -TERM "${TAIL_PID}" 2>/dev/null || true
    wait "${TAIL_PID}" 2>/dev/null || true
  fi
  exit 0
}
trap cleanup TERM INT

# Wait for CometBFT RPC to produce at least block height 2
REACHED_HEIGHT=0
for ((attempt = 1; attempt <= 60; attempt++)); do
  HEIGHT="$(curl -sf http://127.0.0.1:26657/status | jq -r '.result.sync_info.latest_block_height // "0"' 2>/dev/null || echo "0")"
  if [[ "${HEIGHT}" =~ ^[0-9]+$ ]] && [[ "${HEIGHT}" -ge 2 ]]; then
    echo "[OK] cosmos-pbft reached block height ${HEIGHT}"
    REACHED_HEIGHT=1
    break
  fi
  if ! kill -0 "${HYPD_PID}" 2>/dev/null; then
    echo "[ERROR] hypd exited prematurely:" >&2
    tail -n 100 "${LOG_FILE}" >&2 || true
    exit 1
  fi
  sleep 1
done

if [[ "${REACHED_HEIGHT}" -ne 1 ]]; then
  echo "[ERROR] Timed out waiting for cosmos-pbft to reach block height >= 2." >&2
  tail -n 100 "${LOG_FILE}" >&2 || true
  exit 1
fi

wait_tx() {
  local txhash="$1"
  local attempt
  for ((attempt = 1; attempt <= 30; attempt++)); do
    local res
    if res="$(curl -sf "http://127.0.0.1:1317/cosmos/tx/v1beta1/txs/${txhash}" 2>/dev/null)"; then
      local code
      code="$(echo "${res}" | jq -r '.tx_response.code // 0')"
      if [[ "${code}" != "0" ]]; then
        echo "[ERROR] Cosmos tx ${txhash} failed with code ${code}: $(echo "${res}" | jq -r '.tx_response.raw_log')" >&2
        exit 1
      fi
      echo "${res}"
      return 0
    fi
    sleep 1
  done
  echo "[ERROR] Timed out waiting for Cosmos tx ${txhash}" >&2
  exit 1
}

broadcast_and_wait() {
  local out
  out="$("$@")"
  local code
  code="$(echo "${out}" | jq -r '.code // 0')"
  if [[ "${code}" != "0" ]]; then
    echo "[ERROR] Broadcast failed: ${out}" >&2
    exit 1
  fi
  local txhash
  txhash="$(echo "${out}" | jq -r '.txhash')"
  wait_tx "${txhash}" > /dev/null
}

# Import and fund Cosmos Relayer and 3 Cosmos Validator tx accounts from testbed_keys.json
import_and_fund() {
  local name="$1"
  local hex_pk="$2"
  local clean_pk="${hex_pk#0x}"
  hypd keys import-hex "${name}" "${clean_pk}" --home "${HOME_DIR}" --keyring-backend test >/dev/null
  local addr
  addr="$(hypd keys show "${name}" -a --home "${HOME_DIR}" --keyring-backend test)"
  echo "[INFO] Funding Cosmos key ${name} (${addr})..." >&2
  broadcast_and_wait hypd tx bank send alice "${addr}" 5000000000uhyp "${TX_FLAGS[@]}"
  echo "${addr}"
}

ALICE_ADDR="$(hypd keys show alice -a --home "${HOME_DIR}" --keyring-backend test)"
BOB_ADDR="$(hypd keys show bob -a --home "${HOME_DIR}" --keyring-backend test)"

RELAYER_PK="$(jq -r '.cosmos.relayer.privateKey' "${KEYS_FILE}")"
VAL1_TX_PK="$(jq -r '.cosmos.validators_sorted[0].cosmosTxKey' "${KEYS_FILE}")"
VAL2_TX_PK="$(jq -r '.cosmos.validators_sorted[1].cosmosTxKey' "${KEYS_FILE}")"
VAL3_TX_PK="$(jq -r '.cosmos.validators_sorted[2].cosmosTxKey' "${KEYS_FILE}")"

RELAYER_ADDR="$(import_and_fund hl-relayer "${RELAYER_PK}")"
VAL1_TX_ADDR="$(import_and_fund hl-val-cosmos-1 "${VAL1_TX_PK}")"
VAL2_TX_ADDR="$(import_and_fund hl-val-cosmos-2 "${VAL2_TX_PK}")"
VAL3_TX_ADDR="$(import_and_fund hl-val-cosmos-3 "${VAL3_TX_PK}")"

# Ethereum validators sorted ascending lowercase (required by hyperlane-cosmos ValidateNewMultisig)
ETH_VALS_CSV="$(jq -r '[.eth.validators_sorted[].address | ascii_downcase] | join(",")' "${KEYS_FILE}")"
echo "[INFO] Creating 2-of-3 MerkleRootMultisig ISM on Cosmos for Ethereum validators: ${ETH_VALS_CSV}"
broadcast_and_wait hypd tx hyperlane ism create-merkle-root-multisig "${ETH_VALS_CSV}" 2 "${TX_FLAGS[@]}"

ISM_ID="$(curl -sf http://127.0.0.1:1317/hyperlane/v1/isms | jq -r '.isms[0].id')"
if [[ -z "${ISM_ID}" || "${ISM_ID}" == "null" ]]; then
  echo "[ERROR] Failed to query created Cosmos ISM ID" >&2
  exit 1
fi

echo "[INFO] Creating Cosmos Mailbox (domain=${COSMOS_DOMAIN}, defaultIsm=${ISM_ID})..."
broadcast_and_wait hypd tx hyperlane mailbox create "${ISM_ID}" "${COSMOS_DOMAIN}" "${TX_FLAGS[@]}"
MAILBOX_ID="$(curl -sf http://127.0.0.1:1317/hyperlane/v1/mailboxes | jq -r '.mailboxes[0].id')"

echo "[INFO] Creating Cosmos MerkleTreeHook and NoopHook..."
broadcast_and_wait hypd tx hyperlane hooks merkle create "${MAILBOX_ID}" "${TX_FLAGS[@]}"
MERKLE_HOOK_ID="$(curl -sf http://127.0.0.1:1317/hyperlane/v1/merkle_tree_hooks | jq -r '.merkle_tree_hooks[0].id')"

broadcast_and_wait hypd tx hyperlane hooks noop create "${TX_FLAGS[@]}"
NOOP_HOOK_ID="$(curl -sf http://127.0.0.1:1317/hyperlane/v1/noop_hooks | jq -r '.noop_hooks[0].id')"

broadcast_and_wait hypd tx hyperlane hooks igp create uhyp "${TX_FLAGS[@]}"
IGP_ID="$(curl -sf http://127.0.0.1:1317/hyperlane/v1/igps | jq -r '.igps[0].id')"

echo "[INFO] Binding requiredHook (MerkleTree) and defaultHook (Noop) to Cosmos Mailbox..."
broadcast_and_wait hypd tx hyperlane mailbox set "${MAILBOX_ID}" \
  --default-hook "${NOOP_HOOK_ID}" \
  --required-hook "${MERKLE_HOOK_ID}" \
  "${TX_FLAGS[@]}"

echo "[INFO] Creating x/warp Synthetic Token on Cosmos for bidirectional bridge testing..."
broadcast_and_wait hypd tx hyperlane-transfer create-synthetic-token "${MAILBOX_ID}" "${TX_FLAGS[@]}"
WARP_TOKEN_JSON="$(curl -sf http://127.0.0.1:1317/hyperlane/v1/tokens)"
WARP_TOKEN_ID="$(echo "${WARP_TOKEN_JSON}" | jq -r '.tokens[0].id')"
WARP_TOKEN_DENOM="$(echo "${WARP_TOKEN_JSON}" | jq -r '.tokens[0].origin_denom')"

# Cosmos-side REST wiring smoke test
echo "[INFO] Running Cosmos REST wiring smoke check..."
ISM_CHECK="$(curl -sf "http://127.0.0.1:1317/hyperlane/v1/isms/${ISM_ID}")"
CHECK_THRESHOLD="$(echo "${ISM_CHECK}" | jq -r '.ism.threshold')"
CHECK_VAL_COUNT="$(echo "${ISM_CHECK}" | jq -r '.ism.validators | length')"
if [[ "${CHECK_THRESHOLD}" != "2" || "${CHECK_VAL_COUNT}" != "3" ]]; then
  echo "[ERROR] Cosmos ISM smoke check failed: ${ISM_CHECK}" >&2
  exit 1
fi

MB_CHECK="$(curl -sf "http://127.0.0.1:1317/hyperlane/v1/mailboxes/${MAILBOX_ID}")"
CHECK_REQ_HOOK="$(echo "${MB_CHECK}" | jq -r '.mailbox.required_hook')"
if [[ "${CHECK_REQ_HOOK}" != "${MERKLE_HOOK_ID}" ]]; then
  echo "[ERROR] Cosmos Mailbox required_hook mismatch: ${MB_CHECK}" >&2
  exit 1
fi

INIT_HEIGHT="$(curl -sf http://127.0.0.1:26657/status | jq -r '.result.sync_info.latest_block_height')"

# Compute Bob's 32-byte left-padded raw address for Ethereum -> Cosmos WarpPayload
BOB_BYTES32="$(python3 -c '
import sys
CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
addr = sys.argv[1]
pos = addr.rfind("1")
data = [CHARSET.find(c) for c in addr[pos + 1:-6]]
acc, bits, out = 0, 0, []
for v in data:
    acc = (acc << 5) | v
    bits += 5
    while bits >= 8:
        bits -= 8
        out.append((acc >> bits) & 0xff)
raw = bytes(out)
assert len(raw) == 20, f"unexpected addr len {len(raw)}"
print("0x" + ("00" * 12) + raw.hex())
' "${BOB_ADDR}")"

jq -n \
  --arg chainId "${CHAIN_ID}" \
  --argjson domainId "${COSMOS_DOMAIN}" \
  --argjson initHeight "${INIT_HEIGHT}" \
  --arg ismId "${ISM_ID}" \
  --arg mailboxId "${MAILBOX_ID}" \
  --arg merkleTreeHook "${MERKLE_HOOK_ID}" \
  --arg noopHook "${NOOP_HOOK_ID}" \
  --arg igpId "${IGP_ID}" \
  --arg warpTokenId "${WARP_TOKEN_ID}" \
  --arg warpTokenDenom "${WARP_TOKEN_DENOM}" \
  --arg alice "${ALICE_ADDR}" \
  --arg bob "${BOB_ADDR}" \
  --arg bobBytes32 "${BOB_BYTES32}" \
  --arg relayer "${RELAYER_ADDR}" \
  --arg val1Tx "${VAL1_TX_ADDR}" \
  --arg val2Tx "${VAL2_TX_ADDR}" \
  --arg val3Tx "${VAL3_TX_ADDR}" \
  '{
    chainId: $chainId,
    domainId: $domainId,
    initHeight: $initHeight,
    interchainSecurityModule: $ismId,
    mailbox: $mailboxId,
    validatorAnnounce: $mailboxId,
    merkleTreeHook: $merkleTreeHook,
    noopHook: $noopHook,
    interchainGasPaymaster: $igpId,
    warpTokenId: $warpTokenId,
    warpTokenDenom: $warpTokenDenom,
    accounts: {
      alice: $alice,
      bob: $bob,
      bobBytes32: $bobBytes32,
      relayer: $relayer,
      validatorTx: [$val1Tx, $val2Tx, $val3Tx]
    }
  }' > "${OUT_FILE}.tmp"
mv -f "${OUT_FILE}.tmp" "${OUT_FILE}"

echo "[PASS] cosmos-pbft initialized and smoke-checked. Exported ${OUT_FILE}."
cat "${OUT_FILE}"

wait "${HYPD_PID}"
