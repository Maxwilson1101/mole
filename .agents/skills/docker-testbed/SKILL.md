---
name: docker-testbed
description: >-
  Run isolated Ethereum and Cosmos Hyperlane container experiments and capture
  execution traces. Use when empirical runtime verification is needed.
---

# Docker Testbed Verification Skill

Run self-contained empirical experiments against pinned `hyperlane-monorepo@agents-v4.0.0` (Anvil Ethereum PoS + Hyperlane v4 agents) and `hyperlane-cosmos@v1.1.0` (CometBFT `hypd`) containers.

## Scope

- Agents SHOULD use this skill when ground-truth runtime behavior, live validator/relayer logs, or real contract execution traces are needed, rather than bounded state-space checking (`tla-verify`) or unbounded proofs (`lean4-verify`).

## Workflow

1. **Start an isolated testbed**:
   ```bash
   bash scripts/up.sh --run-id <run_id> --eth-reorg-period 0 --cosmos-reorg-period 1
   ```
   - `up.sh` allocates dynamic loopback host ports (`artifacts/endpoints.json`), writes runtime state to `artifacts/runtime.json`, and isolates Compose project `mole-<run_id>`.
   - Agents MAY pass `--eth-only`, `--skip-agents`, or `--json` depending on the experiment.

2. **Execute a self-contained scenario**:
   - The runnable scenario MUST reside at `research/runs/<run_id>/scenario.sh`; `scripts/` MUST remain strictly reserved for reusable infrastructure.
   - `scenario.sh` SHOULD source `scripts/lib.sh`, call `load_run_context "${RUN_DIR}"`, and use `cast_exec`, `hypd_exec`, and `cosmos_balance` rather than hardcoded ports.
   - Scenarios SHOULD record structured events to `artifacts/trace.json` via `scripts/capture_trace.py` and MUST validate generated traces with `python3 scripts/capture_trace.py --validate "${TRACE_FILE}"`.
   - Before exiting, `scenario.sh` SHOULD update `artifacts/runtime.json` via `set_runtime_status` and export container logs via `save_compose_logs "${RUN_DIR}"`.

3. **Tear down containers**:
   ```bash
   bash scripts/down.sh --run-id <run_id>
   ```
   Agents MUST tear down isolated Compose projects after capturing artifacts and logs.

4. **Author `research/runs/<run_id>/summary.md`**:
   - `summary.md` MUST include the four-field YAML frontmatter (`id`, `kind: docker_testbed`, `date`, `tags`) without `status` or `signal` fields.
   - `summary.md` SHOULD summarize the claim, concrete observed metrics, path-anchored `[[wikilinks]]`, and a deep-dive pointer table into `artifacts/` and `vendor/`.
   - Scenario scripts MUST NOT overwrite an existing `summary.md`.

## Redlines

- Agents MUST NOT modify files inside `vendor/` submodules (mounted `:ro` in containers).
- Scenarios MUST NOT hardcode container names, static host ports, or global Docker networks.
- Ephemeral validator DBs, Foundry caches, and container logs MUST stay inside gitignored `work/` and `artifacts/logs/`.
- Agents MUST run `shellcheck -x -P SCRIPTDIR research/runs/<run_id>/scenario.sh` and resolve all warnings before finishing.
