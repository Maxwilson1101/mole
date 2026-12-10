# Proposal: Semi-Automated Hyperlane ISM Autoresearch Architecture

> **Status**: `Draft` (supersedes the deferred `5b6b6fa` snapshot; re-baselined on the branch-isolated monorepo starter and empirical verification lessons)

## 1. Problem and Motivation

Mole investigates why Hyperlane's default Multisig Interchain Security Modules (ISMs) and their off-chain Validator/Relayer protocol contract fail to preserve Safety, Liveness, and Accountability under heterogeneous finality between Ethereum PoS and Cosmos PBFT.

Earlier iterations rejected automated loops based on a misdiagnosis: the original design split empirical container testing, TLA+/TLC modeling, and Lean 4 proving into sequential stages and separate Explorer, Draft, and Verifier roles. That artificial tool split fragmented context and let unverified speculation accumulate before checks ran. Subsequent testing of Mole's modular verification skills showed that frontier models already coordinate empirical testbeds, bounded model checking, and unbounded formal proofs cohesively within one problem-solving pass.

With tool cohesion established, step-by-step human-in-the-loop (HITL) execution is now the main bottleneck. Human judgment is essential for selecting research directions and assessing structural significance, whereas manually steering every testbed run, formal audit, and memory update slows iterative investigation.

This proposal defines a **semi-automated research architecture** built on Antigravity's `run_workflow`: human-agent discussion agrees on a direction, and a **single confirmation** dispatches `run_workflow` to execute the full research unit—running experiments, validating evidence, deriving conclusions, and updating `memory/`. Anchored on Hyperlane's **default Multisig ISM baseline**, repeated cycles of discovering ISM flaws, strengthening the ISM, and rediscovering flaws accumulate verified knowledge in `memory/` to uncover Hyperlane's fundamental protocol defects.

---

## 2. System Boundaries and Operating Model

```mermaid
flowchart TD
    Human["Human Researcher + Main Session (Strategic Plane)"] -->|"Read curated insights and open questions"| Memory["memory/ (Flat Verified Knowledge on main)"]
    Human -->|"Single confirmation: direction and scope"| Workflow["run_workflow (Orchestration Plane)"]
    Memory -->|"Inject relevant slices"| Workflow
    Workflow -->|"Dispatch worker(s) in ephemeral workspaces"| Worker["Cohesive Research Worker (Docker + TLA+/TLC + Lean 4)"]
    Worker -->|"Commit candidate ref before workspace exit"| DetGate["Orchestrator-Executed Deterministic Gate"]
    DetGate -->|"Fail"| Halt["Quarantine/Discard Ref & Report Block (Zero memory/ Write)"]
    DetGate -->|"Pass"| SemReview["Fresh-Context Semantic Review (vs. Pinned Upstream)"]
    SemReview -->|"Reject (drift or hidden assumption)"| Halt
    SemReview -->|"Approve (verified, falsified, or inconclusive follow-up)"| Consolidate["Serialized Single-Writer Consolidation on main"]
    Consolidate -->|"Promote verified finding ref"| ExpBranch["Preserved exp/ Branch(es)"]
    Consolidate -->|"Apply lint-checked update"| Memory
    Consolidate -->|"Memory lint fails (revert diff)"| Halt
    Consolidate -->|"Concise decision report"| Human
    Halt -->|"Block report"| Human
```

### Strategic Plane (Human + Main Session)

Between workflow runs, the researcher and persistent Main Session review `memory/`, choose the next objective (a new attack angle from the default ISM baseline, a strengthening and rediscovery probe, or a cross-round root-cause synthesis), and authorize execution with one confirmation.

### Autonomous Execution Plane (`run_workflow`)

Once confirmed, a single `run_workflow` run executes end-to-end without mid-flight user prompts across four macro phases:

1. **Precondition Check and Context Injection**: Rejects dirty `main` working trees up front so new updates cannot collide with unreviewed diffs, then injects targeted slices of `memory/` (verified mechanisms, falsified paths, and open questions) into fresh worker contexts.
2. **Cohesive Execution in Isolation**: Dispatches one or more full-stack workers in ephemeral isolated workspaces. Each worker wields empirical container runs, bounded model checking/trace validation, and unbounded proving together, iterating internally on deterministic tools before committing its output to an isolated **candidate ref** prior to workspace teardown.
   - Parallel fan-out runs orthogonal hypotheses concurrently in separate workspaces and container namespaces.
   - Multi-step `Discover -> Strengthen ISM -> Rediscover` cycles run either across researcher confirmations or, when bounded inside a single workflow (Migration Step 3), as **sequential isolated worker phases** with separate candidate refs, intermediate verification between steps, and a fresh attacker context for `Rediscover` (preventing self-attack confirmation bias and respecting the one-active-testbed-per-branch constraint).
3. **Orchestrator-Executed Dual Verification**: Outside worker control, the orchestrator runs all applicable deterministic validators against the candidate ref (trace validity, model coverage and mutation non-vacuity checks, formal kernel replay and axiom allowlists). Candidate refs that pass enter a fresh-context **semantic review** verifying fidelity against pinned upstream source lines and checking for hidden assumptions or paradigm escapes. External gate rejections allow at most one bounded revision pass—and zero retries for paradigm or scope violations—before failing closed.
4. **Serialized Single-Writer Consolidation**: A single serialized consolidation phase on `main` processes accepted candidate refs per probe:
   - **Verified findings**: Promotes the candidate ref to a preserved `exp/` branch and updates flat `memory/` notes and index references.
   - **Verified falsifications**: Discards the exploratory ref and records why the direction fails in `memory/` without referencing discarded branches.
   - **Inconclusive / unbroken probes**: Discards the unconfirmed ref without writing verified topic notes; may append an orthogonal follow-up to `Open Questions` and report back to the researcher.
   - **Failed probes (in parallel fan-out)**: Quarantines or discards only the failing probe's candidate ref and reports its block alongside any independently passing probes, never letting unverified claims enter `memory/`.
   - If memory integrity checks fail during consolidation, the workflow reverts its working-tree diff on `main` and halts cleanly.

### State Ownership Boundaries

| Surface | Readers | Writers | Mutability / Persistence Rule |
| --- | --- | --- | --- |
| **`main` (non-`memory/` paths)** | Human, Main Session, all workflow agents | Human / explicit workflow-evolution commits only | Read-only to `run_workflow`; keeps default ISM baseline, shared proof libraries, and tooling clean. |
| **`memory/` on `main`** | Human, Main Session, orchestrator, workers | Serialized `Consolidate` step (and Human) | Flat verified notes and open questions; updated only after dual verification and memory integrity checks pass. |
| **Candidate & preserved `exp/` refs** | Orchestrator, reviewers, Human | Workers commit candidate refs; `Consolidate` promotes or discards | Ephemeral workspaces delete on exit; only verified finding refs promote to preserved `exp/` branches. |
| **Pinned upstream baselines** | All agents | Never modified | Strictly read-only ground truth for source citations and container digests. |

---

## 3. Research Progression: From Default ISM Baseline to Fundamental Defects

Iterative ISM strengthening serves as a **scientific probe**, not custom bridge engineering. Starting from Hyperlane's default Multisig ISM, attempting principled mitigations against confirmed flaws, and attacking strengthened configurations separates remediable configuration or composition bugs from irreducible protocol-level defects.

Every completed probe yields one of five epistemic outcomes:

- **Verified Flaw**: Reproducible violation of Safety, Liveness, or Accountability on the default or strengthened ISM (promotes `exp/` branch; updates `memory/`).
- **Verified Falsification**: Attack hypothesis or mitigation direction proven unviable with deterministic evidence (discards exploratory ref; records unviable direction in `memory/`).
- **Mitigable Flaw**: A strengthening within the Multisig ISM paradigm eliminates the targeted violation with bounded non-vacuous or unbounded evidence and no regression on the other two core invariants (promotes `exp/` branch; updates `memory/`).
- **Inconclusive / Unbroken**: Attack finds no violation on a strengthened ISM without positive soundness proof (no verified topic note written; queues an orthogonal follow-up in `Open Questions` such as another invariant or the reverse cross-chain direction).
- **Fundamental Defect Candidate**: All tested admissible strengthenings transfer failure onto another core invariant (`Safety <-> Liveness <-> Accountability`), or an unbounded proof establishes a universal impossibility or lower-bound law over arbitrary validator sets and thresholds (promotes `exp/` branch; elevates root-cause synthesis in `memory/`).

Across confirmations, `memory/` captures three kinds of problem-space knowledge in flat topic notes and open questions: verified attack mechanisms, evaluated mitigations with their failure modes or invariant side-effects (preventing future cycles from repeating defeated patches), and cross-round structural root-cause hypotheses.

Concrete rules for how ISM strengthening evolves across rounds are intentionally left as a pluggable boundary in this proposal (see Section 9).

---

## 4. Core Architectural Invariants

1. **Default ISM Baseline Anchoring**: Every investigation and strengthening lineage MUST trace explicitly back to Hyperlane's default Multisig ISM semantics and pinned upstream protocol baselines.
2. **Tool Cohesion Over Stage Splitting**: Empirical container execution, bounded model checking, and unbounded formal proving MUST remain unified inside each full-stack worker; `run_workflow` orchestrates macro research progression, parallel probes, independent review, and consolidation rather than tool-by-tool handoffs.
3. **Independent Dual Verification Gate**: No claim MAY enter `memory/` without passing orchestrator-executed deterministic verification against committed artifacts and fresh-context semantic review against pinned upstream code. Tooling, audit, or semantic failures MUST fail closed with zero `memory/` mutation.
4. **Durability Before Teardown and Sandbox Isolation**: Workers MUST commit or export candidate artifacts to a named ref before ephemeral workspace deletion. Concurrent or sequential empirical sandboxes MUST run in isolated container project namespaces with dynamic loopback ports and guaranteed cleanup.
5. **Single-Writer `main` Discipline and Clean Precondition**: Parallel workers MUST NOT write to `main` or `memory/`. `run_workflow` MUST require a clean `main` working tree at startup and MUST restrict `main` mutations strictly to serialized, lint-checked `memory/` updates.
6. **Multisig Paradigm Discipline**: Strengthening probes MUST remain within the Multisig ISM paradigm (excluding ZK light clients and consensus-proof bridges) and MUST NOT modify pinned upstream sources.
7. **Reversible Memory Updates**: Experiment artifacts stay isolated on `exp/` branches while workflow-generated `memory/` updates default to a lint-checked, reviewable working-tree diff on `main` for one-step inspection, commit, or revert (with optional automatic `docs(memory):` commits deferred until operational reliability is established).

---

## 5. Non-Goals

- **Unattended Infinite Multi-Round Loops**: Open-ended autonomous exploration across unbounded rounds without human strategic checkpoints is out of scope.
- **Locking In ISM Evolution Rules Now**: Prescribing specific ISM mutation, layering, or reset policies before empirical strengthening runs exist is deferred (Section 9).
- **Tool-Split Pipelines or Unverified Draft Buffers**: Reintroducing separate empirical/TLA+/Lean specialist stages or persistent unverified `draft/` directories is explicitly rejected.
- **Production Custom ISM Maintenance**: Shipping a custom production Hyperlane fork is not an objective; strengthening exists solely to expose protocol-level structural boundaries.
- **Non-Multisig Paradigms**: ZK light clients, external consensus-proof bridges, and edits to pinned upstream repositories remain outside scope.

---

## 6. Alternatives Considered

| Alternative | Concrete Trade-Off | Reason Rejected |
| --- | --- | --- |
| **Keep pure step-by-step HITL** | Maximum human visibility at every tool invocation; zero workflow code to maintain. | Forces manual babysitting of routine verification, auditing, and memory updates after direction is agreed, bottlenecking iterative probe cycles. |
| **Ad-hoc Main Session subagent orchestration (no `run_workflow`)** | Zero workflow scripts to maintain and flexible mid-flight recovery when a probe hits unexpected friction. | LLM-driven orchestration can silently skip independent deterministic audits or semantic review, leaks intermediate exploration into Main Session context, and lacks programmatic fail-closed `memory/` gating and teardown guarantees. |
| **Fully unattended multi-round autoresearch loop** | Zero human intervention across many consecutive cycles (e.g., overnight runs). | High risk of strategic drift, paradigm-escaping defenses, and runaway compute cost before stopping criteria and ISM evolution rules are empirically grounded. |
| **Tool-split stages plus `draft/` buffer (prior `5b6b6fa` design)** | Narrower per-role context scope and built-in separation between hypothesis author and verifier. | Breaks tool cohesion that frontier models already handle well in one pass and accumulates unverified drafts; Mole preserves verification independence instead via orchestrator-executed deterministic gates and fresh-context semantic review. |
| **Scalar single-metric hill-climbing** | Provides a simple numeric score to accept or reject iterations automatically. | Misclassifies structural impossibility boundaries (such as Accountability vs. Liveness trade-offs) as defense failures rather than root-cause discoveries; multi-invariant epistemic classification is required instead. |
| **Deterministic auditors only (no fresh-context semantic review)** | Lower per-run latency and token cost by skipping an extra review pass. | Deterministic checkers validate syntax, schemas, axiom allowlists, and non-vacuity, but cannot catch semantic modeling drift from pinned upstream code or hidden assumptions smuggled into formal specifications. |

---

## 7. Readiness and Exit Criteria

### Readiness Criteria (Before Step 2: Baseline `run_workflow` Implementation)

1. **Verified Concurrent Sandbox Isolation**: Two concurrent empirical testbed runs complete without port, network, or volume collision, and an induced worker failure leaves zero orphaned containers or volumes.
2. **Bidirectional Default ISM Baselines**: Both `Ethereum -> Cosmos` and `Cosmos -> Ethereum` have at least one verified baseline experiment on the default Multisig ISM.
3. **Clean-`main` Startup Guard**: Workflow entry rejects dirty `main` working trees before launching workers.

### Additional Readiness Criterion (Before Step 3: Bounded Strengthening Automation)

4. **Manual Strengthening Reference Cycle and Policy**: At least one complete `Discover -> Strengthen ISM -> Rediscover` cycle has been executed manually across empirical and formal tiers, and the deferred ISM Evolution Policy (Section 9) has been finalized.

### Exit Criteria (Promoting the Semi-Automated Workflow to `Active`)

- **End-to-End Reliability**: At least three consecutive researcher-confirmed directions complete via a single `run_workflow` invocation (isolated candidate ref, all applicable verification tiers, orchestrator-executed deterministic gate, fresh-context semantic review, and lint-clean `memory/` update) with zero mid-flight manual intervention.
- **Dual Negative-Gate Verification**: Both injected failure tests are caught with zero `memory/` mutation—(a) an injected deterministic-audit failure (such as a vacuous check or invalid trace) fails `DetGate`, and (b) an injected semantic-drift case (passing all deterministic tools while contradicting pinned upstream code semantics) is rejected by `SemReview`.
- **Clean Falsification Handling**: At least one verified falsification passes both gates and records the unviable direction in `memory/` without referencing any discarded branch.
- **Observable Memory Compounding**: At least one subsequent researcher-confirmed run explicitly consumes prior `memory/` findings or defeated mitigations in its injected objective to test a cross-invariant interaction, with zero redundant re-discovery of already-documented baseline flaws.

---

## 8. Migration and Rollback Considerations

### Incremental Migration

1. **Sandbox Isolation Hardening**: Parameterize per-run container project namespaces and deterministic failure teardown without altering current HITL ergonomics.
2. **Baseline Single-Confirmation Workflow**: Ship the first `run_workflow` wrapper for single-objective or parallel orthogonal investigations anchored on the default ISM baseline, complete with orchestrator-executed verification, fresh-context semantic review, and serialized `memory/` consolidation.
3. **Pluggable Strengthening Cycle**: Once Readiness Criterion 4 is met, enable bounded sequential `Discover -> Strengthen ISM -> Rediscover` execution inside the same workflow shell.
4. **Optional Auto-Commit Promotion**: After sustained clean runs confirm low false-positive rates, optionally upgrade working-tree `memory/` updates to automatic atomic `docs(memory):` commits on `main`.

### Rollback

- **Per-Run Rollback**: Reverting a flawed workflow run requires a single Git operation on `main` plus deleting any unpromoted candidate ref, leaving prior verified knowledge and preserved `exp/` branches intact.
- **Architectural Rollback**: Because `run_workflow` wraps existing modular skills and verification baselines without altering their contracts, disabling workflow orchestration reverts Mole cleanly to pure HITL operation with zero data migration.

---

## 9. Open Design Questions

- **ISM Evolution Policy (Deferred)**: How strengthening probes should branch, compose, or reset relative to the default ISM baseline, and which protocol layers (configuration and built-in ISM composition, custom on-chain wrappers, or formal-only off-chain agent semantics) are admissible in automated cycles.
- **Root-Cause Synthesis Cadence**: Whether cross-round synthesis into Hyperlane's fundamental defects should update incrementally during every consolidation pass, or execute as a dedicated researcher-triggered synthesis workflow after multiple probe cycles.
