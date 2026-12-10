# Memory Index

Map of content for problem-space exploration: verified protocol insights, falsified directions, preserved experiment branches, and remaining open research questions. Verified notes under `memory/` cite preserved git branches and pinned `vendor/` sources.

## Verified Protocol Insights

- [[reorg-finality-asymmetry]] - Empirical, bounded-model, and unbounded-proof characterization of `Eth -> Cosmos` phantom execution (`reorgPeriod < reorgDepth`), monotonic finalized-floor guards, and Hyperlane v4 validator `reorg_halt` Accountability vs. Liveness dichotomy.
- [[relayer-ism-no-zk-defenses]] - Formal TLA+ and unbounded Lean 4 characterization of no-ZK `Relayer + ISM` defenses: relayer-only futility, `TrustedRelayerIsm` trust collapse, `Timelock + Veto` synchrony and multi-reorg stall breaches, and validator-side `reorg_halt` incurability.
- [[upstream-audits-and-reorg-issues]] - Survey of public third-party audits (Trail of Bits, ChainLight, Hacken, FYEO, Oak Security, Zellic) and upstream Hyperlane reorg issues/PRs showing off-chain agent audit gaps and sub-finality production `reorgPeriod` defaults.

## Preserved Branches

| Branch | Commit | Scope | Key Finding | Related Memory |
| --- | --- | --- | --- | --- |
| `exp/2026-12-10/reorg-baselines` | `d06f201` | `testbed` + `specs` + `proofs` | Consolidated baseline and no-ZK `Relayer + ISM` suite: live `Eth -> Cosmos` Docker phantom mint (`+777777` retained after `anvil_reorg(depth=4)`) + 6-event `TraceSpec.tla`, 10 audited TLC checks (including `DefenseGuarded`, `DefenseTrustedGate`, `DefenseTimelockSync`, `RefutationTimelockCensored`, and `RefutationTimelockMultiReorg`), and 4 unbounded Lean 4 theorems / 3 witnesses (`checkmole` 3-axiom clean). | [[reorg-finality-asymmetry]], [[relayer-ism-no-zk-defenses]] |

## Open Questions

Unverified research directions queued for upcoming experiment branches (retire each item once answered):

- **Heterogeneous `reorgPeriod` Liveness Amplification (`n - t + 1 < t`)**: Since `reorg_halt` freezes the validator process on any signed-checkpoint mismatch ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1152-L1200)), for supermajority thresholds (`2 * t > n + 1`, e.g., `4-of-5`) only `n - t + 1 < t` premature honest signers should suffice to permanently halt the bridge on reorg. Test on TLC (`n=5, t=4`), Docker, and Lean 4.
- **Post-Reorg Delayed Stale-Signature Replay (Docker)**: Models in [[relayer-ism-no-zk-defenses]] show stateless ISMs fail against post-reorg stale-signature replay while destination-anchored `Timelock + Watcher` defeats it under synchrony; reproduce delayed stale-signature replay on the live Docker testbed after `anvil_reorg`.
- **Chained Short Reorgs Without a Monotonic Finalized Prefix**: Fixed `reorgPeriod = k` prevents phantom execution across multi-reorg horizons only with a monotonic `FinalizedHeight` floor. Archive a TLC refutation without `FinalizedHeight` (`ReorgPeriod = 2`, `MaxReorgDepth = 2`, `MaxReorgs = 3`) and lift `OriginPosParams` in `MoleCore` to a trace-indexed chain model.
- **Bidirectional & Reverse-Direction Coupling (`Cosmos -> Eth`)**: Test whether a destination Ethereum PoS reorg after `Cosmos -> Eth` `Mailbox.process()` traps funds in a permanent `hl-relayer` DB black hole (upstream `#311`), and whether concurrent `Eth -> Cosmos -> Eth` round-trips under `eth_reorg_period = 0` drain canonical Ethereum collateral.
- **No-ZK Mitigations & Scoped Recovery**: Evaluate `k-of-m` relayer finality-committee gates, proof-less veto griefing bounds in optimistic ISMs, `reorgPeriod = "finalized"` under Ethereum inactivity leaks plus value-tiered `RoutingIsm` blast-radius bounds, and minimal validator checkpoint anchoring that replaces process-wide `reorg_halt` while preserving Accountability.
