# Memory Index

Map of content for problem-space exploration: verified protocol insights, falsified directions, preserved experiment branches, and remaining open research questions. Verified notes under `memory/` cite preserved git branches and pinned `vendor/` sources.

## Verified Protocol Insights

- [[reorg-finality-asymmetry]] - Unified baseline characterization covering upstream third-party audit scope gaps and production reorg incidents, `Eth -> Cosmos` phantom execution (`reorgPeriod < reorgDepth`), Hyperlane v4 validator `reorg_halt` Accountability vs. Liveness dichotomy, and no-ZK `Relayer + ISM` defense boundaries (`TrustedRelayerIsm`, `Timelock + Veto` synchrony and multi-reorg stall breaches).
- [[no-zk-primitives-and-anchors]] - Foundry/EVM, TLA+, and Lean 4 evaluation of `message.body` block-height/parent-hash anchoring (replay hygiene vs. out-of-order watermark griefing and depth-1 blindness) and BLS12-381 schemes (native pure-Go Altair Sync Committee light client vs. fork-bound Accountable BLS ASM and Pectra EIP-2537 gas crossover).

## Preserved Branches

| Branch | Commit | Scope | Key Finding | Related Memory |
| --- | --- | --- | --- | --- |
| `exp/2026-12-10/reorg-baselines` | `d06f201` | `testbed` + `specs` + `proofs` | Consolidated baseline and no-ZK `Relayer + ISM` suite: live `Eth -> Cosmos` Docker phantom mint (`+777777` retained after `anvil_reorg(depth=4)`) + 6-event `TraceSpec.tla`, 10 audited TLC checks (`asymmetry`, `guarded`, `halt`, `halt_conflict`, `trusted_gate`, `timelock_sync`, `timelock_censored`, `timelock_multireorg`, `simulation`, `trace_validation`), and 4 unbounded Lean 4 theorems / 3 witnesses (`checkmole` 3-axiom clean). | [[reorg-finality-asymmetry]] |
| `exp/2026-12-10/msg-body-height-anchor` | `f3b7104` | `testbed/eth` + `specs` + `proofs` | Foundry 6/6 (`+7.5k` dispatch / `+4.9k` warm process gas), 4 audited TLC checks (`7.04M`-state `DefenseLateStaleReplay` + mutation, `RefutationPreWatermarkPhantom`, `RefutationWatermarkGriefing` 0-reorg DoS, `RefutationDepth1ParentHashBlind`), and 5 unbounded Lean 4 theorems / 4 witnesses (`checkmole` 3-axiom clean). | [[no-zk-primitives-and-anchors]] |
| `exp/2026-12-10/bls12-381-light-client` | `1798771` | `testbed/eth` + `specs` + `proofs` | Pectra EIP-2537 Foundry benchmarks (`G1ADD` `2.19x` cheaper than `G1MSM`; BLS `6.6x-15.8x` costlier for `k=3..15` but `6.5x` cheaper at `N=512` 97.7% pre-agg), Cosmos pure-Go `go-ethereum/crypto/bls12381` + flat-gas audit, 5 audited TLC checks (`2.09M`-state `DefenseAsmBreaksReorgHalt`, `DefenseSyncCommitteeHonest` + 2 mutations + 3 refutations), and 3 unbounded Lean 4 theorems / 3 witnesses (`checkmole` 3-axiom clean). | [[no-zk-primitives-and-anchors]] |

## Open Questions

Unverified research directions queued for upcoming experiment branches (retire each item once answered):

- **Heterogeneous `reorgPeriod` Liveness Amplification (`n - t + 1 < t`)**: Since `reorg_halt` freezes the validator process on any signed-checkpoint mismatch ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1152-L1200)), for supermajority thresholds (`2 * t > n + 1`, e.g., `4-of-5`) only `n - t + 1 < t` premature honest signers should suffice to permanently halt the bridge on reorg. Test on TLC (`n=5, t=4`), Docker, and Lean 4.
- **Post-Reorg Delayed Stale-Signature Replay (Live Docker)**: Formal models in [[reorg-finality-asymmetry]] and Foundry tests in [[no-zk-primitives-and-anchors]] establish stale-signature replay against stateless ISMs; reproduce delayed stale-signature replay on the live Ethereum + Cosmos Docker testbed after `anvil_reorg`.
- **Chained Short Reorgs Without a Monotonic Finalized Prefix**: Fixed `reorgPeriod = k` prevents phantom execution across multi-reorg horizons only with a monotonic `FinalizedHeight` floor. Archive a TLC refutation without `FinalizedHeight` (`ReorgPeriod = 2`, `MaxReorgDepth = 2`, `MaxReorgs = 3`) and lift `OriginPosParams` in `MoleCore` to a trace-indexed chain model.
- **Bidirectional & Reverse-Direction Coupling (`Cosmos -> Eth`)**: Test whether a destination Ethereum PoS reorg after `Cosmos -> Eth` `Mailbox.process()` traps funds in a permanent `hl-relayer` DB black hole (upstream `#311`), and whether concurrent `Eth -> Cosmos -> Eth` round-trips under `eth_reorg_period = 0` drain canonical Ethereum collateral.
- **Dynamic Optimistic Extensions & Hybrid Aggregations**: Evaluate `k-of-m` relayer finality-committee gates, dynamic `WatcherExtend` challenge extension vs. malicious-extension DoS bounds, and hybrid `AggregationISM(AltairSyncCommitteeLightClient, FinalizedMultisig)` security and liveness trade-offs.
