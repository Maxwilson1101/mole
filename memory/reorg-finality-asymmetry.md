# Reorg Finality Asymmetry: Phantom Execution and Validator `reorg_halt`

Baseline failure characterization across heterogeneous finality (`Ethereum PoS -> Cosmos / CometBFT`), preserved on `exp/2026-12-10/reorg-baselines` (`d06f201`).

## 1. Safety: Phantom Execution Under `reorgPeriod < reorgDepth`

Hyperlane's default Multisig ISMs ([merkle_root_multisig.go](../vendor/hyperlane-cosmos/x/core/01_interchain_security/types/merkle_root_multisig.go#L23-L36), [AbstractMultisigIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol#L95-L123)) verify only a stateless threshold of validator signatures over a checkpoint root or message ID without checking origin canonical finality. When origin finality lags behind an instantly final destination and `reorgPeriod < reorgDepth`, validators sign an unfinalized origin checkpoint, a relayer delivers it irreversibly on Cosmos, and an origin PoS reorganization erases the dispatch transaction—leaving unbacked synthetic assets permanently minted.

- **Empirical Docker Baseline** (`testbed/scenario.sh`, `traces/trace.json`): On pinned `hyperlane-monorepo@agents-v4.0.0` and `hyperlane-cosmos@v1.1.0` (`eth_reorg_period = 0`), Cosmos minted `+777777` synthetic tokens irreversibly before `anvil_reorg(depth=4)` erased the Ethereum dispatch (`eth_getTransactionReceipt = null`, `PHANTOM_SAFETY_VIOLATION`).
- **Bounded Model & Trace Validation** (`specs/TraceSpec.tla`, `specs/HyperlaneReorgAsymmetry.tla`, `specs/Refutation.cfg`): `TraceSpec.tla` validated all 6 events of `traces/trace.json` non-deterministically; `Refutation.cfg` produced a 7-state BFS counterexample violating `NoPhantomDelivery` (`traces/tla/asymmetry_counterexample.json`).
- **Guarded Finalized-Floor Boundary** (`specs/DefenseGuarded.cfg`, `specs/SimulateDeep.cfg`, `specs/mutation.cfg`): Bounded BFS (`12,940` distinct states) and random simulation (`1,000` traces, depth `30`) verified that `ReorgPeriod >= MaxReorgDepth` prevents `NoPhantomDelivery` **only given** a monotonic Casper-FFG-style finalized floor (`FinalizedHeight`). Sabotaging `ReorgPeriod` by one block (`mutation.cfg`, `ReorgPeriod = 1 < MaxReorgDepth = 2`) restores the `NoPhantomDelivery` violation (`exit=12`).
- **Unbounded Lean 4 Proof** (`proofs/Experiments/ReorgBaselines.lean`): Proved `Experiments.ReorgBaselines.phantom_execution_when_reorg_exceeds_period` for arbitrary finite validator sets `V` and thresholds `t` whenever `reorgPeriod < maxReorgDepth` (`checkmole` 3-axiom clean, application-coupled witness on `Fin 3, t = 2`).

## 2. Accountability vs. Liveness: Validator `reorg_halt`

Once `t` validators sign a pre-reorg checkpoint digest `d1` at index `i`, an origin PoS reorg replacing index `i` with `d2 != d1` forces an unavoidable dichotomy under `2 * t > |V| + |byzantine|`:

- **Honest re-signing** breaks **Accountability** (`NoHonestEquivocation`) by producing conflicting signatures from honest validators at index `i` (indistinguishable from Byzantine equivocation without fork context).
- **Refusing to re-sign** preserves **Accountability** but blocks quorum `t` on `d2`, breaking **Liveness**.

- **Unbounded Lean 4 Proof** (`proofs/Experiments/ReorgBaselines.lean`): Proved `Experiments.ReorgBaselines.reorg_honest_equivocation_or_stall` over arbitrary finite `(V, t)` under `2 * t > |V| + |byzantine|` with a non-vacuity witness on `Fin 3, t = 2, byzantine = {}`.
- **Hyperlane v4 `reorg_halt` Dual Paths** ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs)): Pinned `hyperlane-monorepo@agents-v4.0.0` chooses halt over equivocation via two code paths that freeze the entire validator process:
  - `verify_checkpoint` ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1144-L1200)): detects mismatch against previously signed checkpoint state and triggers persistent `reorg_halt`.
  - `sign_and_submit_checkpoint` ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1340-L1413)): refuses conflicting index overwrite and triggers `reorg_halt`.
- **Bounded Refutations** (`specs/HyperlaneReorgHalt.tla`, `specs/RefutationHalt.cfg`, `specs/ConflictOverwriteHalt.cfg`): Both paths refute `NoBridgePermanentHalt` (9-state `traces/tla/halt_counterexample.json` and 10-state `traces/tla/halt_conflict_counterexample.json`) with `cosmosDelivered = {}` (zero phantom deliveries, zero Byzantine validators) while preserving `NoHonestEquivocation`.

## Open Boundaries

Chained short reorgs without a monotonic `FinalizedHeight` floor and supermajority `n - t + 1 < t` liveness amplification from process-wide `reorg_halt` remain tracked in [[index]].
