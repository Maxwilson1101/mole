---
name: docker-testbed
description: >-
  Use when empirically reproducing Hyperlane cross-chain behavior, running attack
  or mitigation scenarios against live pinned Ethereum PoS (Anvil) and Cosmos PBFT
  (CometBFT hypd) containers, or capturing structured execution traces and live
  agent logs. Prefer this over tla-verify or lean4-verify when ground-truth
  runtime behavior from pinned hyperlane-monorepo and hyperlane-cosmos code is needed.
---

# Docker Testbed Verification Skill

Run self-contained empirical experiments against pinned `hyperlane-monorepo@agents-v4.0.0` and `hyperlane-cosmos@v1.1.0` containers without cross-run interference.

## Workflow

1. **Start an isolated testbed**:
   ```bash
   bash scripts/up.sh --run-id <run_id> --eth-reorg-period 0 --cosmos-reorg-period 1
   ```
   - Allocates dynamic loopback host ports (`127.0.0.1:0:<port>`) and isolates Compose project `mole-<run_id>`.
   - Writes machine runtime state to `research/runs/<run_id>/artifacts/runtime.json` and resolved host RPC/REST/gRPC URLs to `artifacts/endpoints.json`.
   - Useful flags: `--eth-only` (Anvil only), `--skip-agents` (chains + contracts without validators/relayer), `--json`.

2. **Execute a self-contained scenario inside the run directory**:
   - Place the scenario script at `research/runs/<run_id>/scenario.sh` (keep `scripts/` strictly for reusable infrastructure).
   - Source `scripts/lib.sh`, call `load_run_context "${RUN_DIR}"`, and use `cast_exec` / `hypd_exec` / `cosmos_balance` helpers rather than hardcoded ports.
   - Record structured events to `artifacts/trace.json` via `scripts/capture_trace.py` and validate with `python3 scripts/capture_trace.py --validate "${TRACE_FILE}"`.
   - Update runtime completion status via `set_runtime_status "${RUNTIME_FILE}" ...` and export per-service logs via `save_compose_logs "${RUN_DIR}"`.

3. **Tear down cleanly**:
   ```bash
   bash scripts/down.sh --run-id <run_id>
   ```
   Exports final container logs into gitignored `artifacts/logs/` and removes containers and networks while preserving `research/runs/<run_id>/`.

4. **Author `research/runs/<run_id>/summary.md`**:
   - Write a concise overview using the frontmatter (`id`, `kind: docker_testbed`, `date`, `tags`), claim, concrete outcome/metrics, path-anchored `[[wikilinks]]`, and a deep-dive pointer table to `artifacts/` and `vendor/`.
   - Scripts must not overwrite an already-authored `summary.md`.

## Guardrails

- Never edit files inside `vendor/` submodules (mounted `:ro` in containers).
- Never hardcode container names, static host ports, or global Docker networks; always isolate by `--run-id`.
- Keep ephemeral validator DBs, Foundry caches, and container logs inside gitignored `work/` and `artifacts/logs/`.
- Run `shellcheck -x -P SCRIPTDIR research/runs/<run_id>/scenario.sh` before finishing.
