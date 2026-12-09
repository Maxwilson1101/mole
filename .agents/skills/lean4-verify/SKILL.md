---
name: lean4-verify
description: >-
  Use when authoring, reviewing, or verifying unbounded Lean 4 proofs over
  arbitrary finite validator sets V and thresholds t, impossibility bounds, or
  combinatorial finality laws on top of formal/lean/core/ (MoleCore + Mathlib4).
  Prefer tla-verify for bounded interleaving/counterexample search and
  docker-testbed for live runtime behavior.
---

# Lean 4 Unbounded Verification Skill

Use Lean 4 (`v4.35.0` + `Mathlib4 v4.35.0` + `MoleCore`) natively via `elan` to establish unbounded quorum, finality, safety, liveness, and accountability theorems audited by the compiled `checkmole` kernel checker.

## Workspace and Dependency Policy

- Default to `formal/lean/core/` (`MoleCore`). Keep `formal/lean/core/lakefile.toml` minimal and declarative (`lakefile.lean` is forbidden; do not run `lake update` without updating the pinned `Mathlib4` commit and `lean-toolchain` together).
- Introduce `Veil` (in a sibling workspace `formal/lean/veil/`, never inside `core/`) only when a multi-step asynchronous protocol mitigation has too many transition cases for direct `Mathlib4` induction and genuinely requires SMT-assisted (`cvc5`/`z3`) inductive invariant discharge.
- Introduce `VCVio` (in a sibling workspace `formal/lean/vcvio/`, never inside `core/`) only when a claim requires quantitative probabilistic bounds (e.g., jointly bounding probabilistic PoS reorg failure and signature forgery advantage).
- Do not introduce ZK/SNARK libraries (`ArkLib`, `CompPoly`); ZK light-client ISMs are outside Mole's Multisig scope.

## Workflow

1. **Bootstrap Mathlib cache once if missing**:
   ```bash
   bash scripts/setup_lean.sh
   ```

2. **Author per-run specification and provenance map**:
   - Write self-contained Lean files under `research/runs/<run_id>/artifacts/spec/` with entry module `RunSpec.lean` (plus optional helper modules). Outside the verification gates below, organize helper lemmas, namespaces, and comments freely.
   - Write `research/runs/<run_id>/artifacts/source_map.json` anchoring modeled definitions and claims to exact `vendor/` file paths and line ranges.
   - Add a self-contained `research/runs/<run_id>/run.sh` wrapper calling `scripts/run_lean.sh`.

3. **Compile and kernel-audit**:
   ```bash
   bash scripts/run_lean.sh --run-id <run_id> --entry RunSpec
   ```
   - Compiles into gitignored `work/olean/` and executes `checkmole` against the entry module.
   - Writes machine outputs exclusively under `artifacts/` (`witness.json`, `axiom_audit.json`, `output.log`). Scaffolds `summary.md` only if missing and never overwrites an existing `summary.md`.
   - Exit codes: `0` (accepted), `1` (rejected), `3` (infra fault).

4. **Author `research/runs/<run_id>/summary.md`**:
   - Include YAML frontmatter (`id`, `kind: lean4`, `date`, `tags`), claim and scope, proved theorems and non-vacuity witnesses, path-anchored `[[wikilinks]]`, and a deep-dive pointer table to `artifacts/` and `vendor/`.

## Kernel and Non-Vacuity Redlines

- **Zero Escape Hatches**: Exported proofs must contain zero `sorry`, zero `admit`, zero user-declared global `axiom`, zero `native_decide`, and zero `unsafe`/`partial` definitions. Pass cryptographic assumptions as explicit `structure` parameters (`MoleCore.Crypto.Assumptions`) rather than global axioms.
- **Strict 3-Axiom Allowlist**: Every verified theorem and witness must depend only on `propext`, `Classical.choice`, and `Quot.sound` as confirmed by `checkmole` kernel replay.
- **High-Quality Non-Vacuity Witnesses**: Every run must include at least one `witness_*` theorem audited by `checkmole` (unless invoking `--no-witness-check` on a pure helper module) meeting four criteria:
  1. **Application Coupling**: Instantiate concrete inputs and explicitly invoke the main theorem inside `witness_*` so Lean's type checker and `checkmole` verify the dependency edge (dummy `theorem witness_ok : True := trivial` is rejected).
  2. **Non-Degenerate Domains**: Instantiate realistic multi-validator, multi-message domains matching the threat model (e.g., `Fin 3` or larger with `2 <= threshold < n`, distinct digests `m1 != m2`, non-constant `validSig`, `maxReorgDepth > 0`); do not collapse to `Unit`, `Empty`, `threshold = 0`, or constant `True` predicates.
  3. **Individual Satisfiability for Impossibility Claims**: When proving `Not (A /\ B)`, supply separate concrete witnesses showing `A` alone and `B` alone are each satisfiable in the same model.
  4. **Constructive Instantiation**: Supply explicit concrete witness terms (`refine`, `use`, constructors) passing the same 3-axiom allowlist.
