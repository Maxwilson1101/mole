#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Isolated Ethereum PoS <-> Cosmos PBFT Hyperlane testbed controller for Mole."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
COMPOSE_FILE = REPO_ROOT / "docker-compose.yml"
KEYS_FILE = REPO_ROOT / "docker" / "testbed_keys.json"
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def die(msg: str, code: int = 1) -> None:
    print(f"[ERROR] {msg}", file=sys.stderr)
    sys.exit(code)


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_dotenv(repo_root: Path) -> dict[str, str]:
    env = os.environ.copy()
    env_file = repo_root / ".env"
    if not env_file.is_file():
        return env
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        env.setdefault(key, val)
    return env


def git_short_sha(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (
        res.stdout.strip()
        if res.returncode == 0 and res.stdout.strip()
        else "uncommitted"
    )


def sanitize_project_name(run_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", run_id.lower()).strip("-")
    if not cleaned:
        die(f"Invalid --run-id '{run_id}': must contain alphanumeric characters.")
    return f"mole-{cleaned}"


def resolve_run_dir(run_id: str, run_dir: str) -> Path:
    if run_dir:
        return Path(run_dir).resolve()
    if run_id:
        return (REPO_ROOT / "research" / "runs" / run_id).resolve()
    die("Must provide --run-id <id> or --run-dir <path>.")
    raise AssertionError("unreachable")


def load_run_context(run_dir: Path, project_override: str = "") -> dict[str, str]:
    ctx: dict[str, str] = {"run_dir": str(run_dir), "run_id": run_dir.name}
    runtime_file = run_dir / "artifacts" / "runtime.json"
    if runtime_file.is_file():
        rt = json.loads(runtime_file.read_text(encoding="utf-8"))
        if rt.get("run_id"):
            ctx["run_id"] = rt["run_id"]
        if rt.get("project_name"):
            ctx["project_name"] = rt["project_name"]
    ep_file = run_dir / "artifacts" / "endpoints.json"
    if ep_file.is_file():
        ep = json.loads(ep_file.read_text(encoding="utf-8"))
        ctx.setdefault("project_name", ep.get("projectName", ""))
        for k in ("ethRpc", "cosmosRpc", "cosmosRest", "cosmosGrpc"):
            if ep.get(k):
                ctx[k] = ep[k]
    if project_override:
        ctx["project_name"] = project_override
    if not ctx.get("project_name"):
        ctx["project_name"] = sanitize_project_name(ctx["run_id"])
    return ctx


def dc(
    project: str,
    run_dir: Path,
    args: list[str],
    *,
    capture: bool = False,
    check: bool = True,
    stdout_to_stderr: bool = False,
) -> subprocess.CompletedProcess[str]:
    env = load_dotenv(REPO_ROOT)
    env["RUN_DIR"] = str(run_dir)
    cmd = ["docker", "compose", "-p", project, "-f", str(COMPOSE_FILE), *args]
    if capture:
        return subprocess.run(cmd, env=env, capture_output=True, text=True, check=check)
    stdout_target = sys.stderr if stdout_to_stderr else None
    return subprocess.run(cmd, env=env, stdout=stdout_target, text=True, check=check)


def dc_host_port(project: str, run_dir: Path, service: str, container_port: int) -> str:
    res = dc(
        project,
        run_dir,
        ["port", service, str(container_port)],
        capture=True,
        check=False,
    )
    lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    if res.returncode != 0 or not lines:
        die(
            f"Failed to resolve host port for {service}:{container_port} in project {project}."
        )
    return lines[0].rsplit(":", 1)[-1]


def save_compose_logs(project: str, run_dir: Path) -> None:
    log_dir = run_dir / "artifacts" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    res = dc(project, run_dir, ["ps", "-a", "--services"], capture=True, check=False)
    services = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    env = load_dotenv(REPO_ROOT)
    env["RUN_DIR"] = str(run_dir)
    for svc in services:
        with (log_dir / f"{svc}.log").open("w", encoding="utf-8") as fh:
            subprocess.run(
                [
                    "docker",
                    "compose",
                    "-p",
                    project,
                    "-f",
                    str(COMPOSE_FILE),
                    "logs",
                    "--no-color",
                    svc,
                ],
                env=env,
                stdout=fh,
                stderr=subprocess.STDOUT,
                check=False,
            )


def update_runtime_status(
    runtime_file: Path,
    *,
    status: str | None = None,
    exit_code: int | None = None,
    duration_sec: int | None = None,
    finished_at: str | None = None,
    mark_stopped: bool = False,
) -> None:
    if not runtime_file.is_file():
        return
    data = json.loads(runtime_file.read_text(encoding="utf-8"))
    if mark_stopped:
        if not data.get("finished_at") and finished_at:
            data["finished_at"] = finished_at
        if data.get("status") == "running":
            data["status"] = "stopped"
    else:
        if status is not None:
            data["status"] = status
        if exit_code is not None:
            data["exit_code"] = exit_code
        if duration_sec is not None:
            data["duration_sec"] = duration_sec
        if finished_at is not None:
            data["finished_at"] = finished_at
    write_json_atomic(runtime_file, data)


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
            "rpcUrls": [{"http": "http://cosmos-pbft:26657"}],
            "grpcUrls": [{"http": "http://cosmos-pbft:9090"}],
            "restUrls": [{"http": "http://cosmos-pbft:1317"}],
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


def generate_agent_configs(
    run_dir: Path, eth_reorg_raw: str, cosmos_reorg_raw: str
) -> None:
    keys = json.loads(KEYS_FILE.read_text(encoding="utf-8"))
    eth = json.loads(
        (run_dir / "artifacts" / "addresses" / "eth.json").read_text(encoding="utf-8")
    )
    cosmos = json.loads(
        (run_dir / "artifacts" / "addresses" / "cosmos.json").read_text(
            encoding="utf-8"
        )
    )
    eth_reorg = parse_reorg_period(eth_reorg_raw)
    cosmos_reorg = parse_reorg_period(cosmos_reorg_raw)

    out_dir = run_dir / "artifacts" / "configs"
    sig_dir = run_dir / "artifacts" / "signatures"
    db_dir = run_dir / "work" / "db"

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
        (sig_dir / val["id"]).mkdir(parents=True, exist_ok=True)
        (db_dir / f"validator-{val['id']}").mkdir(parents=True, exist_ok=True)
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
        (sig_dir / val["id"]).mkdir(parents=True, exist_ok=True)
        (db_dir / f"validator-{val['id']}").mkdir(parents=True, exist_ok=True)
        write_json_atomic(out_dir / f"validator-cosmos-{idx}.json", cfg)

    relayer_chains = base_chains(eth, cosmos, eth_reorg, cosmos_reorg)
    relayer_chains["ethpos"]["signer"] = {
        "type": "hexKey",
        "key": keys["eth"]["relayer"]["privateKey"],
    }
    relayer_chains["cosmospbft"]["signer"] = {
        "type": "cosmosKey",
        "key": keys["cosmos"]["relayer"]["cosmosTxKey"],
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
    write_json_atomic(out_dir / "relayer.json", relayer_cfg)
    print(
        f"[OK] Generated 7 Hyperlane v4 agent configs in {out_dir} "
        f"(eth.reorgPeriod={eth_reorg}, cosmos.reorgPeriod={cosmos_reorg}).",
        file=sys.stderr,
    )


def deploy_eth_contracts(project: str, run_dir: Path) -> None:
    (REPO_ROOT / "vendor" / ".svm-cache").mkdir(parents=True, exist_ok=True)
    internal_rpc = "http://eth-pos:8545"
    print(
        f"[INFO] Deploying Hyperlane contracts to eth-pos ({internal_rpc}, project={project})...",
        file=sys.stderr,
    )
    dc(
        project,
        run_dir,
        [
            "--profile",
            "tools",
            "run",
            "--rm",
            "--entrypoint",
            "forge",
            "foundry",
            "script",
            "script/DeployHyperlane.s.sol:DeployHyperlane",
            "--rpc-url",
            internal_rpc,
            "--broadcast",
            "-vv",
        ],
        stdout_to_stderr=True,
    )
    eth_json = run_dir / "artifacts" / "addresses" / "eth.json"
    if not eth_json.is_file():
        die(f"Expected {eth_json} was not written.")
    print(
        "[INFO] Running mandatory on-chain wiring & ISM smoke test (DeploySmoke)...",
        file=sys.stderr,
    )
    dc(
        project,
        run_dir,
        [
            "--profile",
            "tools",
            "run",
            "--rm",
            "--entrypoint",
            "forge",
            "foundry",
            "script",
            "script/DeploySmoke.s.sol:DeploySmoke",
            "--rpc-url",
            internal_rpc,
            "-vv",
        ],
        stdout_to_stderr=True,
    )


def enroll_eth_router_on_cosmos(
    project: str, run_dir: Path, cosmos_rest_url: str
) -> None:
    eth = json.loads(
        (run_dir / "artifacts" / "addresses" / "eth.json").read_text(encoding="utf-8")
    )
    cosmos = json.loads(
        (run_dir / "artifacts" / "addresses" / "cosmos.json").read_text(
            encoding="utf-8"
        )
    )
    eth_bridge = eth["testWarpBridge"].lower().removeprefix("0x")
    eth_bridge_bytes32 = f"0x{'0' * 24}{eth_bridge}"
    warp_token_id = cosmos["warpTokenId"]

    print(
        f"[INFO] Enrolling Ethereum TestWarpBridge ({eth_bridge_bytes32}) on Cosmos warp token {warp_token_id}...",
        file=sys.stderr,
    )
    res = dc(
        project,
        run_dir,
        [
            "exec",
            "-T",
            "cosmos-pbft",
            "hypd",
            "tx",
            "hyperlane-transfer",
            "enroll-remote-router",
            str(warp_token_id),
            str(eth["domainId"]),
            eth_bridge_bytes32,
            "100000",
            "--home",
            "/home/foundry/.hypd",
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
        capture=True,
    )
    tx_hash = json.loads(res.stdout)["txhash"]
    url = f"{cosmos_rest_url.rstrip('/')}/cosmos/tx/v1beta1/txs/{tx_hash}"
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


def cmd_up(args: argparse.Namespace) -> None:
    for cmd in ("docker", "git"):
        if shutil.which(cmd) is None:
            die(f"Required command not found: {cmd}")

    def log(msg: str) -> None:
        print(msg, file=sys.stderr if args.json else sys.stdout)

    run_dir = resolve_run_dir(args.run_id, args.run_dir)
    project = args.project or sanitize_project_name(args.run_id)
    started_at = now_utc_iso()
    start_t = time.monotonic()
    git_sha = git_short_sha(REPO_ROOT)
    runtime_file = run_dir / "artifacts" / "runtime.json"
    endpoints_file = run_dir / "artifacts" / "endpoints.json"

    log("[STEP 1/7] Checking Docker daemon...")
    if (
        subprocess.run(
            ["docker", "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode
        != 0
    ):
        die("Docker daemon is not running. Start Docker/OrbStack and retry.")

    log("[STEP 2/7] Checking vendor git submodules...")
    sub_res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "submodule", "status"],
        capture_output=True,
        text=True,
        check=True,
    )
    if any(ln.startswith("-") for ln in sub_res.stdout.splitlines()):
        die(
            "Uninitialized vendor git submodules detected. Run: bash scripts/setup.sh --only submodules"
        )

    log(
        f"[STEP 3/7] Preparing isolated run directory ({run_dir}, project={project})..."
    )
    dc(
        project,
        run_dir,
        [
            "--profile",
            "agents",
            "--profile",
            "tools",
            "down",
            "--remove-orphans",
            "--volumes",
        ],
        capture=True,
        check=False,
    )
    for rel in (
        "artifacts/addresses",
        "artifacts/configs",
        "artifacts/signatures",
        "work",
    ):
        target = run_dir / rel
        if target.exists():
            shutil.rmtree(target)
    for rel in (
        "artifacts/addresses",
        "artifacts/configs",
        "artifacts/signatures",
        "artifacts/logs",
        "work/db",
        "work/foundry-out",
        "work/foundry-cache",
        "work/foundry-broadcast",
    ):
        (run_dir / rel).mkdir(parents=True, exist_ok=True)

    write_json_atomic(
        runtime_file,
        {
            "schema_version": "1.0",
            "run_id": args.run_id,
            "kind": "docker_testbed",
            "project_name": project,
            "git_sha": git_sha,
            "params": {
                "eth_reorg_period": args.eth_reorg_period,
                "cosmos_reorg_period": args.cosmos_reorg_period,
                "eth_only": args.eth_only,
                "skip_agents": args.skip_agents,
            },
            "started_at": started_at,
            "finished_at": None,
            "duration_sec": None,
            "status": "starting",
            "exit_code": None,
        },
    )

    if args.eth_only:
        log(f"[STEP 4/7] Starting eth-pos only (project={project})...")
        dc(project, run_dir, ["up", "-d", "--wait", "eth-pos"], stdout_to_stderr=True)
        eth_rpc = f"http://127.0.0.1:{dc_host_port(project, run_dir, 'eth-pos', 8545)}"
        write_json_atomic(endpoints_file, {"projectName": project, "ethRpc": eth_rpc})
        update_runtime_status(runtime_file, status="running")
        log(f"[PASS] eth-pos is up at {eth_rpc} (run_dir={run_dir}).")
        if args.json:
            print(
                json.dumps(
                    {
                        "run_id": args.run_id,
                        "run_dir": str(run_dir),
                        "project_name": project,
                        "eth_rpc": eth_rpc,
                        "status": "running",
                    },
                    indent=2,
                )
            )
        return

    log("[STEP 4/7] Starting eth-pos (Anvil PoS) and cosmos-pbft (CometBFT hypd)...")
    dc(
        project,
        run_dir,
        ["up", "-d", "--wait", "eth-pos", "cosmos-pbft"],
        stdout_to_stderr=True,
    )
    endpoints = {
        "projectName": project,
        "ethRpc": f"http://127.0.0.1:{dc_host_port(project, run_dir, 'eth-pos', 8545)}",
        "cosmosRpc": f"http://127.0.0.1:{dc_host_port(project, run_dir, 'cosmos-pbft', 26657)}",
        "cosmosRest": f"http://127.0.0.1:{dc_host_port(project, run_dir, 'cosmos-pbft', 1317)}",
        "cosmosGrpc": f"http://127.0.0.1:{dc_host_port(project, run_dir, 'cosmos-pbft', 9090)}",
    }
    write_json_atomic(endpoints_file, endpoints)

    log(
        "[STEP 5/7] Deploying Ethereum Hyperlane contracts + Foundry wiring smoke test..."
    )
    deploy_eth_contracts(project, run_dir)

    log("[STEP 6/7] Enrolling Ethereum TestWarpBridge router on Cosmos x/warp...")
    enroll_eth_router_on_cosmos(project, run_dir, endpoints["cosmosRest"])

    log(
        f"[STEP 7/7] Generating agent configs (eth.reorgPeriod={args.eth_reorg_period}, cosmos.reorgPeriod={args.cosmos_reorg_period})..."
    )
    generate_agent_configs(run_dir, args.eth_reorg_period, args.cosmos_reorg_period)

    if not args.skip_agents:
        dc(project, run_dir, ["--profile", "agents", "up", "-d"], stdout_to_stderr=True)
        log("[INFO] Verifying all 9 containers stay running...")
        stable = False
        for attempt in range(1, 7):
            exited = dc(
                project,
                run_dir,
                ["--profile", "agents", "ps", "--status", "exited", "-q"],
                capture=True,
            )
            if exited.stdout.strip():
                print(
                    "[ERROR] One or more containers exited unexpectedly:",
                    file=sys.stderr,
                )
                dc(
                    project,
                    run_dir,
                    ["--profile", "agents", "ps", "--status", "exited"],
                    stdout_to_stderr=True,
                    check=False,
                )
                save_compose_logs(project, run_dir)
                update_runtime_status(runtime_file, status="failed", exit_code=1)
                sys.exit(1)
            running = dc(
                project,
                run_dir,
                ["--profile", "agents", "ps", "--status", "running", "-q"],
                capture=True,
            )
            running_count = len(
                [ln for ln in running.stdout.splitlines() if ln.strip()]
            )
            if attempt >= 3 and running_count == 9:
                stable = True
                break
            time.sleep(2)
        if not stable:
            print("[ERROR] Expected 9 running containers, got:", file=sys.stderr)
            dc(
                project,
                run_dir,
                ["--profile", "agents", "ps"],
                stdout_to_stderr=True,
                check=False,
            )
            save_compose_logs(project, run_dir)
            update_runtime_status(runtime_file, status="failed", exit_code=1)
            sys.exit(1)

    elapsed = int(time.monotonic() - start_t)
    update_runtime_status(runtime_file, status="running", duration_sec=elapsed)

    if args.json:
        print(
            json.dumps(
                {
                    "run_id": args.run_id,
                    "run_dir": str(run_dir),
                    "project_name": project,
                    "endpoints": {
                        k: v for k, v in endpoints.items() if k != "projectName"
                    },
                    "startup_sec": elapsed,
                    "status": "running",
                },
                indent=2,
            )
        )
    else:
        dc(project, run_dir, ["--profile", "agents", "ps"])
        print(
            f"[PASS] Testbed is up (project={project}, run_dir={run_dir}, "
            f"eth={endpoints['ethRpc']}, cosmos_rest={endpoints['cosmosRest']})."
        )


def cmd_down(args: argparse.Namespace) -> None:
    if args.run_dir or args.run_id:
        run_dir = resolve_run_dir(args.run_id, args.run_dir)
        ctx = load_run_context(run_dir, args.project)
        project = ctx["project_name"]
    elif args.project:
        run_dir = Path("/tmp/mole-down")
        project = args.project
    else:
        die("Must provide --run-id, --run-dir, or --project.")
        return

    if not args.no_save_logs and (run_dir / "artifacts").is_dir():
        print(f"[INFO] Exporting container logs to {run_dir / 'artifacts' / 'logs'}...")
        save_compose_logs(project, run_dir)

    print(
        f"[INFO] Stopping and removing containers and networks for project {project}..."
    )
    dc(
        project,
        run_dir,
        [
            "--profile",
            "agents",
            "--profile",
            "tools",
            "down",
            "--remove-orphans",
            "--volumes",
        ],
    )

    runtime_file = run_dir / "artifacts" / "runtime.json"
    if runtime_file.is_file():
        update_runtime_status(
            runtime_file, finished_at=now_utc_iso(), mark_stopped=True
        )
    print(f"[OK] Testbed torn down cleanly (project={project}).")


def cmd_logs(args: argparse.Namespace) -> None:
    run_dir = resolve_run_dir(args.run_id, args.run_dir)
    ctx = load_run_context(run_dir, args.project)
    save_compose_logs(ctx["project_name"], run_dir)
    print(f"[OK] Saved container logs to {run_dir / 'artifacts' / 'logs'}.")


def cmd_exec(args: argparse.Namespace, service: str, binary: str) -> None:
    run_dir = resolve_run_dir(args.run_id, args.run_dir)
    ctx = load_run_context(run_dir, args.project)
    extra = (
        args.cmd_args[1:]
        if args.cmd_args and args.cmd_args[0] == "--"
        else args.cmd_args
    )
    res = dc(
        ctx["project_name"],
        run_dir,
        ["exec", "-T", service, binary, *extra],
        check=False,
    )
    sys.exit(res.returncode)


def cmd_balance(args: argparse.Namespace) -> None:
    run_dir = resolve_run_dir(args.run_id, args.run_dir)
    ctx = load_run_context(run_dir)
    rest_url = ctx.get("cosmosRest")
    if not rest_url:
        die(f"cosmosRest missing in {run_dir / 'artifacts' / 'endpoints.json'}.")
    url = f"{rest_url.rstrip('/')}/cosmos/bank/v1beta1/balances/{args.address}"
    with LOCAL_OPENER.open(url, timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    for bal in data.get("balances", []):
        if bal.get("denom") == args.denom:
            print(bal.get("amount", "0"))
            return
    print("0")


def cmd_status(args: argparse.Namespace) -> None:
    run_dir = resolve_run_dir(args.run_id, args.run_dir)
    runtime_file = run_dir / "artifacts" / "runtime.json"
    finished_at = now_utc_iso() if args.finish else None
    update_runtime_status(
        runtime_file,
        status=args.state,
        exit_code=args.exit_code,
        duration_sec=args.duration_sec,
        finished_at=finished_at,
    )


def add_run_selectors(
    sub: argparse.ArgumentParser, *, allow_project: bool = True
) -> None:
    sub.add_argument(
        "--run-id", default="", help="Run identifier under research/runs/<id>"
    )
    sub.add_argument("--run-dir", default="", help="Explicit run directory path")
    if allow_project:
        sub.add_argument(
            "--project", default="", help="Override Docker Compose project name"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Mole isolated Docker testbed controller."
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    p_up = subparsers.add_parser(
        "up", help="Start isolated testbed, deploy contracts, and launch agents."
    )
    p_up.add_argument("--run-id", required=True, help="Unique run identifier")
    p_up.add_argument("--run-dir", default="", help="Override run directory path")
    p_up.add_argument("--project", default="", help="Override Compose project name")
    p_up.add_argument(
        "--eth-reorg-period", default="0", help="Integer blocks or 'finalized'/'safe'"
    )
    p_up.add_argument(
        "--cosmos-reorg-period", default="1", help="Cosmos reorgPeriod blocks"
    )
    p_up.add_argument(
        "--eth-only", action="store_true", help="Start only eth-pos (Anvil)"
    )
    p_up.add_argument(
        "--skip-agents",
        action="store_true",
        help="Deploy contracts without starting agents",
    )
    p_up.add_argument(
        "--json", action="store_true", help="Print JSON summary to stdout"
    )

    p_down = subparsers.add_parser(
        "down", help="Export logs and tear down isolated testbed containers."
    )
    add_run_selectors(p_down)
    p_down.add_argument(
        "--no-save-logs", action="store_true", help="Skip exporting container logs"
    )

    p_logs = subparsers.add_parser(
        "logs", help="Export per-service container logs to artifacts/logs/."
    )
    add_run_selectors(p_logs)

    p_cast = subparsers.add_parser(
        "cast", help="Execute `cast` inside eth-pos container."
    )
    add_run_selectors(p_cast)
    p_cast.add_argument(
        "cmd_args",
        nargs=argparse.REMAINDER,
        help="Arguments passed to cast (prefix with --)",
    )

    p_hypd = subparsers.add_parser(
        "hypd", help="Execute `hypd` inside cosmos-pbft container."
    )
    add_run_selectors(p_hypd)
    p_hypd.add_argument(
        "cmd_args",
        nargs=argparse.REMAINDER,
        help="Arguments passed to hypd (prefix with --)",
    )

    p_bal = subparsers.add_parser(
        "balance", help="Query Cosmos bank balance for an address and denom."
    )
    add_run_selectors(p_bal, allow_project=False)
    p_bal.add_argument("address", help="Cosmos bech32 address")
    p_bal.add_argument("denom", help="Token denomination")

    p_st = subparsers.add_parser(
        "status", help="Update artifacts/runtime.json status atomically."
    )
    add_run_selectors(p_st, allow_project=False)
    p_st.add_argument(
        "--state", required=True, help="New status (e.g. running, passed, failed)"
    )
    p_st.add_argument("--exit-code", type=int, default=None, help="Numeric exit code")
    p_st.add_argument(
        "--duration-sec", type=int, default=None, help="Elapsed duration in seconds"
    )
    p_st.add_argument(
        "--finish", action="store_true", help="Stamp finished_at with current UTC time"
    )

    args = parser.parse_args()
    if args.subcommand == "up":
        cmd_up(args)
    elif args.subcommand == "down":
        cmd_down(args)
    elif args.subcommand == "logs":
        cmd_logs(args)
    elif args.subcommand == "cast":
        cmd_exec(args, "eth-pos", "cast")
    elif args.subcommand == "hypd":
        cmd_exec(args, "cosmos-pbft", "hypd")
    elif args.subcommand == "balance":
        cmd_balance(args)
    elif args.subcommand == "status":
        cmd_status(args)


if __name__ == "__main__":
    main()
