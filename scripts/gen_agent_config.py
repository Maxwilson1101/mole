#!/usr/bin/env python3
"""Generate per-agent Hyperlane v4 JSON configs from deployed eth.json and cosmos.json."""

import argparse
import json
import os
from pathlib import Path
from typing import Union


def parse_reorg_period(raw: str) -> Union[int, str]:
    raw_lower = raw.strip().lower()
    if raw_lower in ("finalized", "safe"):
        return raw_lower
    return int(raw)


def base_chains(eth: dict, cosmos: dict, eth_reorg: Union[int, str], cosmos_reorg: Union[int, str]) -> dict:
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
            "nativeToken": {
                "name": "Ether",
                "symbol": "ETH",
                "decimals": 18,
            },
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
            "gasPrice": {
                "denom": "uhyp",
                "amount": "0.25",
            },
            "nativeToken": {
                "name": "HYP",
                "symbol": "HYP",
                "decimals": 6,
                "denom": "uhyp",
            },
            "rpcUrls": [{"http": "http://cosmos-pbft:26657"}],
            "grpcUrls": [{"http": "http://cosmos-pbft:9090"}],
            "restUrls": [{"http": "http://cosmos-pbft:1317"}],
            "rpcConsensusType": "fallback",
            "blocks": {
                "confirmations": 1,
                "estimateBlockTime": 1,
                "reorgPeriod": cosmos_reorg,
            },
            "index": {
                "from": 1,
                "chunk": 10,
                "interval": 1,
            },
            "mailbox": cosmos["mailbox"],
            "merkleTreeHook": cosmos["merkleTreeHook"],
            "validatorAnnounce": cosmos["validatorAnnounce"],
            "interchainSecurityModule": cosmos["interchainSecurityModule"],
            "interchainGasPaymaster": cosmos["interchainGasPaymaster"],
        },
    }


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Generate Hyperlane v4 agent configs for an isolated run.")
    parser.add_argument(
        "--run-dir",
        default=os.environ.get("RUN_DIR", ""),
        help="Run directory containing artifacts/addresses/{eth,cosmos}.json (required unless RUN_DIR env is set)",
    )
    parser.add_argument("--eth-reorg-period", default="0", help="Integer blocks or 'finalized'/'safe'")
    parser.add_argument(
        "--cosmos-reorg-period",
        default="1",
        help="Integer blocks (default: 1 for CometBFT ABCI state commit)",
    )
    args = parser.parse_args()

    if not args.run_dir:
        parser.error("--run-dir (or RUN_DIR env var) is required.")

    run_dir = Path(args.run_dir).resolve()
    keys = json.loads((root / "scripts" / "testbed_keys.json").read_text(encoding="utf-8"))
    eth = json.loads((run_dir / "artifacts" / "addresses" / "eth.json").read_text(encoding="utf-8"))
    cosmos = json.loads((run_dir / "artifacts" / "addresses" / "cosmos.json").read_text(encoding="utf-8"))

    eth_reorg = parse_reorg_period(args.eth_reorg_period)
    cosmos_reorg = parse_reorg_period(args.cosmos_reorg_period)
    out_dir = run_dir / "artifacts" / "configs"
    sig_dir = run_dir / "artifacts" / "signatures"
    db_dir = run_dir / "work" / "db"

    # Generate 3 Ethereum-origin Validator configs
    for idx, val in enumerate(keys["eth"]["validators_sorted"], start=1):
        chains = base_chains(eth, cosmos, eth_reorg, cosmos_reorg)
        chains["ethpos"]["signer"] = {
            "type": "hexKey",
            "key": val["privateKey"],
        }
        cfg = {
            "chains": {"ethpos": chains["ethpos"]},
            "originChainName": "ethpos",
            "allowPublicRpcs": True,
            "interval": 1,
            "db": "/tmp/db",
            "validator": {
                "type": "hexKey",
                "key": val["privateKey"],
            },
            "checkpointSyncer": {
                "type": "localStorage",
                "path": f"/tmp/signatures/{val['id']}",
            },
        }
        (sig_dir / val["id"]).mkdir(parents=True, exist_ok=True)
        (db_dir / f"validator-{val['id']}").mkdir(parents=True, exist_ok=True)
        write_json(out_dir / f"validator-eth-{idx}.json", cfg)

    # Generate 3 Cosmos-origin Validator configs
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
            "validator": {
                "type": "hexKey",
                "key": val["privateKey"],
            },
            "checkpointSyncer": {
                "type": "localStorage",
                "path": f"/tmp/signatures/{val['id']}",
            },
        }
        (sig_dir / val["id"]).mkdir(parents=True, exist_ok=True)
        (db_dir / f"validator-{val['id']}").mkdir(parents=True, exist_ok=True)
        write_json(out_dir / f"validator-cosmos-{idx}.json", cfg)

    # Generate Relayer config bridging ethpos <-> cosmospbft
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
    (db_dir / "relayer").mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "relayer.json", relayer_cfg)

    print(
        f"[OK] Generated 7 Hyperlane v4 agent configs in {out_dir} "
        f"(eth.reorgPeriod={eth_reorg}, cosmos.reorgPeriod={cosmos_reorg})."
    )


if __name__ == "__main__":
    main()
