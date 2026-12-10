# Memory Index

Map of content for problem-space exploration: verified protocol insights, falsified directions, preserved experiment branches, and remaining open research questions. Verified notes under `memory/` cite preserved git branches and pinned `vendor/` sources.

## Verified Protocol Insights

- [[phantom-execution-reorg-asymmetry]] - Empirical, bounded-model, and unbounded-proof characterization of `Eth -> Cosmos` phantom execution under `reorgPeriod < reorgDepth`, plus the monotonic finalized-floor requirement.
- [[reorg-halt-liveness-accountability]] - Unbounded Accountability vs. Liveness dichotomy on reorged checkpoint indices and Hyperlane v4's two `reorg_halt` code paths.
- [[upstream-audits-and-reorg-issues]] - Survey of public third-party audits (Trail of Bits, ChainLight, Hacken, FYEO, Oak Security, Zellic) and upstream Hyperlane reorg issues/PRs showing off-chain agent audit gaps and sub-finality production `reorgPeriod` defaults.
- [[relayer-ism-no-zk-defenses]] - Formal TLA+ and unbounded Lean 4 characterization of no-ZK `Relayer + ISM` defenses: relayer-only futility, `TrustedRelayerIsm` trust collapse, `Timelock + Veto` synchrony and multi-reorg stall breaches, and validator-side `reorg_halt` incurability.

## Preserved Branches

| Branch | Commit | Scope | Key Finding | Related Memory |
| --- | --- | --- | --- | --- |
| `exp/2026-12-10/reorg-baselines` | `348c01c` | `testbed` + `specs` + `proofs` | Live `Eth -> Cosmos` phantom mint (`+777777` retained after `anvil_reorg(depth=4)`), 6-event `TraceSpec.tla` alignment, BFS refutations for `NoPhantomDelivery` and dual-path `reorg_halt`, guarded BFS + mutation check, and unbounded Lean 4 proofs (`checkmole` 3-axiom clean). | [[phantom-execution-reorg-asymmetry]], [[reorg-halt-liveness-accountability]] |
| `exp/2026-12-10/relayer-ism-defenses` | `16ae624` | `specs` + `proofs` | Verified no-ZK `Relayer + ISM` trade-offs across 8 audited TLC BFS runs (+2 mutation checks, up to `9.91M` distinct states) and 6 unbounded Lean 4 theorems (`checkmole` 3-axiom clean): relayer-only fixes fail, `TrustedRelayerIsm` collapses Safety to `1-of-1`, multi-reorg finality stalls breach fixed `Timelock` windows even under uncensored synchrony, and validator `reorg_halt` remains incurable by `Relayer + ISM` alone. | [[relayer-ism-no-zk-defenses]] |

## Open Questions

Unverified research directions queued for upcoming experiment branches (retire each item once answered and distilled above):

- **Heterogeneous `reorgPeriod` Liveness Amplification (`n - t + 1 < t`)**: Because Hyperlane v4 `reorg_halt` freezes the entire validator process on any signed-checkpoint mismatch ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1152-L1200)), for supermajority thresholds (`2 * t > n + 1`, e.g., `4-of-5`) only `n - t + 1 < t` premature honest signers should suffice to permanently freeze the bridge on reorg with zero phantom deliveries; raising `t` for Safety worsens Liveness fragility. Test on TLC (`n=5, t=4`), live Docker, and Lean 4.
- **Post-Reorg Delayed Stale-Signature Replay (Empirical Docker Verification)**: Formal models in [[relayer-ism-no-zk-defenses]] established that stateless ISMs fail against post-reorg stale-signature replay while destination-anchored `Timelock + Watcher` defeats it under synchrony; reproduce delayed stale-signature replay empirically on the live Docker testbed after `anvil_reorg` completes.
- **Chained Short Reorgs Without a Monotonic Finalized Prefix**: Fixed `reorgPeriod = k` prevents phantom execution across multi-reorg horizons only when the origin chain enforces a monotonic finalized floor (`FinalizedHeight`). Archive a TLC refutation without `FinalizedHeight` (`ReorgPeriod = 2`, `MaxReorgDepth = 2`, `MaxReorgs = 3`) and lift `OriginPosParams` in `MoleCore` to a trace-indexed chain model.
- **Bidirectional & Reverse-Direction Coupling (`Cosmos -> Eth`)**: Investigate (a) whether a destination Ethereum PoS reorg after `Cosmos -> Eth` `Mailbox.process()` traps funds in a permanent `hl-relayer` DB liveness black hole (see upstream `#311`), and (b) whether concurrent `Eth -> Cosmos -> Eth` round-trips under `eth_reorg_period = 0` drain canonical Ethereum collateral after origin reorg.
- **No-ZK Mitigations & Fundamental Trade-Offs (`k-of-m` Relayer Gates, Veto Griefing, and Scoped Validator Recovery)**: Evaluate (a) `k-of-m` finality-committee gates and proof-less veto griefing bounds in optimistic ISMs, (b) `reorgPeriod = "finalized"` under Ethereum inactivity leaks and value-tiered `RoutingIsm` blast-radius bounds, and (c) minimal validator checkpoint anchoring that replaces process-wide `reorg_halt` while preserving Accountability.
