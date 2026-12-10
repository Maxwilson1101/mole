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

## Demo Layout

- Reference the starter layout in [assets/template/](assets/template/) (`.env`, `README.md`, `scenario.sh`).
- Keep authored files (`.env`, `README.md`, `scenario.sh` or `scenario.py`, plus optional `compose.override.yml`) at the run root and machine outputs strictly under `artifacts/`.
- Demo scripts MUST NOT hardcode paths back into `.agents/skills/`; use native `docker compose` commands for container execution and port lookup.

## Workflow

All `docker compose` commands run from the repository root against root `docker-compose.yml`, parameterized per run via `--env-file research/runs/<run_id>/.env` (which sets `COMPOSE_PROJECT_NAME`, `RUN_DIR`, `ETH_REORG_PERIOD`, and `COSMOS_REORG_PERIOD`).

1. **Start an isolated testbed**:
   ```bash
   docker compose --env-file .env --env-file research/runs/<run_id>/.env up -d --wait
   ```
   - `docker-compose.yml` natively orchestrates `init-dirs` -> `eth-pos` + `cosmos-pbft` (healthy) -> `init-eth` (Foundry contract deploy + `DeploySmoke`) -> `init-bridge` (`docker/init_bridge.py`: Cosmos router enrollment, 7 Hyperlane v4 agent configs, `artifacts/runtime.json`) -> all 7 Hyperlane agents.
   - Ephemeral validator DBs live inside each container's `/tmp/db` and Foundry build caches live in Compose named volumes isolated per `COMPOSE_PROJECT_NAME` (never inside `<run_id>/work/`).
   - Agents MAY start a subset of services directly (`up -d --wait eth-pos` or `up -d --wait init-bridge`), pass ad-hoc env vars (`RUN_DIR=./research/runs/<id> ETH_REORG_PERIOD=0 docker compose -p mole-<id> up -d --wait`), or layer a run-specific override (`-f docker-compose.yml -f research/runs/<run_id>/compose.override.yml`).

2. **Execute the scenario and capture structured traces**:
   - Query dynamic loopback host ports via `docker compose --env-file .env --env-file research/runs/<run_id>/.env port <service> <port>` and invoke chain CLIs via `docker compose ... exec -T eth-pos cast ...` or `exec -T cosmos-pbft hypd ...`.
   - Run the self-contained demo script (`bash research/runs/<run_id>/scenario.sh`), or explore interactively and invoke the skill tool `.agents/skills/docker-testbed/scripts/capture_trace.py` to record and validate `artifacts/trace.json`:
     ```bash
     uv run .agents/skills/docker-testbed/scripts/capture_trace.py --validate research/runs/<run_id>/artifacts/trace.json
     ```
   - When a scenario supports optional trace hooks (e.g. `CAPTURE_TRACE_CMD`), agents MAY pass `CAPTURE_TRACE_CMD="uv run .agents/skills/docker-testbed/scripts/capture_trace.py"` so pre-reorg and post-reorg snapshots are recorded automatically without coupling `scenario.sh` to `.agents/`.

3. **Export logs and tear down containers**:
   ```bash
   docker compose --env-file .env --env-file research/runs/<run_id>/.env logs --no-color > research/runs/<run_id>/artifacts/logs/compose.log
   docker compose --env-file .env --env-file research/runs/<run_id>/.env down -v
   ```
   Agents MUST run `down -v` after capturing artifacts and logs so isolated networks and ephemeral named volumes are removed cleanly.

4. **Author `research/runs/<run_id>/README.md`**:
   - `README.md` MUST include the four-field YAML frontmatter (`id`, `kind: docker_testbed`, `date`, `tags`) without `status` or `signal` fields.
   - `README.md` SHOULD summarize the claim, root `docker compose` reproduce commands, concrete observed metrics, path-anchored `[[wikilinks]]`, and a directory map into `artifacts/` and `vendor/`.
   - Scenario scripts MUST NOT create or overwrite `README.md`.

## Redlines

- Agents MUST NOT modify files inside `vendor/` submodules (mounted `:ro` in containers).
- Scenarios MUST NOT hardcode container names, static host ports, global Docker networks, or `.agents/skills/` paths.
- Ephemeral validator DBs and Foundry caches MUST stay inside containers / Compose named volumes (never inside `<run_id>/work/`), and exported container logs MUST stay inside `artifacts/logs/`.
- If authoring a Bash `scenario.sh`, agents MUST run `shellcheck -x -P SCRIPTDIR research/runs/<run_id>/scenario.sh` and resolve all warnings before finishing.

## Gotchas

- `anvil_reorg` irreversibly discards pre-reorg blocks and receipts on `eth-pos`; when capturing traces for a reorg experiment, invoke `capture_trace.py` BEFORE triggering `anvil_reorg` and again AFTER.
