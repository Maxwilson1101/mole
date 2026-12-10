# Research Artifact Layout

This directory organizes verifiable experiment outputs and curated knowledge into two layers: `runs/` (immutable evidence) and `memory/` (synthesized wiki knowledge).

## Directory Structure

```text
research/
├── README.md
├── runs/
│   ├── index.md              # Curated ledger: Key Runs vs. Superseded / Low-Signal Runs
│   └── <run_id>/             # Self-contained engineering demo (immutable once completed)
│       ├── README.md         # Entry overview (frontmatter + reproduce + outcome + directory map)
│       ├── .env + scenario.sh | Makefile + spec/ + source_map.json   # Authored demo source (varies by kind)
│       └── artifacts/        # Machine-owned durable outputs (regenerable from authored inputs)
└── memory/
    ├── index.md              # Map of content (verified insights + concise Open Questions)
    ├── protocol/             # Atomic verified protocol mechanism and flaw notes
    └── engineering/          # Atomic verified testbed, agent, and tooling notes
```

## Run Envelope (`runs/<run_id>/`)

Every verification run is a self-contained engineering demo under `research/runs/<run_id>/`, split strictly into **authored source** at the root and **machine-owned durable outputs** under `artifacts/` (ephemeral scratch such as TLC `-metadir` and Lean `.olean` live in auto-cleaned `/tmp`, and Docker validator DBs / Foundry caches live inside containers and Compose named volumes cleaned by `down -v`):

- `README.md`: The progressive-disclosure interface for humans and agents. Agents read `README.md` first and open source or `artifacts/` files only when details are needed.
  - Starts with minimal, objective YAML frontmatter containing exactly four fields:
    ```yaml
    ---
    id: <run_id>
    kind: docker_testbed | tlc | lean4 | foundry
    date: YYYY-MM-DD
    tags: [tag-1, tag-2]
    ---
    ```
  - Do NOT add self-rating fields (`status`, `signal`) to `README.md`. Relevance curation (marking a run as key, superseded, or low-signal) lives exclusively in `research/runs/index.md`, keeping completed run directories immutable.
  - Skill audit scripts (`audit_tla.py`, `audit_lean.py`, `capture_trace.py`) and Compose init containers strictly write machine outputs under `artifacts/` and NEVER create or overwrite `README.md`.
- Authored entrypoints & source by kind (see `.agents/skills/<skill>/assets/template/`):
  - `docker_testbed`: `.env` (`COMPOSE_PROJECT_NAME`, `RUN_DIR`, reorg periods), optional `compose.override.yml`, and `scenario.sh` / `scenario.py`, driven from the repo root via `docker compose --env-file .env --env-file research/runs/<run_id>/.env up -d --wait` and `down -v`.
  - `tlc` / `lean4`: `Makefile` (`all` and `clean`), `spec/`, and `source_map.json`, driven via `make -C research/runs/<run_id>`.
- `artifacts/`: Durable machine-generated outputs organized by `kind` (no root `meta.json`, no `work/`).
## Path-Anchored Wikilinks

Cross-references inside `research/` use path-anchored `[[wikilinks]]` relative to `research/` so both Obsidian and CLI agents resolve targets deterministically without searching:

- `[[runs/<run_id>]]` resolves to `research/runs/<run_id>/README.md`
- `[[memory/protocol/<slug>]]` resolves to `research/memory/protocol/<slug>.md`
- `[[memory/engineering/<slug>]]` resolves to `research/memory/engineering/<slug>.md`
- `[[runs/index]]` and `[[memory/index]]` resolve to `research/runs/index.md` and `research/memory/index.md`

Links to source files outside `research/` (`vendor/`, `formal/`, `scripts/`) or local run files (`./artifacts/...`) use standard relative Markdown links with line anchors where applicable.

## Artifact Layout by Kind

For `kind: docker_testbed`, `.env` and `scenario.sh` live at the run root and `artifacts/` uses these paths:

- `artifacts/runtime.json`: Machine runtime metadata written by `init-bridge` (`schema_version`, `run_id`, `kind`, `project_name`, `params`, `started_at`, `status`).
- `artifacts/addresses/`: Deployed contract and chain metadata (`eth.json`, `cosmos.json`).
- `artifacts/configs/`: Generated Hyperlane v4 Validator and Relayer JSON configs.
- `artifacts/signatures/`: Validator checkpoint signature files collected during the run.
- `artifacts/trace.json`: Structured execution trace captured and validated by `.agents/skills/docker-testbed/scripts/capture_trace.py`.
- `artifacts/logs/`: Plain-text container logs exported via `docker compose ... logs --no-color`.

For `kind: lean4`, `spec/` + `source_map.json` + native `Makefile` live at the run root (`make -C research/runs/<run_id>` compiles via `lake env lean` and runs `checkmole`; `.agents/skills/lean4-verify/scripts/audit_lean.py` audits outputs and emits provenance):

- `spec/RunSpec.lean` (plus optional `spec/RunSpec/*.lean` helpers): Self-contained Lean source files importing shared `MoleCore` from `formal/lean/core/`.
- `source_map.json`: Maps modeled definitions and theorems to pinned `vendor/` file paths and line ranges.
- `artifacts/checkmole.json`: Raw kernel-replay verdict emitted by `checkmole`.
- `artifacts/axiom_audit.json`: Machine-generated audit report recording kernel replay, transitive axioms, and SHA-256 provenance hashes.
- `artifacts/witness.json`: Machine-readable verification summary (`run_id`, `kind`, `status`, `reason`, `entry_module`, `theorems`, `witnesses`, `source_map_valid`, `git_sha`, `params`, `audited_at`, `exit_code`).
- `artifacts/output.log`: Raw `lean` build and `checkmole` output.

For `kind: tlc`, `spec/` + `source_map.json` + native `Makefile` live at the run root (`make -C research/runs/<run_id>` runs SANY + TLC natively; `.agents/skills/tla-verify/scripts/audit_tla.py` audits outputs):

- `spec/`: Frozen `.tla` specification module(s), `.cfg` model file(s), optional `mutation.cfg`, and optional `TraceSpec.tla` / `TraceSpec.cfg`.
- `source_map.json`: Maps modeled state variables, actions, and invariants to pinned `vendor/` file paths and line ranges.
- `artifacts/output.log`: Raw SANY and TLC output including state counts, diameter, and action coverage.
- `artifacts/mutation.log`: Raw TLC output for `mutation.cfg` sabotage check (when `claim_type: "bounded_check"`).
- `artifacts/witness.json`: Machine-readable verification summary (`run_id`, `kind`, `status`, `reason`, `claim_type`, `tlc_mode`, `tlc_exit_code`, state counts, action coverage, mutation result, `violated_property`, `counterexample_file`, `source_map_valid`, `git_sha`, `params`, `audited_at`, `exit_code`).
- `artifacts/counterexample.json`: Structured counterexample trace from TLC `-dumpTrace json` (present whenever `tlc_exit_code` is `11`, `12`, or `13`).

For `kind: foundry`, `spec/` lives at the run root and `artifacts/` contains `artifacts/output.log` and `artifacts/witness.json`.

## Mechanical Validation

Validate frontmatter, `[[wikilinks]]`, and `research/runs/index.md` coverage with:

```bash
uv run .agents/skills/research-curate/scripts/lint_research.py
```
