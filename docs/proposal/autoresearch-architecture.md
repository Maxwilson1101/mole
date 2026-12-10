# Proposal: Mole Autoresearch System Architecture

> **Status**: `Deferred` (historical snapshot restored from `5b6b6fa` after the unintended `e460199` overwrite; references to `research/{draft,runs,memory}` and `scripts/` predate the current branch-isolated monorepo starter and will be superseded when Mole enters the `autoresearch` phase)

## 1. Context and Motivation

The original architecture defined a rigid, two-stage GAN-style pipeline: a lockstep Red/Blue/Middleman loop in Stage 1 (TLA+/TLC plus Docker) followed by deferred promotion to Lean 4 / Veil in Stage 2. In practice, that design creates three structural problems when running frontier models inside the Antigravity CLI (`agy`):

- Rigid upfront choreography and heavy guardrails restrict strong agents from exploring freely, following unexpected empirical leads, or deepening an attack or defense line asymmetrically.
- Separating hypothesis generation from verification or deferring formal confirmation to a later stage encourages unverified speculation ("AI slop") to accumulate without collapsing into deterministic evidence.
- Over-emphasizing abstract formal verification while treating Docker execution as a secondary afterthought undervalues the primary engineering insights gained by writing real attack/defense code against pinned Hyperlane contracts and agents and inspecting live execution traces.

This proposal replaces the rigid two-stage model with a **wide-in, strict-out** architecture tailored to `agy` CLI: allow low-friction exploration with a hypothesis buffer, verify claims independently through real code/traces and formal tools, and place the anti-slop center of gravity on **artifact pruning and memory consolidation**.

---

## 2. Core Architectural Principles

- **Trust Strong Agents to Explore**: The system MUST NOT suffocate exploration with rigid turn-by-turn Red/Blue templates or heavy upfront restrictions. Agents MAY pursue offensive analysis, defensive architecture, literature review, cryptographic assumption checks, or direct Docker coding in any productive sequence.
- **Allow a Hypothesis Buffer, Verify Independently**: Exploratory agents MAY record tentative hypotheses and drafts freely in `research/draft/`. One or more independent verification agents MUST evaluate buffered claims using deterministic tools so only confirmed parts become durable experience.
- **Dual-Track Deterministic Evidence (Empirical + Formal)**: Verification MUST NOT rely solely on paper cryptographic reasoning or formal models. Writing executable code in the Docker testbed and collecting live execution traces against pinned `hyperlane-monorepo` and `hyperlane-cosmos` code is a first-class source of deterministic evidence and engineering experience, complemented by formal tools (Foundry invariants/fuzzing, TLA+/TLC, Lean 4 / Veil) whenever a claim requires state-space or unbounded proof.
- **Center of Gravity on Artifact Pruning ("Dreaming")**: Instead of relying on mechanical single-metric hill-climbing ratchets that misclassify impossibility boundaries as failures, the system eliminates slop through periodic **artifact pruning and consolidation**. A dedicated curator subagent distills verified runs and review feedback into compact, high-signal experience files while discarding noise and unverified speculation.
- **Epistemic Compounding via Selective Memory Injection**: Memory MUST NOT function merely as a passive status log or duplicate-attack filter. Its primary purpose is to let the persistent Main Session selectively inject curated experience into Red-oriented and Blue-oriented subagents so both sides deepen their understanding of root protocol flaws, cryptographic assumptions, literature connections, and real testbed behavior—while also protecting the Main Session against `/compact` context loss.
- **Decoupled Brain, Memory, and Sandbox**: Following decoupled agent-system design, the Main Session and `run_workflow` scripts act as the orchestration plane, `research/{draft,runs,memory}` acts as durable file-backed state, and the Docker testbed acts as a stateless, isolated, disposable execution sandbox.

---

## 3. System Topology

```mermaid
flowchart TD
    Lead["Main Session (Persistent Research Lead)"] -->|"Inject selected memory slices"| Explore["Explorer Subagents (Offensive / Defensive / Literature / Coding)"]
    Explore -->|"Write hypotheses and drafts"| Draft["research/draft/ (Hypothesis Buffer)"]
    Lead -->|"Dispatch via run_workflow"| Verify["Independent Verifier Subagents (parallel / pipeline)"]
    Draft --> Verify
    Verify -->|"Write code and capture traces"| Docker["Docker Sandbox (Isolated -p mole-run_id, dynamic ports)"]
    Verify -->|"Check specs and proofs"| Formal["Formal Tools (Foundry / TLC / Lean 4)"]
    Docker --> Runs["research/runs/run_id/ (Fixed Envelope: meta.json, summary.md, artifacts/)"]
    Formal --> Runs
    Runs -->|"Periodic pruning and consolidation"| Curator["Curator / Pruner Subagent (Dreaming)"]
    Curator -->|"Candidate experience updates"| Memory["research/memory/ (Pruned Protocol + Engineering Experience)"]
    Memory -->|"Survive /compact and guide injection"| Lead
```

---

## 4. Roles and Cognitive Objectives

- **Main Session (Research Lead)**: Runs continuously as the central coordinator in `agy` CLI. Decides research focus, selects which slices of `research/memory/` to inject into each `run_workflow` invocation, approves memory consolidation updates, and uses `/compact` freely without losing verified context.
- **Explorer Subagents (Offensive / Red Lens)**: Start from already-broken paradigms and verified empirical traces, extract underlying structural root causes, combine them with cryptographic assumptions and external literature (`search_web`), and formulate sharper hypotheses targeting core protocol flaws.
- **Explorer Subagents (Defensive / Blue Lens)**: Design principled ISM compositions, confirmation policies, or protocol mitigations against verified flaws. When principled defenses inevitably collide with Safety, Liveness, or Accountability trade-offs, Blue exposes the protocol's core structural limits rather than patching symptoms.
- **Independent Verifier Subagents**: Run inside `run_workflow` with isolated context windows so they do not inherit exploratory bias. Each verifier translates a draft claim into a self-contained run under `research/runs/<run_id>/`, executes real Docker scenarios or formal checkers, validates outputs, and records an objective Markdown `summary.md`.
- **Curator / Pruner Subagent**: Periodically reviews accumulated runs in `research/runs/` and verifier critiques. It prunes unverified speculation, dead ends, and verbose logs, and consolidates verified findings into `research/memory/` across two complementary dimensions: **Verified Protocol Insights** (core flaws, root causes, cryptographic/finality boundaries) and **Engineering & Testbed Experience** (real Hyperlane agent quirks, contract wiring rules, trace capture recipes, and environment pitfalls).

---

## 5. Artifact and Memory Architecture (`research/{draft,runs,memory}`)

The workspace MUST strictly separate reusable testbed infrastructure (`scripts/`, `docker/`, `docker-compose.yml`, read-only `vendor/` submodules) from research state under `research/` (specified in detail in [research/README.md](../../research/README.md)):

- `research/draft/`: Unstructured or lightly structured exploration buffer holding hypotheses, attack/defense sketches, and literature notes awaiting independent verification.
- `research/runs/<run_id>/`: Uniform, fixed-structure verification run directory across all tool kinds (`docker_testbed`, `foundry`, `tlc`, `lean4`). Each run MUST contain `meta.json` (machine metadata), Markdown `summary.md` (avoiding premature rigid JSON verdict schemas), the self-contained runnable entry (`scenario.sh` or `spec.*`), durable `artifacts/` (`trace.json`, `endpoints.json`, `addresses/`, `configs/`, `signatures/` for Docker runs), and gitignored ephemeral directories (`work/` and `artifacts/logs/`).
- `research/memory/`: Pruned, high-density experience index (`index.md` and focused topic notes) curated from `research/runs/`. Every memory entry SHOULD cite the exact `research/runs/<run_id>/` evidence and pinned `vendor/` source lines that establish it.

---

## 6. Execution Sandbox Architecture (Tier 1 Docker Testbed)

To let exploration and verification agents write code, run scenarios, and harvest traces with low friction and zero cross-run interference, the Docker layer enforces five invariants:

- **Project-Level Concurrency Isolation**: [docker-compose.yml](../../docker-compose.yml) omits hardcoded `container_name` and global network names, isolating every run via `docker compose -p mole-<run_id>`.
- **Dynamic Loopback Host Ports**: Published host ports bind to `127.0.0.1:0:<container_port>` (resolved automatically into `artifacts/endpoints.json` via `docker compose port`), while container-internal endpoints (`http://eth-pos:8545`, `http://cosmos-pbft:26657`) remain fixed so Hyperlane agents require zero protocol modifications.
- **Immutable Upstream Baselines**: `vendor/` submodules mount strictly read-only (`:ro`), container base images pin exact SHA-256 digests in [.env](../../.env), and `cosmos-pbft` runs as non-root `USER foundry` with live `hypd` logs streamed to stdout/stderr.
- **Composable Profiles and Container Reuse**: Core chains (`eth-pos`, `cosmos-pbft`) start by default (or `eth-pos` alone via `--eth-only`), the 7 Hyperlane agents live under `profiles: ["agents"]` gated by `condition: service_healthy`, Foundry runs under `profiles: ["tools"]`, and scenario scripts execute `cast` and `hypd` inside running containers via `docker compose exec -T` via [lib.sh](../../scripts/lib.sh).
- **Mandatory Run Identity**: [up.sh](../../scripts/up.sh) requires `--run-id <id>`, routing all artifacts into `research/runs/<run_id>/` and keeping temporary build caches and container logs out of Git history.

---

## 7. Orchestration with `agy` CLI Mechanisms

This architecture uses only native `agy` CLI primitives without custom external orchestration servers:

- **Persistent Main Session**: Holds research strategy, invokes `run_workflow`, reviews curated memory diffs, and compresses conversation history with `/compact` when needed.
- **`run_workflow` Verification Script (`workflows/verify.py`, planned)**: Accepts `Args` specifying target draft files, selected memory slices, and run IDs. Uses `parallel()` (with per-item `try/except` wrappers to prevent fail-fast cancellation across independent branches) and strict `agent(..., schema=...)` contracts to drive isolated verifiers against `scripts/up.sh`, self-contained `research/runs/<run_id>/scenario.sh`, and formal tools.
- **`run_workflow` Pruning Script (`workflows/prune.py`, planned)**: Reads recent `research/runs/*/summary.md`, `meta.json`, and `artifacts/trace.json` alongside existing `research/memory/` files, invoking a Curator agent to output a concise candidate update (additions, merges, and removals) for Main Session review.
- **Workspace Rules and Optional Hooks (`.agents/`)**: `.agents/rules/` defines source-pinning and artifact conventions via progressive disclosure; optional `.agents/hooks.json` (`PreToolUse`) MAY guard `vendor/` against accidental edits without restricting agents inside `research/`.

---

## 8. Operational Workflow (Step-by-Step Commands)

Running and inspecting a self-contained Docker verification run requires three plain commands from the repository root:

- **Step 1 — Start an isolated testbed for a run**: `bash scripts/up.sh --run-id <run_id> --eth-reorg-period 0 --cosmos-reorg-period 1` (creates `research/runs/<run_id>/`, starts an isolated Compose project `mole-<run_id>` on random local ports, deploys contracts, and starts all 9 containers).
- **Step 2 — Run the scenario inside the run directory**: `bash research/runs/<run_id>/scenario.sh` (executes the experiment against that run's endpoints, validates `artifacts/trace.json`, saves per-service logs into `artifacts/logs/`, and writes `summary.md` and `meta.json`).
- **Step 3 — Export final logs and tear down containers**: `bash scripts/down.sh --run-id <run_id>` (stops and removes all containers and networks for `mole-<run_id>` cleanly while preserving `research/runs/<run_id>/`).

---

## 9. Next Implementation Milestones

- **Milestone 1 (Completed)**: Git + submodule baseline, Tier 1 isolated Docker testbed, ShellCheck-clean scripts, `research/{draft,runs,memory}` scaffold, and two live-verified baseline runs (`baseline-bidirectional-smoke` and `baseline-reorg-asymmetry`).
- **Milestone 2 (Next)**: Implement the minimal `run_workflow` verification and pruning scripts (`workflows/verify.py` and `workflows/prune.py`) plus a concise `.agents/rules/` contract for artifact pruning and selective memory injection.
- **Milestone 3 (Ongoing Research)**: Seed `research/memory/` from the verified baseline runs, then run iterative exploration -> independent verification -> artifact pruning cycles targeting core Hyperlane ISM flaws across Safety, Liveness, and Accountability.
