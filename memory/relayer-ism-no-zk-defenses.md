# No-ZK Relayer and ISM Defenses Under Reorg Asymmetry

Evaluation of `Relayer + ISM` mitigations when origin validators remain unchanged and sign prematurely (`reorgPeriod < maxReorgDepth`) without ZK light-client finality proofs on the destination chain, preserved on `exp/2026-12-10/reorg-baselines` (`d06f201`).

## Direct Corollaries of Baseline Results

Three consequences follow immediately from [[reorg-finality-asymmetry]]:

- **Honest Relayer-Only Delay (Falsified)**: Adding origin confirmation delays and `reorg_flag` refusal to honest relayers ([base_builder.rs](../vendor/hyperlane-monorepo/rust/main/agents/relayer/src/msg/metadata/base_builder.rs#L474-L538)) over stateless permissionless Multisig ISMs yields zero adversarial Safety: third-party relayers can submit public pre-reorg signatures immediately or via delayed post-reorg stale-signature replay.
- **`TrustedRelayerIsm` `1-of-1` Trust Collapse**: Composing [AbstractAggregationIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/aggregation/AbstractAggregationIsm.sol#L44-L68) with [TrustedRelayerIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/TrustedRelayerIsm.sol#L31-L36) gates execution on one designated relayer key; compromising that key collapses effective Safety from `t-of-n` validators to `1-of-1` with zero Byzantine validators.
- **Validator-Side `reorg_halt` Incurability**: Because `reorg_halt` is triggered locally on the origin validator upon a conflicting reorg, no `Relayer + ISM` redesign prevents permanent bridge halts under `2 * t > |V| + |byzantine|` even when `cosmosDelivered = {}`.

## Verified Destination-Enforced Defenses and Failure Boundaries

- **Permissioned Relayer Gate (`AggregationIsm(MultisigISM, TrustedRelayerISM)`)** (`specs/RelayerGateIsm.tla`): When the designated relayer is honest and enforces `RelayerFinalityDelay >= MaxReorgDepth` under a monotonic finalized floor, `DefenseTrustedGate` passes (`433,986` distinct states under `ReorgPeriod = 0, RelayerFinalityDelay = 2`; `NoPhantomDelivery`, `NoHonestEquivocation`), and 1-block sabotage `MutationTrustedGate` restores the safety violation (`exit=12`). This trades away permissionless relaying and introduces `1-of-1` relayer trust.
- **Destination-Anchored Optimistic Timelock + Watcher Veto** (`specs/OptimisticTimelockIsm.tla`): Extending [TimelockRouter.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/routing/TimelockRouter.sol#L1-L120) and [PausableIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/PausableIsm.sol#L28-L41) into `AggregationIsm(MultisigISM, TimelockISM, VetoISM)` sets `readyAt = stagedAt + ChallengeWindow`.
  - **Bounded Synchrony Pass**: `DefenseTimelockSync` passes (`9,911,980` distinct states under `MaxReorgs = 1, ChallengeWindow = 3, WatcherDelay = 1`), defeating both pre-reorg staging and post-reorg stale-signature replay when `reorgLag + WatcherDelay < ChallengeWindow`; 1-tick sabotage `MutationTimelockShort` fails (`exit=12`).
  - **Censorship / Synchrony Failure**: `RefutationTimelockCensored` (`12-state`, `traces/tla/timelock_censored_counterexample.json`) shows delaying or censoring watcher vetoes past `ChallengeWindow` restores phantom execution.
  - **Multi-Reorg Finality Stall**: `RefutationTimelockMultiReorg` (`12-state`, `traces/tla/timelock_multireorg_counterexample.json`) shows that even with a monotonic Casper-FFG `FinalizedHeight` floor and an uncensored synchronous watcher, `MaxReorgs = 2` stalls finality advancement and pushes `erasedAt - stagedAt` past fixed `ChallengeWindow = 3`.
- **Unbounded Lean 4 Proofs** (`proofs/Experiments/ReorgBaselines.lean`, `checkmole` 3-axiom clean): Proved `optimistic_timelock_safety_under_synchrony`, `optimistic_timelock_fails_when_synchrony_or_lag_breaks`, and application-coupled witness `witness_optimistic_timelock_sync_and_breach` covering both pre-reorg staging and post-reorg stale-signature replay.

## Follow-Up Implications

Design extensions tracked in [[index]] include `k-of-m` relayer finality-committee gates, veto griefing/censorship bounds, and validator checkpoint anchoring that avoids process-wide `reorg_halt`.
