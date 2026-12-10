# Memory Index

Map of content for problem-space exploration: verified protocol insights, falsified directions, preserved experiment branches, and remaining open research questions. Verified notes under `memory/` cite preserved git branches and pinned `vendor/` sources.

## Verified Protocol Insights

- [[phantom-execution-reorg-asymmetry]] - Empirical, bounded-model, and unbounded-proof characterization of `Eth -> Cosmos` phantom execution under `reorgPeriod < reorgDepth`, plus the monotonic finalized-floor requirement.
- [[reorg-halt-liveness-accountability]] - Unbounded Accountability vs. Liveness dichotomy on reorged checkpoint indices and Hyperlane v4's two `reorg_halt` code paths.
- [[upstream-audits-and-reorg-issues]] - Survey of public third-party audits (Trail of Bits, ChainLight, Hacken, FYEO, Oak Security, Zellic) and upstream Hyperlane reorg issues/PRs showing off-chain agent audit gaps and sub-finality production `reorgPeriod` defaults.

## Preserved Branches

| Branch | Commit | Scope | Key Finding | Related Memory |
| --- | --- | --- | --- | --- |
| `exp/2026-12-10/reorg-baselines` | `348c01c` | `testbed` + `specs` + `proofs` | Live `Eth -> Cosmos` phantom mint (`+777777` retained after `anvil_reorg(depth=4)`), 6-event `TraceSpec.tla` alignment, BFS refutations for `NoPhantomDelivery` and dual-path `reorg_halt`, guarded BFS + mutation check, and unbounded Lean 4 proofs (`checkmole` 3-axiom clean). | [[phantom-execution-reorg-asymmetry]], [[reorg-halt-liveness-accountability]] |

## Open Questions

Unverified research directions queued for upcoming experiment branches (retire each item once answered and distilled above):

- **Heterogeneous `reorgPeriod` Liveness Amplification (`n - t + 1 < t`)**: Because Hyperlane v4 `reorg_halt` freezes the entire validator process on any signed-checkpoint mismatch ([submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1152-L1200)), for supermajority thresholds (`2 * t > n + 1`, e.g., `4-of-5`) only `n - t + 1 < t` premature honest signers should suffice to permanently freeze the bridge on reorg with zero phantom deliveries; raising `t` for Safety worsens Liveness fragility. Test on TLC (`n=5, t=4`), live Docker, and Lean 4.
- **Post-Reorg Delayed Stale-Signature Replay**: Stateless Multisig ISMs ([merkle_root_multisig.go](../vendor/hyperlane-cosmos/x/core/01_interchain_security/types/merkle_root_multisig.go#L23-L36), [AbstractMultisigIsm.sol](../vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol#L95-L123)) lack checkpoint expiry or origin head checks, so pre-reorg signatures persisted in storage should allow an adversarial relayer to execute phantom minting arbitrarily long after origin reorg, defeating relayer-side delays.
- **Chained Short Reorgs Without a Monotonic Finalized Prefix**: Fixed `reorgPeriod = k` prevents phantom execution across multi-reorg horizons only when the origin chain enforces a monotonic finalized floor (`FinalizedHeight`). Archive a TLC refutation without `FinalizedHeight` (`ReorgPeriod = 2`, `MaxReorgDepth = 2`, `MaxReorgs = 3`) and lift `OriginPosParams` in `MoleCore` to a trace-indexed chain model.
- **Bidirectional & Reverse-Direction Coupling (`Cosmos -> Eth`)**: Investigate (a) whether a destination Ethereum PoS reorg after `Cosmos -> Eth` `Mailbox.process()` traps funds in a permanent `hl-relayer` DB liveness black hole, and (b) whether concurrent `Eth -> Cosmos -> Eth` round-trips under `eth_reorg_period = 0` drain canonical Ethereum collateral after origin reorg.
- **Blue-Lens Mitigations & Fundamental Trade-Offs**: Evaluate `reorgPeriod = "finalized"` under Ethereum inactivity leaks, value-tiered `RoutingIsm` / `AggregationIsm` blast-radius bounds, and scoped recovery alternatives to process-wide `reorg_halt` that preserve Accountability.
