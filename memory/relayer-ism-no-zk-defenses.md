# No-ZK Relayer and ISM Defenses Under Reorg Asymmetry

Assuming origin validators remain unchanged and sign prematurely (`reorgPeriod < maxReorgDepth`) without ZK light-client finality proofs on the destination chain, `Relayer + ISM` mitigations divide into direct structural corollaries of the baseline results and two bounded/unbounded destination-enforced architectures.

## Direct Corollaries of Baseline Results

No separate duplicated proofs are required for three immediate consequences of [[phantom-execution-reorg-asymmetry]] and [[reorg-halt-liveness-accountability]]:

- **Honest Relayer-Only Delay (Falsified)**: Adding origin confirmation delays and `reorg_flag` refusal to honest relayers ([base_builder.rs](../vendor/hyperlane-monorepo/rust/main/agents/relayer/src/msg/metadata/base_builder.rs#L474-L538)) while keeping destination Multisig ISMs stateless and permissionless ([merkle_root_multisig.go](../vendor/hyperlane-cosmos/x/core/01_interchain_security/types/merkle_root_multisig.go#L23-L36), [AbstractMultisigIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol#L95-L123)) yields **zero adversarial Safety**. Because pre-reorg signatures are public and accepted permissionlessly, any third-party relayer can deliver them directly—either before the reorg or via delayed post-reorg stale-signature replay.
- **`TrustedRelayerIsm` `1-of-1` Trust Collapse**: Composing [AbstractAggregationIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/aggregation/AbstractAggregationIsm.sol#L44-L68) with [TrustedRelayerIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/TrustedRelayerIsm.sol#L31-L36) gates execution on a single designated relayer key; compromising that single key removes the confirmation gate and collapses effective Safety from `t-of-n` validators to `1-of-1` with zero Byzantine validators.
- **Validator-Side `reorg_halt` Incurability**: Because `reorg_halt` ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1144-L1200)) is triggered locally by premature origin validator signing prior to a conflicting reorg, no `Relayer + ISM` redesign prevents permanent bridge halts under `2 * t > |V| + |byzantine|` even when destination `NoPhantomDelivery` holds (`cosmosDelivered = {}`).

## Destination-Enforced Architectures and Boundaries

- **Permissioned Relayer Gate (`AggregationIsm(MultisigISM, TrustedRelayerISM)`)**: When the designated relayer is honest and enforces `RelayerFinalityDelay >= MaxReorgDepth` under a monotonic finalized floor, destination `NoPhantomDelivery` is restored at the cost of permissionless transport and `1-of-1` relayer trust.
- **Destination-Anchored Optimistic Timelock + Per-Message Watcher Veto**: Extending [TimelockRouter.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/routing/TimelockRouter.sol#L1-L120) and [PausableIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/PausableIsm.sol#L28-L41) into `AggregationIsm(MultisigISM, TimelockISM, VetoISM)` anchors execution to destination staging time (`readyAt = stagedAt + ChallengeWindow`). Under a single bounded reorg (`MaxReorgs = 1`) and a synchronous, uncensored 1-of-N watcher with `reorgLag + WatcherDelay < ChallengeWindow`, it preserves destination Safety against both pre-reorg staging and post-reorg stale-signature replay. Two sharp failure boundaries remain:
  1. **Destination censorship / synchrony loss**: Delaying or censoring watcher vetoes past `ChallengeWindow` restores phantom execution.
  2. **Multi-reorg finality stall**: Even with a monotonic Casper-FFG `FinalizedHeight` floor and an uncensored synchronous watcher, repeated shallow reorgs (`MaxReorgs >= 2`) stall finality advancement and stretch `erasedAt - stagedAt` past any fixed `ChallengeWindow` sized only for a single reorg.

## Consolidated Verified Evidence

Preserved on branch `exp/2026-12-10/reorg-baselines` (`d06f201`):

- **Permissioned Gate TLC Check** (`specs/RelayerGateIsm.tla`):
  - `DefenseTrustedGate`: `433,986` distinct states passed under `ReorgPeriod = 0, RelayerFinalityDelay = 2` (`NoPhantomDelivery`, `NoHonestEquivocation`), paired with 1-block sabotage `MutationTrustedGate` (`exit = 12`).
- **Optimistic Timelock TLC Checks** (`specs/OptimisticTimelockIsm.tla`):
  - `DefenseTimelockSync`: `9,911,980` distinct states passed under `MaxReorgs = 1, ChallengeWindow = 3, WatcherDelay = 1`, paired with 1-tick sabotage `MutationTimelockShort` (`exit = 12`).
  - `RefutationTimelockCensored`: `12-state` counterexample (`traces/tla/timelock_censored_counterexample.json`) violating `NoPhantomDelivery` under watcher censorship.
  - `RefutationTimelockMultiReorg`: `12-state` counterexample (`traces/tla/timelock_multireorg_counterexample.json`) showing `MaxReorgs = 2` stalls Casper-FFG finality and breaches fixed `ChallengeWindow = 3` even under an uncensored synchronous watcher.
- **Unbounded Lean 4 Proofs** (`proofs/Experiments/ReorgBaselines.lean`, `checkmole` 3-axiom clean):
  - `optimistic_timelock_safety_under_synchrony`
  - `optimistic_timelock_fails_when_synchrony_or_lag_breaks`
  - Application-coupled witness `witness_optimistic_timelock_sync_and_breach` covering both pre-reorg staging and post-reorg stale-signature replay.

## Follow-Up Implications

Remaining design directions tracked in [[index]] include replacing single-relayer gating with a `k-of-m` finality-committee gate, analyzing proof-less veto griefing / censorship surfaces in optimistic ISMs, and moving beyond `Relayer + ISM`-only fixes toward minimal validator checkpoint anchoring that avoids process-wide `reorg_halt`.
