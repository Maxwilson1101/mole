---
name: lean4-verify
description: >-
  Author and kernel-audit unbounded Lean 4 formal proofs. Use when general
  theorems over arbitrary validator sets or thresholds are needed.
---

# Lean 4 Unbounded Verification Skill

Use the single native Lean 4 Lake project under `proofs/` (`v4.35.0` + `Mathlib4` + `MoleCore` + `checkmole`) to prove unbounded quorum, finality, safety, liveness, and accountability theorems.

## Scope and Dependencies

- Agents SHOULD use this skill when proving general combinatorial laws or impossibility bounds over arbitrary finite validator sets `V` and thresholds `t`.
- Place branch-specific proofs under `proofs/Experiments/<Name>.lean` importing `MoleCore`; promote only reusable foundational definitions/lemmas into `proofs/MoleCore/` on `main`.
- `proofs/lakefile.toml` MUST stay minimal and declarative (`lakefile.lean` MUST NOT exist, and `lake update` MUST NOT be run without updating the pinned `Mathlib4` commit and `lean-toolchain` together).
- Agents MAY introduce `Veil` or `VCVio` only in separate sibling workspaces (never inside `proofs/`) when SMT inductive invariants or quantitative probabilistic bounds genuinely require them.
- Agents MUST NOT introduce ZK/SNARK libraries (`ArkLib`, `CompPoly`), as ZK light-client ISMs are outside Mole's Multisig scope.

## Workflow

1. **Bootstrap Mathlib cache and `checkmole` if missing**:
   ```bash
   bash tools/setup.sh --only lean
   ```

2. **Author proof modules and run native Lake + `checkmole`**:
   - Add `proofs/Experiments/<Name>.lean` (importing `MoleCore`) and anchor modeled definitions/claims to exact `vendor/` paths and line ranges in `proofs/source_map.json`.
   - Build and kernel-replay natively via root `Makefile`:
     ```bash
     make lean ENTRY=Experiments.<Name>
     ```
     (Omit `ENTRY` to build and `checkmole`-replay all `proofs/Experiments/*.lean` modules.)

3. **Audit kernel verdict and SHA-256 provenance with bundled `audit.py`**:
   - Run [scripts/audit.py](./scripts/audit.py) (execute directly; do not load into context unless debugging) to verify freshness, `checkmole` replay, 3-axiom allowlist, witness coupling, and `proofs/source_map.json`, writing `traces/lean/<Name>.axiom_audit.json` and `traces/lean/<Name>.witness.json`:
     ```bash
     uv run .agents/skills/lean4-verify/scripts/audit.py --entry Experiments.<Name>
     ```
   - Exit codes: `0` (accepted), `1` (rejected), `3` (missing artifact/infra fault).

## Redlines

- Exported proofs MUST contain zero `sorry`, zero `admit`, zero user-declared global `axiom`, zero `native_decide`, and zero `unsafe`, `partial`, or `opaque` definitions. Cryptographic assumptions MUST be passed as explicit `structure` parameters (`MoleCore.Crypto.Assumptions`) rather than global axioms.
- Every verified theorem and witness MUST depend only on the strict 3-axiom allowlist (`propext`, `Classical.choice`, `Quot.sound`) confirmed by `checkmole` kernel replay.
- Every proof module MUST include at least one `witness_*` theorem audited by `checkmole` (unless invoking `--no-witness-check` on a pure helper module) satisfying all four non-vacuity criteria:
  1. **Application Coupling**: `witness_*` MUST instantiate concrete inputs and explicitly invoke the main theorem; dummy witnesses (`theorem witness_ok : True := trivial`) MUST NOT be used.
  2. **Non-Degenerate Domains**: Witnesses MUST instantiate realistic multi-validator, multi-message domains (`Fin 3` or larger, `2 <= threshold < n`, distinct digests `m1 != m2`, non-constant `validSig`, `maxReorgDepth > 0`) rather than `Unit`, `Empty`, `threshold = 0`, or constant `True` predicates.
  3. **Individual Satisfiability**: For impossibility theorems (`Not (A /\ B)`), supply separate concrete witnesses showing `A` alone and `B` alone are each satisfiable.
  4. **Constructive Instantiation**: Witnesses MUST supply explicit witness terms passing the same 3-axiom allowlist.

## Gotchas

- `checkmole` replays `MoleCore.*`, `<EntryModule>`, and `<EntryModule>.*`; place any private helper modules for `Experiments.<Name>` under `proofs/Experiments/<Name>/` so `checkmole` includes them in kernel replay.
- Commit `traces/lean/<Name>.checkmole.json`, `.axiom_audit.json`, and `.witness.json` on preserved branches; `.output.log` and `proofs/.lake/` remain gitignored.
