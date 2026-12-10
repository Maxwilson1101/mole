# Memory Index

Map of content for problem-space exploration: verified protocol insights, falsified directions, preserved experiment branches, and remaining open research questions. Verified notes under `memory/` cite preserved git branches and pinned `vendor/` sources.

## Verified Protocol Insights

- [[reorg-finality-asymmetry]] - Unified baseline characterization covering upstream third-party audit scope gaps and production reorg incidents, `Eth -> Cosmos` phantom execution (`reorgPeriod < reorgDepth`), Hyperlane v4 validator `reorg_halt` Accountability vs. Liveness dichotomy, and no-ZK `Relayer + ISM` defense boundaries (`TrustedRelayerIsm`, `Timelock + Veto` synchrony and multi-reorg stall breaches).

## Preserved Branches

| Branch | Commit | Scope | Key Finding | Related Memory |
| --- | --- | --- | --- | --- |
| `exp/2026-12-10/reorg-baselines` | `d06f201` | `testbed` + `specs` + `proofs` | Consolidated baseline and no-ZK `Relayer + ISM` suite: live `Eth -> Cosmos` Docker phantom mint (`+777777` retained after `anvil_reorg(depth=4)`) + 6-event `TraceSpec.tla`, 10 audited TLC checks (`asymmetry`, `guarded`, `halt`, `halt_conflict`, `trusted_gate`, `timelock_sync`, `timelock_censored`, `timelock_multireorg`, `simulation`, `trace_validation`), and 4 unbounded Lean 4 theorems / 3 witnesses (`checkmole` 3-axiom clean). | [[reorg-finality-asymmetry]] |

## Open Questions

Unverified research directions queued for upcoming experiment branches (retire each item once answered):

- **Heterogeneous `reorgPeriod` Liveness Amplification (`n - t + 1 < t`)**: Since `reorg_halt` freezes the validator process on any signed-checkpoint mismatch ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1152-L1200)), for supermajority thresholds (`2 * t > n + 1`, e.g., `4-of-5`) only `n - t + 1 < t` premature honest signers should suffice to permanently halt the bridge on reorg. Test on TLC (`n=5, t=4`), Docker, and Lean 4.
- **Post-Reorg Delayed Stale-Signature Replay (Docker)**: Formal models in [[reorg-finality-asymmetry]] show stateless ISMs fail against post-reorg stale-signature replay while destination-anchored `Timelock + Watcher` defeats it under synchrony; reproduce delayed stale-signature replay on the live Docker testbed after `anvil_reorg`.
- **Chained Short Reorgs Without a Monotonic Finalized Prefix**: Fixed `reorgPeriod = k` prevents phantom execution across multi-reorg horizons only with a monotonic `FinalizedHeight` floor. Archive a TLC refutation without `FinalizedHeight` (`ReorgPeriod = 2`, `MaxReorgDepth = 2`, `MaxReorgs = 3`) and lift `OriginPosParams` in `MoleCore` to a trace-indexed chain model.
- **Bidirectional & Reverse-Direction Coupling (`Cosmos -> Eth`)**: Test whether a destination Ethereum PoS reorg after `Cosmos -> Eth` `Mailbox.process()` traps funds in a permanent `hl-relayer` DB black hole (upstream `#311`), and whether concurrent `Eth -> Cosmos -> Eth` round-trips under `eth_reorg_period = 0` drain canonical Ethereum collateral.
- **No-ZK Mitigations & Alternative Primitives**: Evaluate `message.body` block-height/parent-hash anchoring (`HeightAnchoredWatermarkIsm`), BLS12-381 schemes (native Sync Committee light client on Cosmos Go vs. fork-bound BLS ASM), `k-of-m` relayer finality gates, dynamic `WatcherExtend` / veto griefing bounds, and scoped validator recovery replacing process-wide `reorg_halt`.
