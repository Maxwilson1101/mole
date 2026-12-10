#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Capture and validate structured Ethereum <-> Cosmos Hyperlane execution traces."""

import argparse
import datetime
import glob
import json
import os
import sys
import urllib.request
from pathlib import Path

REQUIRED_EVENT_FIELDS = {
    "timestamp",
    "chain",
    "height",
    "action",
    "message_id",
    "merkle_root",
    "reorg_depth",
    "ism_verdict",
}
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def eth_rpc(method: str, params: list, url: str) -> str:
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode()
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}
    )
    with LOCAL_OPENER.open(req, timeout=5) as resp:
        return json.loads(resp.read().decode())["result"]


def cosmos_height(rpc_base: str) -> int:
    with LOCAL_OPENER.open(f"{rpc_base.rstrip('/')}/status", timeout=5) as resp:
        data = json.loads(resp.read().decode())
    return int(data["result"]["sync_info"]["latest_block_height"])


def now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def collect_checkpoints(sig_root: Path) -> list:
    events = []
    if not sig_root.exists():
        return events
    for path_str in sorted(glob.glob(str(sig_root / "*" / "*_with_id.json"))):
        p = Path(path_str)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(
                f"[WARN] Skipping unreadable checkpoint file {p}: {exc}",
                file=sys.stderr,
            )
            continue
        val_id = p.parent.name
        chain = "ethpos" if val_id.startswith("eth-") else "cosmospbft"
        cp = data.get("value", {}).get("checkpoint", {})
        msg_id = data.get("value", {}).get("message_id", "")
        events.append(
            {
                "timestamp": now_iso(),
                "chain": chain,
                "height": int(cp.get("index", 0)),
                "action": f"validator_sign:{val_id}",
                "message_id": msg_id,
                "merkle_root": cp.get("root", ""),
                "reorg_depth": 0,
                "ism_verdict": "SIGNED",
            }
        )
    return events


def append_event(trace_path: Path, scenario: str, event: dict) -> None:
    if trace_path.exists():
        doc = json.loads(trace_path.read_text(encoding="utf-8"))
    else:
        doc = {"schema_version": "1.0", "scenario": scenario, "events": []}
    doc["events"].append(event)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = trace_path.with_suffix(trace_path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(trace_path)


def validate_trace(trace_path: Path) -> int:
    if not trace_path.exists():
        print(f"[ERROR] Trace file not found: {trace_path}", file=sys.stderr)
        return 1
    doc = json.loads(trace_path.read_text(encoding="utf-8"))
    events = doc.get("events")
    if not isinstance(events, list) or len(events) == 0:
        print(f"[ERROR] Trace {trace_path} has no events.", file=sys.stderr)
        return 1
    for i, ev in enumerate(events):
        missing = REQUIRED_EVENT_FIELDS - set(ev.keys())
        if missing:
            print(
                f"[ERROR] Event #{i} missing fields: {sorted(missing)}", file=sys.stderr
            )
            return 1
    print(f"[PASS] Trace {trace_path} valid ({len(events)} events).")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Capture or validate Hyperlane trace JSON."
    )
    parser.add_argument("--validate", help="Validate an existing trace JSON file")
    parser.add_argument("--output", help="Output trace JSON file path")
    parser.add_argument("--scenario", default="default", help="Scenario label")
    parser.add_argument(
        "--append-action", help="Append a single structured event action"
    )
    parser.add_argument("--chain", default="ethpos")
    parser.add_argument("--message-id", default="")
    parser.add_argument("--merkle-root", default="")
    parser.add_argument("--reorg-depth", type=int, default=0)
    parser.add_argument("--ism-verdict", default="UNKNOWN")
    parser.add_argument("--snapshot-checkpoints", action="store_true")
    parser.add_argument(
        "--eth-rpc",
        default=os.environ.get("ETH_RPC_URL", "http://127.0.0.1:8545"),
        help="Ethereum JSON-RPC URL",
    )
    parser.add_argument(
        "--cosmos-rpc",
        default=os.environ.get("COSMOS_RPC_URL", "http://127.0.0.1:26657"),
        help="CometBFT RPC URL",
    )
    parser.add_argument(
        "--signatures-dir",
        default="",
        help="Directory holding validator checkpoint signatures (default: testbed/.runtime/signatures)",
    )
    parser.add_argument(
        "--latest-link",
        default="",
        help="Optional path to mirror a copy of the trace JSON",
    )
    args = parser.parse_args()

    if args.validate:
        sys.exit(validate_trace(Path(args.validate)))

    if not args.output:
        print("[ERROR] Must provide --output or --validate", file=sys.stderr)
        sys.exit(1)

    out_path = Path(args.output)

    if args.append_action:
        if args.chain == "ethpos":
            height = int(eth_rpc("eth_blockNumber", [], args.eth_rpc), 16)
        else:
            height = cosmos_height(args.cosmos_rpc)
        append_event(
            out_path,
            args.scenario,
            {
                "timestamp": now_iso(),
                "chain": args.chain,
                "height": height,
                "action": args.append_action,
                "message_id": args.message_id,
                "merkle_root": args.merkle_root,
                "reorg_depth": args.reorg_depth,
                "ism_verdict": args.ism_verdict,
            },
        )

    if args.snapshot_checkpoints:
        if args.signatures_dir:
            sig_root = Path(args.signatures_dir)
        else:
            repo_root = Path(__file__).resolve().parents[4]
            sig_root = repo_root / "testbed" / ".runtime" / "signatures"
        for ev in collect_checkpoints(sig_root):
            append_event(out_path, args.scenario, ev)

    if args.latest_link and out_path.exists():
        latest = Path(args.latest_link)
        latest.parent.mkdir(parents=True, exist_ok=True)
        latest.write_text(out_path.read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    main()
