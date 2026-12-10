---
name: lean4-verify
description: >-
  Author and kernel-audit unbounded Lean 4 formal proofs. Use when general
  theorems over arbitrary validator sets or thresholds are needed.
---

# Lean 4 Unbounded Verification Skill

Use Lean 4 (`v4.35.0` + `Mathlib4 v4.35.0` + `MoleCore`) natively via `elan` under `formal/lean/core/` to prove unbounded quorum, finality, safety, liveness, and accountability theorems audited by the compiled `checkmole` kernel checker.

## Scope and Dependencies

- Agents SHOULD use this skill when proving general combinatorial laws or impossibility bounds over arbitrary finite validator sets `V` and thresholds `t`; use `tla-verify` for bounded interleaving/counterexample search and `docker-testbed` for live runtime verification.
- Proofs SHOULD default to `formal/lean/core/` (`MoleCore` + `Mathlib4`). `formal/lean/core/lakefile.toml` MUST stay minimal and declarative (`lakefile.lean` MUST NOT exist, and `lake update` MUST NOT be run without updating the pinned `Mathlib4` commit and `lean-toolchain` together).
- Agents MAY introduce `Veil` in a separate sibling workspace (`formal/lean/veil/`, never inside `core/`) only when a multi-step asynchronous mitigation genuinely requires SMT-assisted (`cvc5`/`z3`) inductive invariant discharge.
- Agents MAY introduce `VCVio` in a separate sibling workspace (`formal/lean/vcvio/`, never inside `core/`) only when a claim requires quantitative probabilistic bounds.
- Agents MUST NOT introduce ZK/SNARK libraries (`ArkLib`, `CompPoly`), as ZK light-client ISMs are outside Mole's Multisig scope.

## Workflow

1. **Bootstrap Mathlib cache if missing**:
   ```bash
   bash scripts/setup.sh --only lean
   ```

2. **Author per-run specification and provenance map**:
   - Place self-contained Lean modules under `research/runs/<run_id>/artifacts/spec/` with entry module `RunSpec.lean` and add a self-contained `research/runs/<run_id>/run.sh` calling `.agents/skills/lean4-verify/scripts/run_lean.py`. Outside verification gates, agents MAY organize helper lemmas, namespaces, and comments freely.
   - Anchor modeled definitions and claims to exact pinned `vendor/` file paths and line ranges in `research/runs/<run_id>/artifacts/source_map.json`.

3. **Compile and kernel-audit**:
   ```bash
   uv run .agents/skills/lean4-verify/scripts/run_lean.py --run-id <run_id> --entry RunSpec
   ```
   - `run_lean.py` compiles into gitignored `work/olean/`, executes `checkmole`, writes machine outputs exclusively under `artifacts/` (`witness.json`, `axiom_audit.json`, `output.log`), and MUST NOT overwrite an existing `summary.md`.
   - Exit codes: `0` (accepted), `1` (rejected), `3` (infra fault).

4. **Author `research/runs/<run_id>/summary.md`**:
   - `summary.md` MUST use the four-field YAML frontmatter (`id`, `kind: lean4`, `date`, `tags`) without `status` or `signal`.
   - `summary.md` SHOULD summarize proved theorems, non-vacuity witnesses, path-anchored `[[wikilinks]]`, and a deep-dive pointer table into `artifacts/` and `vendor/`.

## Redlines

- Exported proofs MUST contain zero `sorry`, zero `admit`, zero user-declared global `axiom`, zero `native_decide`, and zero `unsafe` or `partial` definitions. Cryptographic assumptions MUST be passed as explicit `structure` parameters (`MoleCore.Crypto.Assumptions`) rather than global axioms.
- Every verified theorem and witness MUST depend only on the strict 3-axiom allowlist (`propext`, `Classical.choice`, `Quot.sound`) confirmed by `checkmole` kernel replay.
- Every run MUST include at least one `witness_*` theorem audited by `checkmole` (unless invoking `--no-witness-check` on a pure helper module) satisfying all four non-vacuity criteria:
  1. **Application Coupling**: `witness_*` MUST instantiate concrete inputs and explicitly invoke the main theorem so the kernel verifies the dependency edge; dummy witnesses such as `theorem witness_ok : True := trivial` MUST NOT be used.
  2. **Non-Degenerate Domains**: Witnesses MUST instantiate realistic multi-validator, multi-message domains matching the threat model (e.g., `Fin 3` or larger with `2 <= threshold < n`, distinct digests `m1 != m2`, non-constant `validSig`, `maxReorgDepth > 0`) and MUST NOT collapse domains to `Unit`, `Empty`, `threshold = 0`, or constant `True` predicates.
  3. **Individual Satisfiability**: When proving an impossibility (`Not (A /\ B)`), the run MUST supply separate concrete witnesses proving `A` alone and `B` alone are each satisfiable in the same model.
  4. **Constructive Instantiation**: Witnesses MUST supply explicit concrete witness terms (`refine`, `use`, constructors) passing the same 3-axiom allowlist.
