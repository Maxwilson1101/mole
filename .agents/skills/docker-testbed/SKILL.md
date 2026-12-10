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
   uv run .agents/skills/docker-testbed/scripts/testbed.py up --run-id <run_id> --eth-reorg-period 0 --cosmos-reorg-period 1
   ```
   - `testbed.py up` allocates dynamic loopback host ports (`artifacts/endpoints.json`), writes runtime state to `artifacts/runtime.json`, deploys contracts, generates agent configs, and isolates Compose project `mole-<run_id>`.
   - Agents MAY pass `--eth-only`, `--skip-agents`, or `--json` depending on the experiment.

2. **Execute a self-contained scenario**:
   - The runnable scenario MUST reside at `research/runs/<run_id>/scenario.py` (or `scenario.sh` for trivial `<100`-line flows); skill scripts and `docker/` MUST remain strictly reserved for reusable infrastructure.
   - Scenarios SHOULD read dynamic endpoints from `artifacts/endpoints.json` and invoke `testbed.py cast|hypd|balance` rather than hardcoding container names or host ports.
   - Scenarios SHOULD record structured events to `artifacts/trace.json` via `uv run .agents/skills/docker-testbed/scripts/capture_trace.py` and MUST validate generated traces with `uv run .agents/skills/docker-testbed/scripts/capture_trace.py --validate "${TRACE_FILE}"`.
   - Before exiting, scenarios SHOULD update `artifacts/runtime.json` via `testbed.py status` and export container logs via `testbed.py logs`.

3. **Tear down containers**:
   ```bash
   uv run .agents/skills/docker-testbed/scripts/testbed.py down --run-id <run_id>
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
- If authoring a Bash `scenario.sh`, agents MUST run `shellcheck -x -P SCRIPTDIR research/runs/<run_id>/scenario.sh` and resolve all warnings before finishing.
