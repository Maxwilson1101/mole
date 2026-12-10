#!/usr/bin/env python3
"""In-container Hyperlane bridge bootstrapper invoked by docker-compose init-bridge."""

from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

KEYS_FILE = Path("/config/testbed_keys.json")
RUNTIME_DIR = Path("/runtime")
COSMOS_RPC = "http://cosmos-pbft:26657"
COSMOS_REST = "http://cosmos-pbft:1317"
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def die(msg: str) -> None:
    print(f"[ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def parse_reorg_period(raw: str) -> int | str:
    lower = raw.strip().lower()
    if lower in ("finalized", "safe"):
        return lower
    return int(raw)


def base_chains(
    eth: dict, cosmos: dict, eth_reorg: int | str, cosmos_reorg: int | str
) -> dict:
    return {
        "ethpos": {
            "name": "ethpos",
            "displayName": "Ethereum PoS Local",
            "domainId": eth["domainId"],
            "chainId": eth["chainId"],
            "protocol": "ethereum",
            "isTestnet": True,
            "rpcUrls": [{"http": "http://eth-pos:8545"}],
            "rpcConsensusType": "fallback",
            "blocks": {
                "confirmations": 1,
                "estimateBlockTime": 1,
                "reorgPeriod": eth_reorg,
            },
            "index": {
                "from": int(eth.get("deployBlock", 0)),
                "chunk": 100,
                "interval": 1,
            },
            "nativeToken": {"name": "Ether", "symbol": "ETH", "decimals": 18},
            "mailbox": eth["mailbox"],
            "merkleTreeHook": eth["merkleTreeHook"],
            "validatorAnnounce": eth["validatorAnnounce"],
            "interchainSecurityModule": eth["domainRoutingIsm"],
            "interchainGasPaymaster": eth["protocolFee"],
        },
        "cosmospbft": {
            "name": "cosmospbft",
            "displayName": "Cosmos PBFT Local",
            "domainId": cosmos["domainId"],
            "chainId": cosmos["chainId"],
            "protocol": "cosmosnative",
            "isTestnet": True,
            "bech32Prefix": "hyp",
            "canonicalAsset": "uhyp",
            "contractAddressBytes": 32,
            "slip44": 118,
            "gasPrice": {"denom": "uhyp", "amount": "0.25"},
            "nativeToken": {
                "name": "HYP",
                "symbol": "HYP",
                "decimals": 6,
                "denom": "uhyp",
            },
            "rpcUrls": [{"http": COSMOS_RPC}],
            "grpcUrls": [{"http": "http://cosmos-pbft:9090"}],
            "restUrls": [{"http": COSMOS_REST}],
            "rpcConsensusType": "fallback",
            "blocks": {
                "confirmations": 1,
                "estimateBlockTime": 1,
                "reorgPeriod": cosmos_reorg,
            },
            "index": {"from": 1, "chunk": 10, "interval": 1},
            "mailbox": cosmos["mailbox"],
            "merkleTreeHook": cosmos["merkleTreeHook"],
            "validatorAnnounce": cosmos["validatorAnnounce"],
            "interchainSecurityModule": cosmos["interchainSecurityModule"],
            "interchainGasPaymaster": cosmos["interchainGasPaymaster"],
        },
    }


def enroll_eth_router_on_cosmos(eth: dict, cosmos: dict) -> None:
    client_home = Path("/tmp/hypd-client")
    shutil.rmtree(client_home, ignore_errors=True)
    subprocess.run(
        ["hypd", "init-sample-chain", "--home", str(client_home)],
        check=True,
        stdout=subprocess.DEVNULL,
    )

    eth_bridge = eth["testWarpBridge"].lower().removeprefix("0x")
    eth_bridge_bytes32 = f"0x{'0' * 24}{eth_bridge}"
    warp_token_id = cosmos["warpTokenId"]

    print(
        f"[INFO] Enrolling Ethereum TestWarpBridge ({eth_bridge_bytes32}) "
        f"on Cosmos warp token {warp_token_id}...",
        file=sys.stderr,
    )
    res = subprocess.run(
        [
            "hypd",
            "tx",
            "hyperlane-transfer",
            "enroll-remote-router",
            str(warp_token_id),
            str(eth["domainId"]),
            eth_bridge_bytes32,
            "100000",
            "--node",
            COSMOS_RPC,
            "--home",
            str(client_home),
            "--chain-id",
            "hyperlane-local",
            "--keyring-backend",
            "test",
            "--from",
            "alice",
            "--fees",
            "100000uhyp",
            "--gas",
            "400000",
            "-y",
            "-o",
            "json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    tx_hash = json.loads(res.stdout)["txhash"]
    url = f"{COSMOS_REST}/cosmos/tx/v1beta1/txs/{tx_hash}"
    for _ in range(30):
        try:
            with LOCAL_OPENER.open(url, timeout=3) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            tx_resp = body.get("tx_response", {})
            code = int(tx_resp.get("code", 0))
            if code != 0:
                die(f"Enroll router tx failed: {tx_resp.get('raw_log', '')}")
            print(
                f"[OK] Enrolled Ethereum router on Cosmos (tx={tx_hash}).",
                file=sys.stderr,
            )
            return
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(1)
    die(f"Timed out waiting for enroll-remote-router tx {tx_hash}")


def generate_agent_configs(
    keys: dict, eth: dict, cosmos: dict, eth_reorg_raw: str, cosmos_reorg_raw: str
) -> None:
    eth_reorg = parse_reorg_period(eth_reorg_raw)
    cosmos_reorg = parse_reorg_period(cosmos_reorg_raw)
    out_dir = RUNTIME_DIR / "configs"
    sig_dir = RUNTIME_DIR / "signatures"
    out_dir.mkdir(parents=True, exist_ok=True)
    sig_dir.mkdir(parents=True, exist_ok=True)

    for idx, val in enumerate(keys["eth"]["validators_sorted"], start=1):
        chains = base_chains(eth, cosmos, eth_reorg, cosmos_reorg)
        chains["ethpos"]["signer"] = {"type": "hexKey", "key": val["privateKey"]}
        cfg = {
            "chains": {"ethpos": chains["ethpos"]},
            "originChainName": "ethpos",
            "allowPublicRpcs": True,
            "interval": 1,
            "db": "/tmp/db",
            "validator": {"type": "hexKey", "key": val["privateKey"]},
            "checkpointSyncer": {
                "type": "localStorage",
                "path": f"/tmp/signatures/{val['id']}",
            },
        }
        val_sig = sig_dir / val["id"]
        val_sig.mkdir(parents=True, exist_ok=True)
        os.chmod(val_sig, 0o777)
        write_json_atomic(out_dir / f"validator-eth-{idx}.json", cfg)

    for idx, val in enumerate(keys["cosmos"]["validators_sorted"], start=1):
        chains = base_chains(eth, cosmos, eth_reorg, cosmos_reorg)
        chains["cosmospbft"]["signer"] = {
            "type": "cosmosKey",
            "key": val["cosmosTxKey"],
            "prefix": "hyp",
        }
        cfg = {
            "chains": {"cosmospbft": chains["cosmospbft"]},
            "originChainName": "cosmospbft",
            "allowPublicRpcs": True,
            "interval": 1,
            "db": "/tmp/db",
            "validator": {"type": "hexKey", "key": val["privateKey"]},
            "checkpointSyncer": {
                "type": "localStorage",
                "path": f"/tmp/signatures/{val['id']}",
            },
        }
        val_sig = sig_dir / val["id"]
        val_sig.mkdir(parents=True, exist_ok=True)
        os.chmod(val_sig, 0o777)
        write_json_atomic(out_dir / f"validator-cosmos-{idx}.json", cfg)

    relayer_chains = base_chains(eth, cosmos, eth_reorg, cosmos_reorg)
    relayer_chains["ethpos"]["signer"] = {
        "type": "hexKey",
        "key": keys["eth"]["relayer"]["privateKey"],
    }
    relayer_chains["cosmospbft"]["signer"] = {
        "type": "cosmosKey",
        "key": keys["cosmos"]["relayer"]["privateKey"],
        "prefix": "hyp",
    }
    relayer_cfg = {
        "chains": relayer_chains,
        "relayChains": "ethpos,cosmospbft",
        "allowLocalCheckpointSyncers": True,
        "allowPublicRpcs": True,
        "db": "/tmp/db",
        "gasPaymentEnforcement": [{"type": "none"}],
    }
    write_json_atomic(out_dir / "relayer.json", relayer_cfg)
    print(
        f"[OK] Generated 7 Hyperlane v4 agent configs in {out_dir} "
        f"(eth.reorgPeriod={eth_reorg}, cosmos.reorgPeriod={cosmos_reorg}).",
        file=sys.stderr,
    )


def main() -> None:
    eth_path = RUNTIME_DIR / "addresses" / "eth.json"
    cosmos_path = RUNTIME_DIR / "addresses" / "cosmos.json"
    if not eth_path.is_file():
        die(f"Missing {eth_path}")
    if not cosmos_path.is_file():
        die(f"Missing {cosmos_path}")

    keys = json.loads(KEYS_FILE.read_text(encoding="utf-8"))
    eth = json.loads(eth_path.read_text(encoding="utf-8"))
    cosmos = json.loads(cosmos_path.read_text(encoding="utf-8"))

    eth_reorg_raw = os.environ.get("ETH_REORG_PERIOD", "0")
    cosmos_reorg_raw = os.environ.get("COSMOS_REORG_PERIOD", "1")
    project_name = os.environ.get("COMPOSE_PROJECT_NAME", "mole-run")
    run_id = os.environ.get("RUN_ID") or project_name.removeprefix("mole-")

    enroll_eth_router_on_cosmos(eth, cosmos)
    generate_agent_configs(keys, eth, cosmos, eth_reorg_raw, cosmos_reorg_raw)

    write_json_atomic(
        RUNTIME_DIR / "runtime.json",
        {
            "schema_version": "1.0",
            "run_id": run_id,
            "kind": "docker_testbed",
            "project_name": project_name,
            "params": {
                "eth_reorg_period": eth_reorg_raw,
                "cosmos_reorg_period": cosmos_reorg_raw,
            },
            "started_at": now_utc_iso(),
            "status": "ready",
        },
    )


if __name__ == "__main__":
    main()
