# Research Artifact Layout

This directory organizes exploratory drafts, verifiable run artifacts, and pruned experience into three layers.

## Directory Structure

- `draft/`: Stores exploratory notes, literature excerpts, and unverified hypotheses awaiting verification.
- `runs/<run_id>/`: Stores immutable, fixed-structure verification run outputs from Docker empirical testbeds and formal verification tools.
- `memory/`: Stores pruned, high-signal engineering lessons and verified protocol insights curated from `runs/`.

## Fixed Run Envelope (`runs/<run_id>/`)

Every verification run MUST write to a dedicated directory under `research/runs/<run_id>/` using the following layout:

- `scenario.sh` or `run.sh`: MUST reside inside `runs/<run_id>/` as the self-contained runnable entrypoint (`scenario.sh` for `docker_testbed`, `run.sh` for `tlc`, `lean4`, and `foundry`), keeping `scripts/` strictly reserved for reusable infrastructure.
- `meta.json`: MUST contain minimal machine-readable metadata (`schema_version`, `run_id`, `tool_kind`, `draft_ref`, `project_name`, `git_sha`, `params`, `started_at`, `finished_at`, `duration_sec`, `status`, `exit_code`) and SHOULD record `upstream_run_refs` when lifting findings across tiers.
- `summary.md`: MUST record a concise Markdown report covering the claim, pinned `vendor/` citations, observed outcome, key metrics, error hints (if any), and relative links to files in `artifacts/`.
- `artifacts/`: MUST store durable outputs organized by `tool_kind`.
- `work/`: Ephemeral scratch space (gitignored) for validator databases, Foundry compilation caches, TLC `-metadir` state files (`work/tlc-meta/`), and per-run Lean `.olean` outputs (`work/olean/`).

## Artifact Layout by Tool Kind

For `tool_kind: "docker_testbed"`, `artifacts/` MUST use these standard paths:

- `artifacts/endpoints.json`: Dynamically allocated host loopback RPC/REST/gRPC endpoints for the isolated Compose project.
- `artifacts/addresses/`: Deployed contract and chain metadata (`eth.json`, `cosmos.json`).
- `artifacts/configs/`: Generated Hyperlane v4 Validator and Relayer JSON configs.
- `artifacts/signatures/`: Validator checkpoint signature files collected during the run.
- `artifacts/trace.json`: Structured execution trace validated by `scripts/capture_trace.py --validate`.
- `artifacts/logs/`: Plain-text per-service container logs exported via `docker compose logs --no-color` (gitignored; kept locally on disk for inspection and pruning).

For `tool_kind: "lean4"`, `artifacts/` MUST use these standard paths (produced and audited by `scripts/run_lean.sh --run-id <run_id>`):

- `artifacts/spec/`: Self-contained Lean source files (`RunSpec.lean` entry module plus any optional helper modules under `artifacts/spec/`) importing shared `MoleCore` from `formal/lean/core/`.
- `artifacts/source_map.json`: Maps modeled definitions and theorems to pinned `vendor/` file paths and line ranges (and upstream `docker_testbed` `run_id` when applicable).
- `artifacts/axiom_audit.json`: Machine-generated `checkmole` report recording kernel replay result, exact transitive axioms for every theorem and witness, and SHA-256 hashes of `lean-toolchain`, `lake-manifest.json`, `MoleCore`, `checkmole`, and `artifacts/spec/`.
- `artifacts/witness.json`: Machine-readable verification summary (`status`, `reason`, `entry_module`, `theorems`, `witnesses`, `witness_coupled`, `source_map_valid`).
- `artifacts/output.log`: Raw `lean` build and `checkmole` output.

For `tool_kind: "tlc"`, `artifacts/` MUST use these standard paths (produced and audited by `scripts/run_tla.sh` using `formal/tla/tla2tools.jar` and `formal/tla/CommunityModules-deps.jar`):

- `artifacts/spec/`: Frozen `.tla` specification module(s), `.cfg` model file(s), optional `mutation.cfg` (non-vacuity sabotage config), and optional `TraceSpec.tla` / `TraceSpec.cfg` (non-deterministic Docker trace validation).
- `artifacts/source_map.json`: Maps modeled state variables, actions, and invariants to pinned `vendor/` file paths and line ranges (and upstream `docker_testbed` `run_id` when applicable).
- `artifacts/output.log`: Raw SANY (`tla2sany.SANY`) and TLC (`tlc2.TLC`) output, including state counts, diameter, simulation stats, and action coverage statistics.
- `artifacts/witness.json`: Machine-readable verification summary (`status`, `reason`, `claim_type`, `tlc_mode`, `tlc_exit_code`, `states_generated`, `distinct_states`, `diameter`, `zero_coverage_actions`, `mutation_check_passed`, `violated_property`, `counterexample_file`, `source_map_valid`).
- `artifacts/counterexample.json`: Structured counterexample trace produced by TLC `-dumpTrace json` (MUST be present whenever `tlc_exit_code` is `11`, `12`, or `13`).

For `tool_kind: "foundry"`, `artifacts/` SHOULD contain:

- `artifacts/spec/`: Exact Solidity test contract or invariant suite verified.
- `artifacts/output.log`: Raw `forge test` output.
- `artifacts/witness.json`: Structured counterexample call sequence or fuzzing statistics.
