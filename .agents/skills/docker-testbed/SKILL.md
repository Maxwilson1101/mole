---
name: docker-testbed
description: >-
  Run isolated Ethereum and Cosmos Hyperlane container experiments and capture
  execution traces. Use when empirical runtime verification is needed.
---

# Docker Testbed Verification Skill

Run empirical experiments on the branch's single isolated Ethereum PoS + Cosmos PBFT Hyperlane testbed (`testbed/`).

## Scope

- Agents SHOULD use this skill when live validator/relayer behavior, real contract execution, or empirical `traces/trace.json` evidence is needed.
- A branch MUST maintain at most one active testbed scenario under `testbed/` (`testbed/.env`, `testbed/scenario.sh`, optional `testbed/compose.override.yml`).

## Workflow

1. **Configure and start the isolated testbed**:
   - Adjust `ETH_REORG_PERIOD`, `COSMOS_REORG_PERIOD`, or `COMPOSE_PROJECT_NAME` in `testbed/.env` as needed (keep host ports set to `0` for dynamic loopback binding).
   - Start all services via root `Makefile`:
     ```bash
     make testbed-up
     ```
   - Ephemeral container runtime outputs (`addresses/`, `configs/`, `signatures/`, `logs/`, `runtime.json`) live in gitignored `testbed/.runtime/`; validator DBs live in container `/tmp/db` and Foundry caches in Compose named volumes.

2. **Execute the scenario and capture structured traces**:
   - Query dynamic host ports with `docker compose -f testbed/docker-compose.yml port <service> <port>` and invoke chain CLIs via `docker compose -f testbed/docker-compose.yml exec -T eth-pos cast ...` or `exec -T cosmos-pbft hypd ...`.
   - Run [scripts/capture_trace.py](./scripts/capture_trace.py) (execute directly; do not load into context unless debugging) to record and validate `traces/trace.json`:
     ```bash
     uv run .agents/skills/docker-testbed/scripts/capture_trace.py --validate traces/trace.json
     ```
   - Pass `CAPTURE_TRACE_CMD="uv run .agents/skills/docker-testbed/scripts/capture_trace.py"` when executing `bash testbed/scenario.sh` so `testbed/scenario.sh` stays decoupled from `.agents/skills/`.

3. **Export logs if needed and tear down**:
   ```bash
   make testbed-logs
   make testbed-down
   ```
   Agents MUST run `make testbed-down` (`down -v`) once artifacts are captured so isolated networks and ephemeral volumes are removed cleanly.

## Redlines

- Scenarios MUST NOT hardcode container names, static host ports, global Docker networks, or `.agents/skills/` paths.
- Keep only `traces/trace.json` tracked in git on preserved branches; verbose logs and `testbed/.runtime/` MUST stay gitignored.
- If authoring a Bash `testbed/scenario.sh`, agents MUST run `shellcheck -x -P SCRIPTDIR testbed/scenario.sh` and resolve all warnings.

## Gotchas

- `anvil_reorg` irreversibly discards pre-reorg blocks and receipts on `eth-pos`; always capture a trace snapshot BEFORE invoking `anvil_reorg` and again AFTER.
- Loopback HTTP requests inside Python scripts MUST bypass host `HTTP_PROXY` (`ProxyHandler({})`), and `curl` calls SHOULD pass `--noproxy '*'`.
