# Upstream Audits and Reorg Issue Landscape

Survey of public third-party security audits for `hyperlane-monorepo` and `hyperlane-cosmos`, paired with upstream GitHub issues, pull requests, and production configurations documenting heterogeneous finality and chain reorganization incidents.

## Third-Party Audit Scope Gap

Full-text inspection of the official audit PDFs published in [v4-docs/audits.mdx](https://github.com/hyperlane-xyz/v4-docs/blob/main/docs/resources/audits.mdx) shows that external audits have systematically scoped out off-chain Rust agents (`validator`, `relayer`) and cross-chain heterogeneous finality contracts:

| Audit | Firm / Date | Scoped Target | Reorg / Finality / Off-Chain Coverage |
| --- | --- | --- | --- |
| Protocol v1 | FYEO (2022-08) | `solidity/contracts` only | Zero hits for `reorg`, `finality`, or `equivocation`; off-chain agents out of scope. |
| Protocol v2 | Hacken (2023-04) | `solidity/contracts` only | Describes theoretical watchtower slashing on paper (p. 16); no reorg or off-chain analysis. |
| Protocol v3 | Trail of Bits (2023-09) | Solidity v3 diff (PR `#2733`) | Explicitly excludes Rust agents (p. 5: *"Any Rust components, such as the relayer and validator codebases, were not in scope"*); notes lack of live slashing (p. 7) and recommends joint on-chain/off-chain review. |
| Hook & ISM v3.1 / Q2 2025 | ChainLight (2024-2025) | `solidity/contracts` diffs | Smart-contract scope only; zero hits for `reorg` or `finality`. |
| CosmWasm (`cw-hyperlane`) | Oak Security (2024-02) | CosmWasm contracts | Single-chain contract scope only; zero hits for `reorg` or `finality`. |
| Sealevel & Starknet | sec3, Sherlock, Zellic | Alt-VM on-chain programs | Single-chain program scope only; zero hits for cross-chain reorg asymmetry or Rust agents. |
| `hyperlane-cosmos` | Zellic (cited in Celestia CIP-032) | Cosmos SDK `x/core` & `x/warp` | Standalone PDF not published in `Zellic/publications`; upstream repo issues/PRs focus on module APIs, gas metering, and amino encoding rather than origin PoS finality. |

Official `v4-docs` (`hyperlane-avs.mdx`) still notes that challenger and slasher contracts are not yet live in production, leaving Accountability enforcement for conflicting validator checkpoints unspecified in practice.

## Upstream Issues, PRs, and Production Configs

Upstream engineering history confirms that Hyperlane has encountered real reorg incidents and manages them via reactive operational controls rather than protocol-level finality guarantees:

- **Post-reorg double-spend / replay mitigation (open PR)**: [hyperlane-monorepo#8750](https://github.com/hyperlane-xyz/hyperlane-monorepo/pull/8750) (`feat: add NonceFloorIsm for reorg replay protection`) explicitly acknowledges that deep origin reorgs create new Merkle leaf message IDs for the same logical transactions and double-spend risk on warp routes because validators must sign the full tree; it proposes manually deploying an immutable `NonceFloorIsm` post-incident to block all `nonce <= nonceFloor`.
- **Deep-reorg production halts and guard hardening**: [hyperlane-monorepo#9674](https://github.com/hyperlane-xyz/hyperlane-monorepo/pull/9674) tightened process-wide `reorg_halt` and durable guard persistence in [submit.rs](../vendor/hyperlane-monorepo/rust/main/agents/validator/src/submit.rs#L1144-L1200) while noting that cached relayer checkpoint-syncer read errors still fail open. Open PR [hyperlane-monorepo#9780](https://github.com/hyperlane-xyz/hyperlane-monorepo/pull/9780) documents production scraper halts on Igra and Viction deep reorgs (Viction `reorgPeriod` was raised sequentially to `15` and `90` in `#9828` and `#9934`).
- **Relayer refusal vs. false-positive override**: [hyperlane-monorepo#5401](https://github.com/hyperlane-xyz/hyperlane-monorepo/pull/5401) and [hyperlane-monorepo#5420](https://github.com/hyperlane-xyz/hyperlane-monorepo/issues/5420) made the relayer refuse entire `AggregationIsm` metadata builds upon any validator `reorg_flag`; [hyperlane-monorepo#6339](https://github.com/hyperlane-xyz/hyperlane-monorepo/pull/6339) then added `ignore_reorg_reports` ([base_builder.rs](../vendor/hyperlane-monorepo/rust/main/agents/relayer/src/msg/metadata/base_builder.rs#L474-L538)) to recover manually from noisy-RPC false positives.
- **Destination-chain delivery reorg gap**: Open issue [hyperlane-monorepo#311](https://github.com/hyperlane-xyz/hyperlane-monorepo/issues/311) (`MessageProcessor should account for reorging process txs`, open since 2022) tracks destination-chain `Mailbox.process()` txs erased by uncled/reorged blocks.
- **Empirical sub-finality `reorgPeriod` settings**: Historical parameter sizing in [hyperlane-monorepo#596](https://github.com/hyperlane-xyz/hyperlane-monorepo/issues/596) benchmarked exchange deposit confirmations rather than consensus finality. Current `hyperlane-registry` Ethereum mainnet metadata sets `reorgPeriod: 15` (~3 min vs. ~12.8 min Casper FFG 2-epoch finality), mainnet FastPath sets Ethereum `reorgPeriod: 1` ([validators.ts](../vendor/hyperlane-monorepo/typescript/infra/config/environments/mainnet3/validators.ts#L16-L31)), PR [hyperlane-monorepo#10042](https://github.com/hyperlane-xyz/hyperlane-monorepo/pull/10042) enabled block-tag typing without switching defaults, and open issue [hyperlane-monorepo#5497](https://github.com/hyperlane-xyz/hyperlane-monorepo/issues/5497) flags reorg-capable zkSync stack chains still configured at `reorgPeriod: 0`.

## Research Implication

Because third-party audits stop at single-chain contract semantics and upstream fixes treat reorgs as operational parameter tuning or post-incident manual blocks, the cross-layer boundary across off-chain agents, stateless ISMs, and heterogeneous finality remains formally unverified—directly motivating [[phantom-execution-reorg-asymmetry]], [[reorg-halt-liveness-accountability]], and no-ZK `Relayer + ISM` mitigation analysis tracked in [[index]].
