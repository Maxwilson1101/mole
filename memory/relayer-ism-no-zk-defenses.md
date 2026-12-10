# No-ZK Relayer and ISM Defenses Under Reorg Asymmetry

## Design Space and Fundamental Trade-Offs

Assuming origin validators remain unchanged and sign prematurely (`reorgPeriod < maxReorgDepth`) without ZK light-client finality proofs on the destination chain, improving only `Relayer + ISM` splits into three concrete architectures with sharp formal boundaries:

- **Honest Relayer-Only Delay (Falsified)**: Upgrading honest relayers to enforce origin confirmation delays and `reorg_flag` refusal ([base_builder.rs](../vendor/hyperlane-monorepo/rust/main/agents/relayer/src/msg/metadata/base_builder.rs#L474-L538)) while leaving the destination Multisig ISM stateless and permissionless ([merkle_root_multisig.go](../vendor/hyperlane-cosmos/x/core/01_interchain_security/types/merkle_root_multisig.go#L23-L36), [AbstractMultisigIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol#L95-L123)) provides **zero adversarial Safety**. Any permissionless relayer can fetch publicly stored pre-reorg signatures and invoke `Mailbox.process()` directly—both before reorg and via delayed post-reorg stale-signature replay.
- **Permissioned Relayer Gate (`AggregationIsm(MultisigISM, TrustedRelayerISM)`)**: Composing [AbstractAggregationIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/aggregation/AbstractAggregationIsm.sol#L44-L68) with [TrustedRelayerIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/TrustedRelayerIsm.sol#L31-L36) restores destination `NoPhantomDelivery` when the designated relayer is honest and enforces `RelayerFinalityDelay >= MaxReorgDepth`. However, it sacrifices permissionless transport and causes **trust collapse**: compromising the single trusted relayer restores phantom execution with zero Byzantine validators, collapsing effective Safety from `t-of-n` validators to `1-of-1`.
- **Destination-Anchored Optimistic Timelock + Per-Message Watcher Veto**: Extending [TimelockRouter.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/routing/TimelockRouter.sol#L1-L120) and [PausableIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/PausableIsm.sol#L28-L41) into `AggregationIsm(MultisigISM, TimelockISM, VetoISM)` anchors the challenge timer to destination staging time (`readyAt = stagedAt + ChallengeWindow`). Under a single bounded reorg (`MaxReorgs = 1`) and a synchronous, uncensored 1-of-N watcher with `reorgLag + WatcherDelay < ChallengeWindow`, it restores destination Safety against both pre-reorg front-running and post-reorg stale-signature replay. Two concrete failure modes remain:
  1. **Destination censorship / synchrony loss**: Delaying or censoring watcher veto transactions past `ChallengeWindow` immediately restores phantom execution.
  2. **Multi-reorg finality stall**: Even with a monotonic Casper-FFG `FinalizedHeight` floor and an uncensored synchronous watcher, repeated shallow reorgs (`MaxReorgs >= 2`) stall high-water finality advancement and stretch `erasedAt - stagedAt` past any fixed `ChallengeWindow` sized only for a single `MaxReorgDepth`.

## Validator-Side Incurability

No `Relayer + ISM` redesign can cure the validator-side Accountability vs. Liveness dichotomy documented in [[reorg-halt-liveness-accountability]]. Even when destination `NoPhantomDelivery` holds with zero phantom deliveries (`cosmosDelivered = {}`), premature validator signing prior to an origin reorg still triggers `reorg_halt` ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1144-L1200)) and permanently halts the bridge under `2 * t > |V| + |byzantine|`.

## Verified Evidence

Preserved on branch `exp/2026-12-10/relayer-ism-defenses` (`16ae624`):

- **Bounded TLA+ / TLC Verification** (`specs/RelayerGateIsm.tla`, `specs/OptimisticTimelockIsm.tla`, 8 audited runs + 2 sabotage mutation checks, zero unjustified dead actions):
  - `RefutationRelayerOnly`: 8-state BFS counterexample violating `NoPhantomDelivery`.
  - `DefenseTrustedGate`: 433,986 distinct states passed (`NoPhantomDelivery`, `NoHonestEquivocation`); 1-block sabotage `MutationTrustedGate` (`RelayerFinalityDelay = 1`) failed (`exit = 12`).
  - `RefutationTrustedGateCorrupt` & `RefutationTrustedGateHalt`: 8-state counterexamples confirming `1-of-1` trust collapse and `NoBridgePermanentHalt` violation with `cosmosDelivered = []`.
  - `DefenseTimelockSync`: 9,911,980 distinct states passed (`MaxReorgs = 1`, `ChallengeWindow = 3`, `WatcherDelay = 1`); 1-tick sabotage `MutationTimelockShort` (`ChallengeWindow = 2`) failed (`exit = 12`).
  - `RefutationTimelockCensored` (12-state), `RefutationTimelockMultiReorg` (13-state, `MaxReorgs = 2` breaching fixed `ChallengeWindow = 3` under uncensored synchrony), and `RefutationTimelockHalt` (9-state, `cosmosDelivered = []`).
- **Unbounded Lean 4 Proofs** (`proofs/Experiments/RelayerIsmDefenses.lean`, `checkmole` 3-axiom clean across 6 main theorems + 4 application-coupled `Fin 3, t = 2` witnesses):
  - `relayer_only_delay_futile_under_permissionless_ism`
  - `trusted_relayer_gate_safety_when_honest` and `trusted_relayer_gate_trust_collapse`
  - `optimistic_timelock_safety_under_synchrony` and `optimistic_timelock_fails_when_synchrony_or_lag_breaks`
  - `relayer_ism_cannot_prevent_validator_reorg_stall`

## Follow-Up Implications

Remaining design directions tracked in [[index]] include replacing single-relayer gating with a `k-of-m` finality-committee gate, analyzing proof-less veto griefing / censorship surfaces in optimistic ISMs, and moving beyond `Relayer + ISM`-only fixes toward minimal validator checkpoint anchoring that avoids process-wide `reorg_halt`.
