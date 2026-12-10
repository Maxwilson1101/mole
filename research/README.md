# Research Artifact Layout

This directory organizes verifiable experiment outputs and curated knowledge into two layers: `runs/` (immutable evidence) and `memory/` (synthesized wiki knowledge).

## Directory Structure

```text
research/
├── README.md
├── runs/
│   ├── index.md              # Curated ledger: Key Runs vs. Superseded / Low-Signal Runs
│   └── <run_id>/             # Immutable once completed
│       ├── summary.md        # Concise overview (frontmatter + outcome + [[wikilinks]] + deep-dive map)
│       ├── scenario.sh | run.sh
│       ├── artifacts/        # Machine-owned durable outputs
│       └── work/             # Ephemeral scratch space (gitignored)
└── memory/
    ├── index.md              # Map of content (verified insights + concise Open Questions)
    ├── protocol/             # Atomic verified protocol mechanism and flaw notes
    └── engineering/          # Atomic verified testbed, agent, and tooling notes
```

## Run Envelope (`runs/<run_id>/`)

Every verification run writes to its own directory under `research/runs/<run_id>/`:

- `summary.md`: The progressive-disclosure interface for humans and agents. Agents read `summary.md` first and open files under `artifacts/` only when implementation or trace details are needed.
  - Starts with minimal, objective YAML frontmatter containing exactly four fields:
    ```yaml
    ---
    id: <run_id>
    kind: docker_testbed | tlc | lean4 | foundry
    date: YYYY-MM-DD
    tags: [tag-1, tag-2]
    ---
    ```
  - Do NOT add self-rating fields (`status`, `signal`) to `summary.md`. Relevance curation (marking a run as key, superseded, or low-signal) lives exclusively in `research/runs/index.md`, keeping completed run directories immutable.
  - Runner scripts MUST NOT overwrite an existing `summary.md`; they write machine outputs strictly under `artifacts/` and may only scaffold `summary.md` when absent.
- `scenario.py` / `scenario.sh` or `run.sh`: Self-contained runnable entrypoint (`scenario.py` or `scenario.sh` for `docker_testbed`, `run.sh` for `tlc`, `lean4`, and `foundry`), keeping `.agents/skills/*/scripts/` and `scripts/` strictly reserved for reusable infrastructure.
- `artifacts/`: Durable machine-generated outputs organized by `kind` (no root `meta.json`).
- `work/`: Ephemeral scratch space (gitignored) for validator databases, Foundry caches, TLC `-metadir` state files (`work/tlc-meta/`), and per-run Lean `.olean` outputs (`work/olean/`).

## Path-Anchored Wikilinks

Cross-references inside `research/` use path-anchored `[[wikilinks]]` relative to `research/` so both Obsidian and CLI agents resolve targets deterministically without searching:

- `[[runs/<run_id>]]` resolves to `research/runs/<run_id>/summary.md`
- `[[memory/protocol/<slug>]]` resolves to `research/memory/protocol/<slug>.md`
- `[[memory/engineering/<slug>]]` resolves to `research/memory/engineering/<slug>.md`
- `[[runs/index]]` and `[[memory/index]]` resolve to `research/runs/index.md` and `research/memory/index.md`

Links to source files outside `research/` (`vendor/`, `formal/`, `scripts/`) or local run files (`./artifacts/...`) use standard relative Markdown links with line anchors where applicable.

## Artifact Layout by Kind

For `kind: docker_testbed`, `artifacts/` uses these paths:

- `artifacts/runtime.json`: Machine runtime metadata (`schema_version`, `run_id`, `kind`, `project_name`, `git_sha`, `params`, `started_at`, `finished_at`, `duration_sec`, `status`, `exit_code`).
- `artifacts/endpoints.json`: Dynamically allocated host loopback RPC/REST/gRPC endpoints for the isolated Compose project.
- `artifacts/addresses/`: Deployed contract and chain metadata (`eth.json`, `cosmos.json`).
- `artifacts/configs/`: Generated Hyperlane v4 Validator and Relayer JSON configs.
- `artifacts/signatures/`: Validator checkpoint signature files collected during the run.
- `artifacts/trace.json`: Structured execution trace validated by `.agents/skills/docker-testbed/scripts/capture_trace.py --validate`.
- `artifacts/logs/`: Plain-text per-service container logs exported via `docker compose logs --no-color` (gitignored).

For `kind: lean4`, `artifacts/` uses these paths (produced and audited by `uv run .agents/skills/lean4-verify/scripts/run_lean.py --run-id <run_id>`):

- `artifacts/spec/`: Self-contained Lean source files (`RunSpec.lean` plus optional helpers) importing shared `MoleCore` from `formal/lean/core/`.
- `artifacts/source_map.json`: Maps modeled definitions and theorems to pinned `vendor/` file paths and line ranges.
- `artifacts/axiom_audit.json`: Machine-generated `checkmole` report recording kernel replay, transitive axioms, and SHA-256 provenance hashes.
- `artifacts/witness.json`: Machine-readable verification and runtime summary (`run_id`, `kind`, `status`, `reason`, `entry_module`, `theorems`, `witnesses`, `source_map_valid`, `git_sha`, `params`, `started_at`, `finished_at`, `duration_sec`, `exit_code`).
- `artifacts/output.log`: Raw `lean` build and `checkmole` output.

For `kind: tlc`, `artifacts/` uses these paths (produced and audited by `uv run .agents/skills/tla-verify/scripts/run_tla.py`):

- `artifacts/spec/`: Frozen `.tla` specification module(s), `.cfg` model file(s), optional `mutation.cfg`, and optional `TraceSpec.tla` / `TraceSpec.cfg`.
- `artifacts/source_map.json`: Maps modeled state variables, actions, and invariants to pinned `vendor/` file paths and line ranges.
- `artifacts/output.log`: Raw SANY and TLC output including state counts, diameter, and action coverage.
- `artifacts/witness.json`: Machine-readable verification and runtime summary (`run_id`, `kind`, `status`, `reason`, `claim_type`, `tlc_mode`, `tlc_exit_code`, state counts, action coverage, mutation result, `violated_property`, `counterexample_file`, `source_map_valid`, `git_sha`, `params`, `started_at`, `finished_at`, `duration_sec`, `exit_code`).
- `artifacts/counterexample.json`: Structured counterexample trace from TLC `-dumpTrace json` (present whenever `tlc_exit_code` is `11`, `12`, or `13`).

For `kind: foundry`, `artifacts/` should contain `artifacts/spec/`, `artifacts/output.log`, and `artifacts/witness.json`.

## Mechanical Validation

Validate frontmatter, `[[wikilinks]]`, and `research/runs/index.md` coverage with:

```bash
uv run .agents/skills/research-curate/scripts/lint_research.py
```
