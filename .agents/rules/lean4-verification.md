---
trigger: model_decision
description: Use when authoring, reviewing, or verifying Lean 4 proofs under research/ or formal/lean/.
---

# Lean 4 Verification and Dependency Rules

Explore freely on top of `formal/lean/core/` (`MoleCore`). These lightweight rules govern only two concerns: when to add external Lean dependencies and how to preserve the reproducible, anti-slop verification kernel.

## Core-First Exploration and On-Demand Dependencies

- Default to `formal/lean/core/` (**Lean 4 `v4.35.0` + `Mathlib4 v4.35.0` + `MoleCore`**) running natively via `elan` (no Docker). Use it for unbounded Multisig quorum proofs, Merkle binding, heterogeneous finality safety/liveness/accountability analysis, and impossibility bounds.
- Keep `formal/lean/core/lakefile.toml` minimal and declarative (`lakefile.lean` is forbidden, and `lake update` MUST NOT be run without updating the pinned `Mathlib4` commit and `lean-toolchain` together).
- Introduce **`Veil`** (in a separate sibling workspace `formal/lean/veil/`, never inside `core/`) ONLY when a multi-step asynchronous protocol mitigation has too many transition cases for direct `Mathlib4` induction and genuinely requires SMT-assisted (`cvc5`/`z3`) inductive invariant discharge.
- Introduce **`VCVio`** (in a separate sibling workspace `formal/lean/vcvio/`, never inside `core/`) ONLY when a research claim requires quantitative probabilistic bounds (such as jointly bounding probabilistic PoS reorg failure and cryptographic signature forgery advantage).
- Do NOT introduce ZK/SNARK libraries (`ArkLib`, `CompPoly`) because ZK light-client ISMs are outside Mole's Multisig research scope.

## Reproducible Kernel Bottom Line

- Verify every Lean run through `bash scripts/run_lean.sh --run-id <run_id>`, which compiles `research/runs/<run_id>/artifacts/spec/` into gitignored `work/olean/` and executes the compiled kernel checker `checkmole`.
- Exported proofs MUST contain zero `sorry`, zero `admit`, zero user-declared global `axiom`, zero `native_decide`, and zero `unsafe`/`partial` definitions in specifications or proofs. Pass cryptographic assumptions as explicit `structure` parameters (`MoleCore.Crypto.Assumptions`) rather than global axioms.
- Every verified theorem MUST depend ONLY on the strict 3-axiom allowlist (`propext`, `Classical.choice`, `Quot.sound`) as confirmed by `checkmole` kernel replay.
- Anchor modeled protocol definitions and claims to exact pinned `vendor/` file paths and line ranges in `artifacts/source_map.json`.
- Outside these gates, agents MAY organize helper lemmas, namespaces, and comments freely inside `research/runs/<run_id>/artifacts/spec/`.

## High-Quality Non-Vacuity Witness Rules

Every Lean verification run MUST include at least one `witness_*` theorem audited by `checkmole` (unless explicitly invoking `--no-witness-check` on a pure helper module) to prevent vacuous proofs (`False -> P`). A high-quality witness MUST obey four criteria:

- **Application Coupling**: Instantiate concrete inputs and explicitly invoke the main theorem inside `witness_*` (so Lean's type checker proves the witness inhabits the main theorem's exact hypotheses, and `checkmole` verifies the dependency edge in the compiled kernel term). Dummy witnesses such as `theorem witness_ok : True := trivial` are forbidden and rejected by `checkmole`.
- **Non-Degenerate Domains**: Instantiate realistic multi-validator and multi-message domains matching the threat model (for example `Fin 3` or larger validator sets with `2 <= threshold < n`, at least two distinct messages or roots `m1 != m2`, non-constant `validSig` distinguishing signed from unsigned inputs, and `maxReorgDepth > 0`). Do NOT collapse domains to `Unit`, `Empty`, `threshold = 0`, or constant `True` predicates where `CollisionResistant` or `Unforgeable` holds trivially.
- **Individual Satisfiability for Impossibility Claims**: When proving an impossibility or trade-off (`Not (A /\ B)`), provide separate concrete witnesses proving `A` alone and `B` alone are each achievable within the same model.
- **Constructive Instantiation**: Supply explicit concrete witness terms (`refine`, `use`, constructors) and confirm they pass the same 3-axiom allowlist with zero `sorry` or `native_decide`.
