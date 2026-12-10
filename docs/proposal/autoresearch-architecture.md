# Proposal: Mole Autoresearch System Architecture

## 1. Context and Motivation

The original architecture defined a rigid, two-stage GAN-style pipeline: a lockstep Red/Blue/Middleman loop in Stage 1 (TLA+/TLC plus Docker) followed by deferred promotion to Lean 4 / Veil in Stage 2. In practice, that design creates three structural problems when running frontier models inside the Antigravity CLI (`agy`):

- Rigid upfront choreography and heavy rule guardrails restrict strong agents from exploring freely, following unexpected empirical leads, or deepening an attack or defense line asymmetrically.
- Introducing mandatory staging layers (such as a separate unverified `draft/` buffer) adds bureaucracy without solving quality: empirical Lean 4 and TLC runs showed that once deterministic verification tools are clearly exposed via crisp tool descriptions, frontier models already decide on their own when to invoke Docker, TLA+/TLC, or Lean 4 directly.
- Premature automation before the human-driven research loop stabilizes locks in awkward schemas (such as duplicated `meta.json` alongside `README.md` and `artifacts/witness.json`).

This architecture adopts a **human-in-the-loop, skill-as-tool, two-layer research** model tailored to `agy` CLI: keep the human researcher as the primary driver of exploration and curation, expose deterministic verification engines as modular `.agents/skills/` (ready for later `run_workflow` automation without prompt duplication), and place the anti-slop center of gravity on **deterministic verification gates plus retrospective curation** in `research/runs/index.md` and `research/memory/`.

---

## 2. Core Architectural Principles

- **Human-in-the-Loop First, Automation Later**: The human researcher steers research priorities, reviews empirical/formal evidence, and triggers curation. Automation via `run_workflow` is deferred until the manual research loop is proven clean, while every skill and artifact contract is already compatible with `run_workflow` child agents (`type_name="self"`).
- **Skills as Tools, Rules as Pure Guardrails**: Verification engines (`docker-testbed`, `tla-verify`, `lean4-verify`) and curation (`research-curate`) live in `.agents/skills/` with crisp tool-like descriptions so models autonomously select the right tool on demand. `.agents/rules/` stays strictly reserved for universal, non-negotiable linting and safety guardrails (such as `shell-scripts.md`), avoiding behavioral micromanagement.
- **Dual-Track Deterministic Evidence (Empirical + Formal)**: Writing executable scenarios in the isolated Docker testbed against pinned `hyperlane-monorepo` and `hyperlane-cosmos` code is a first-class source of ground truth, complemented by TLA+/TLC (bounded interleavings, minimal counterexamples, non-deterministic trace validation) and Lean 4 / `MoleCore` (unbounded validator-set laws and impossibility proofs).
- **Two-Layer Progressive-Disclosure State (`research/{runs,memory}`)**: Eliminate redundant `draft/`, `work/`, and `meta.json` layers. Every completed run under `research/runs/<run_id>/` is an immutable engineering demo pairing a concise `README.md` overview (minimal objective YAML frontmatter + path-anchored `[[wikilinks]]` + directory map) and authored inputs at the root (`.env` + `scenario.sh` for Docker; `Makefile` + `spec/` + `source_map.json` for TLC and Lean 4) with machine-owned outputs strictly inside `artifacts/`.
- **Retrospective Curation Over Self-Rating**: Runs do not self-declare `status` or `signal` in `README.md`. Relevance ranking (key runs vs. superseded or low-signal runs) lives exclusively in `research/runs/index.md`, while verified insights compound into atomic wiki notes under `research/memory/{protocol,engineering}/`, mechanically checked by `.agents/skills/research-curate/scripts/lint_research.py`.
- **Decoupled Brain, Knowledge Base, and Sandbox**: The `agy` session (and later `run_workflow` scripts) acts as the orchestration plane, `research/{runs,memory}` acts as durable file-backed state, and the Docker testbed plus native TLC/Lean runners act as isolated, disposable verification sandboxes.

---

## 3. System Topology

```mermaid
flowchart TD
    Human["Human Researcher + Main Session (agy CLI)"] -->|"Orient via index maps"| Maps["research/memory/index.md + research/runs/index.md"]
    Human -->|"Activate on-demand via tool descriptions"| Skills[".agents/skills/ (docker-testbed / tla-verify / lean4-verify)"]
    Skills -->|"Live containers + trace.json"| Docker["Docker Sandbox (Isolated -p mole-run_id, dynamic ports)"]
    Skills -->|"Native Makefile + audit_tla.py"| TLC["TLA+/TLC Auditor (.agents/skills/tla-verify/scripts/audit_tla.py)"]
    Skills -->|"Native Makefile + audit_lean.py"| Lean["Lean 4 Auditor (.agents/skills/lean4-verify/scripts/audit_lean.py)"]
    Docker --> Runs["research/runs/run_id/ (Immutable: README.md + source + artifacts/)"]
    TLC --> Runs
    Lean --> Runs
    Runs -->|"Periodic curation (research-curate skill)"| Curate["Curation + lint_research.py"]
    Curate -->|"Rank key vs. superseded runs"| RunsIndex["research/runs/index.md"]
    Curate -->|"Distill atomic wiki notes"| Memory["research/memory/ (index.md + protocol/ + engineering/)"]
    Memory -->|"Survive /compact and guide next inquiry"| Human
```

---

## 4. Agent Customization Architecture (`AGENTS.md`, `.agents/`)

Workspace customizations enforce a clean separation of concerns aligned with `agy` progressive disclosure:

- **`AGENTS.md` (Thin Map)**: A compact root pointer directing every session to [README.md](../../README.md), [research/memory/index.md](../../research/memory/index.md), [research/runs/index.md](../../research/runs/index.md), [research/README.md](../../research/README.md), and the read-only `vendor/` boundary.
- **`.agents/rules/` (Pure Guardrails & Authoring Linters)**: Contains [shell-scripts.md](../../.agents/rules/shell-scripts.md) (Bash safety and `shellcheck`) and [skill-authoring.md](../../.agents/rules/skill-authoring.md) (concise What+When `SKILL.md` descriptions and RFC 2119 requirement levels). Tool-specific verification manuals and anti-slop redlines live inside their corresponding skills rather than being split across separate rule files.
- **`.agents/skills/` (Capability & Tool Layer)**:
  - `docker-testbed`: Empirical reproduction, live agent log capture, and trace generation on pinned Ethereum PoS and Cosmos PBFT containers.
  - `tla-verify`: Bounded counterexample search, asynchronous interleaving/liveness checks, simulation, and non-deterministic Docker trace validation (`TraceSpec.tla`), including all TLC anti-slop redlines.
  - `lean4-verify`: Unbounded quorum, finality, and impossibility proofs on `formal/lean/core/` (`MoleCore` + `Mathlib4`), including `checkmole` kernel and non-vacuity witness redlines.
  - `research-curate`: Retrospective curation of `research/runs/index.md`, distillation of atomic notes into `research/memory/{protocol,engineering}/`, and mechanical validation via `.agents/skills/research-curate/scripts/lint_research.py`.

Because `run_workflow` child agents spawned with `type_name="self"` inherit the workspace's `<skills>` and `<user_rules>` automatically, future workflow scripts can dispatch focused research or verification tasks without duplicating tool instructions in workflow prompts.

---

## 5. Artifact and Memory Architecture (`research/{runs,memory}`)

The workspace strictly separates reusable infrastructure (`scripts/`, `docker/`, `docker-compose.yml`, `formal/`, read-only `vendor/` submodules) from research state under `research/` (specified in detail in [research/README.md](../../research/README.md)):

- **`research/runs/`**:
  - `runs/index.md`: Curated ledger separating **Key Runs** from **Superseded or Low-Signal Runs** so agents skip noise by default.
  - `runs/<run_id>/`: Immutable engineering demo containing `README.md` (4-field YAML frontmatter `id`, `kind`, `date`, `tags` + concise claim/metrics + path-anchored `[[wikilinks]]` + directory map), authored inputs at root (`.env` + `scenario.sh` for Docker; `Makefile` + `spec/` + `source_map.json` for TLC and Lean 4), and machine-owned `artifacts/` (`runtime.json`/`trace.json`/`addresses/`/`configs/`/`signatures/` for Docker; `witness.json`/`output.log`/`counterexample.json`/`axiom_audit.json` for TLC and Lean 4). Ephemeral scratch lives in `/tmp` or Compose named volumes.
- **`research/memory/`**:
  - `memory/index.md`: Map of content listing all verified topic notes plus a concise trailing `Open Questions` section for unresolved cross-session directions.
  - `memory/protocol/`: Atomic, verified protocol mechanism, flaw, and trade-off notes anchored by `[[runs/<run_id>]]` wikilinks and pinned `vendor/` source lines.
  - `memory/engineering/`: Atomic, verified testbed, Hyperlane v4 agent, and formal-tooling lessons.
- **Mechanical Linting (`lint_research.py`)**: Deterministically checks `README.md` frontmatter schema, `Makefile` dry-run syntax (`make -n`), resolves every path-anchored `[[wikilink]]` inside `research/`, and verifies every run directory appears in `research/runs/index.md`.

---

## 6. Execution Sandbox Architecture (Docker Testbed + Native Formal Runners)

To let agents run experiments with low friction and zero cross-run interference, the execution layer enforces five invariants:

- **Project-Level Concurrency Isolation**: [docker-compose.yml](../../docker-compose.yml) omits hardcoded `container_name` and global network names, isolating every run via `docker compose -p mole-<run_id>`.
- **Dynamic Loopback Host Ports**: Published host ports bind to `127.0.0.1:0:<container_port>` (queried on demand via `docker compose port`), while container-internal endpoints (`http://eth-pos:8545`, `http://cosmos-pbft:26657`) remain fixed so Hyperlane agents require zero protocol modifications.
- **Immutable Upstream Baselines**: `vendor/` submodules mount strictly read-only (`:ro`), container base images pin exact SHA-256 digests in [.env](../../.env), and `cosmos-pbft` runs as non-root `USER foundry`.
- **Native Compose Init DAG & Ephemeral Storage**: Root [docker-compose.yml](../../docker-compose.yml) chains `init-dirs` -> `eth-pos` + `cosmos-pbft` -> `init-eth` (Foundry deploy) -> `init-bridge` (`docker/init_bridge.py`: Cosmos router enroll + 7 Hyperlane configs + `runtime.json`) -> 7 Hyperlane agents via `depends_on: service_completed_successfully`, keeping validator DBs in per-container `/tmp/db` and Foundry caches in Compose named volumes destroyed by `down -v`.
- **Isolated Native Formal Runs & Pure Skill Auditors**: Per-run `Makefile`s invoke native `tla2sany.SANY`/`tlc2.TLC` and `lake`/`lean`/`checkmole` directly with `/tmp` scratch (zero coupling to `.agents/`); `.agents/skills/tla-verify/scripts/audit_tla.py` and `.agents/skills/lean4-verify/scripts/audit_lean.py` act as pure auditors enforcing freshness, `TypeOK`, action coverage, mutation sabotage, 3-axiom replay, witness coupling, and SHA-256 provenance.

---

## 7. Operational Workflow (Step-by-Step Commands)

Running a self-contained Docker experiment from the repository root uses standard `docker compose` commands:

- **Step 1 — Start an isolated testbed**: `docker compose --env-file .env --env-file research/runs/<run_id>/.env up -d --wait` (starts `mole-<run_id>` on dynamic loopback ports, runs `init-dirs`/`init-eth`/`init-bridge`, writes `artifacts/runtime.json`, and brings up all 9 long-lived containers).
- **Step 2 — Run the scenario & capture trace**: `bash research/runs/<run_id>/scenario.sh` (using native `docker compose exec/port`, with `.agents/skills/docker-testbed/scripts/capture_trace.py` invoked by the agent or via `CAPTURE_TRACE_CMD`).
- **Step 3 — Export logs & tear down**: `docker compose --env-file .env --env-file research/runs/<run_id>/.env logs --no-color > research/runs/<run_id>/artifacts/logs/compose.log && docker compose --env-file .env --env-file research/runs/<run_id>/.env down -v`.

Running a TLA+/TLC or Lean 4 verification executes natively via `make -C research/runs/<run_id>`, followed by running `.agents/skills/{tla,lean4}-verify/scripts/audit_{tla,lean}.py` to emit `artifacts/witness.json`, authoring `README.md`, and running `uv run .agents/skills/research-curate/scripts/lint_research.py` after curating `runs/index.md` and `memory/`.

---

## 8. Implementation Milestones

- **Milestone 1 (Completed)**: Git + pinned `vendor/` baseline, isolated Docker testbed, TLA+/TLC and Lean 4 audited runners, and 6 verified baseline runs across empirical, bounded-model, and unbounded-proof tiers.
- **Milestone 2 (Completed)**: Refactored agent configuration into Skill-as-Tool (`.agents/skills/{docker-testbed,tla-verify,lean4-verify,research-curate}` + thin `AGENTS.md` + pure authoring rules `shell-scripts.md` and `skill-authoring.md`), collapsed `research/` into two layers (`runs/` + `memory/`), removed `meta.json` and `draft/`, seeded initial `memory/` wiki notes and `runs/index.md`, and added `scripts/lint_research.py`.
- **Milestone 3 (Current — Human-in-the-Loop Research)**: Drive iterative empirical and formal investigations targeting core Hyperlane Multisig ISM flaws and mitigations across Safety, Liveness, and Accountability (starting from Open Questions in [research/memory/index.md](../../research/memory/index.md)), curating findings via `research-curate`.
- **Milestone 4 (Deferred — Selective Automation)**: Once the manual research and curation loop proves stable, optionally layer `run_workflow` scripts (e.g., parallel multi-tier verification or batch curation) on top of the existing `.agents/skills/` and `research/{runs,memory}` contracts.
