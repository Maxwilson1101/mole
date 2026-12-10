# Validator `reorg_halt` and the Accountability vs. Liveness Dichotomy

## Structural Trade-Off

Once a threshold of validators has signed a pre-reorg checkpoint digest `d1` at checkpoint index `i`, an origin PoS reorganization that replaces index `i` with a conflicting digest `d2 != d1` creates an unavoidable tension under `2 * t > |V| + |byzantine|`:

- **Honest re-signing** breaks **Accountability** by producing two valid conflicting signatures from honest validators at the same index `i` (indistinguishable from Byzantine equivocation without chain-fork context).
- **Refusing to re-sign** preserves **Accountability** (`NoHonestEquivocation`) but prevents reaching quorum `t` on `d2`, breaking **Liveness**.

## Verified Evidence

Preserved on branch `exp/2026-12-10/reorg-baselines` (`d06f201`):

- **Unbounded Proof** (`proofs/Experiments/ReorgBaselines.lean`): Proved `Experiments.ReorgBaselines.reorg_honest_equivocation_or_stall` over arbitrary finite `(V, t)` under `2 * t > |V| + |byzantine|` with an application-coupled non-vacuity witness on `Fin 3, t = 2, byzantine = {}`.
- **Hyperlane v4 Implementation Paths (`reorg_halt`)**: In pinned `hyperlane-monorepo@agents-v4.0.0`, Hyperlane validators choose the halt side of the dichotomy via two concrete code paths in `submit.rs`:
  - `verify_checkpoint` ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1144-L1200)): detects a mismatch against previously signed checkpoint state and triggers a persistent process-wide `reorg_halt`.
  - `sign_and_submit_checkpoint` ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1340-L1413)): refuses conflicting index overwrite and triggers `reorg_halt`.
- **Bounded Refutation** (`specs/HyperlaneReorgHalt.tla`, `specs/RefutationHalt.cfg`, `specs/ConflictOverwriteHalt.cfg`): Refuted `NoBridgePermanentHalt` across both code paths (9-state counterexample in `traces/tla/halt_counterexample.json` and 10-state conflict-overwrite counterexample in `traces/tla/halt_conflict_counterexample.json`) with `cosmosDelivered = {}` (zero phantom deliveries and zero Byzantine validators) while preserving `NoHonestEquivocation`.

## Follow-Up Implication

Because `reorg_halt` halts the validator process globally rather than scoping recovery to the reorged index, supermajority thresholds (`2 * t > n + 1`) are hypothesized to amplify Liveness fragility down to `n - t + 1 < t` premature honest signers, tracked in [[index]].
