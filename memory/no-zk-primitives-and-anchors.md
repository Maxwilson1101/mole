# No-ZK Cryptographic Primitives and Payload Anchors

Evaluation of two non-ZK mitigation families beyond plain `Relayer + ISM` gating: (1) origin block metadata anchored inside `message.body` with unchanged Hyperlane v4 validators, and (2) BLS12-381 schemes comparing a native Ethereum Altair Sync Committee light client against fork-bound Accountable Subgroup Multisignatures (ASM).

## 1. Origin Block Anchoring in `message.body` (`HeightAnchoredWatermarkIsm`)

Preserved on `exp/2026-12-10/msg-body-height-anchor` (`f3b7104`):

- **Mechanism**: An allowlisted origin dispatcher encodes 52 bytes (`MAGIC || block.number || block.timestamp || blockhash(block.number - 1)`) into `message.body`. Because [MerkleTreeHook.sol](../vendor/hyperlane-monorepo/solidity/contracts/hooks/MerkleTreeHook.sol#L63-L79) hashes `message.id()` into the tree root signed via [CheckpointLib.sol](../vendor/hyperlane-monorepo/solidity/contracts/libs/CheckpointLib.sol#L29-L48), unchanged v4 validators indirectly authenticate the anchor (`indirect_checkpoint_binds_origin_anchor` in Lean 4). A stateful destination ISM pins `trustedOriginSender` and rejects messages with `originBlock + watermarkWindow < maxSeenOriginBlock` or past `maxTimestampAge`.
- **Empirical Foundry / EVM Verification** (`testbed/eth/test/HeightAnchoredWatermarkIsm.t.sol`, 6/6 PASS, `traces/foundry/height_anchor_results.json`):
  - Overhead: `+7,496` origin dispatch gas; `+21,547` cold / `+4,861` warm destination `Mailbox.process()` gas.
  - Confirmed `blockhash(block.number) == 0`, indirect tamper/spoof rejection, post-watermark/post-expiry stale-replay rejection, pre-watermark phantom minting (`+777,777`), and zero-reorg out-of-order watermark griefing permanently bricking honest finalized messages.
- **TLA+ / TLC & Lean 4 Boundaries** (`specs/MsgBodyHeightAnchor.tla`, `proofs/Experiments/MsgBodyHeightAnchor.lean`, `checkmole` 3-axiom clean, 4 `Fin 3` witnesses):
  - **What works**: `DefenseLateStaleReplay` (`7,039,020` distinct states; `MutationWatermarkOff` `exit=12`) and `watermark_blocks_late_stale_replay` confirm late stale replays are blocked once the watermark advances past `oldBlock + window`.
  - **What fails**: `RefutationPreWatermarkPhantom` (8-state) and `msg_body_anchor_fails_pre_watermark_phantom` confirm pre-reorg front-running and within-window replay still mint phantoms when `reorgPeriod < reorgDepth`; `RefutationDepth1ParentHashBlind` (7-state) and `depth1_same_parent_reorg_indistinguishable` confirm EVM `blockhash(block.number - 1)` cannot distinguish depth-1 same-parent reorgs; and `RefutationWatermarkGriefing` (10-state, 0 reorgs) plus `monotonic_watermark_out_of_order_starvation` / `watermark_window_safety_liveness_tension` prove an irreducible zero-sum trade-off where delivering any newer honest message at `B + window + 1` ahead of `B` permanently bricks `B` (breaking `MerkleRootMultisigIsm` censorship resistance).
- **Verdict**: Useful only as low-cost stale-replay hygiene under strict FIFO sequencing; cannot replace finality enforcement or stop validator `reorg_halt` (see [[reorg-finality-asymmetry]]).

## 2. BLS12-381 Schemes: Altair Sync Committee Light Client vs. Fork-Bound ASM

Preserved on `exp/2026-12-10/bls12-381-light-client` (`1798771`):

- **Empirical Pectra EIP-2537 & Cosmos Go Audit** (`testbed/eth/test/Bls12381PrecompileBench.t.sol`, `traces/foundry/bls12381_bench.json`):
  - On Prague EVM, `G1ADD` (`0x0b`, `1,464` gas) beats `G1MSM` (`0x0c`) by `2.19x` at `k=342` for `{0,1}` bitmap pubkey aggregation; 2-pair `PAIRING_CHECK` (`0x0f`) costs `104,436` gas and `hashToG2` costs `51,263` gas.
  - **EVM Gas Crossover**: For small multisigs (`k=3..15`), BLS12-381 ASM is `6.6x-15.8x` costlier than ECDSA (`192.8k-266.4k` vs. `12.2k-40.4k` gas); BLS wins only at large committees (`N=512`), where pre-aggregated committee pubkey minus non-signers costs `214,089` gas at 97.7% participation (`6.5x` cheaper than 342-of-512 ECDSA).
  - **Cosmos Go Feasibility**: [go.mod](../vendor/hyperlane-cosmos/go.mod) already pins pure-Go `github.com/ethereum/go-ethereum@v1.14.12` (`crypto/bls12381`), compatible with `CGO_ENABLED=0` ([Dockerfile](../testbed/cosmos/Dockerfile#L33)) unlike `supranational/blst`. However, core ISMs are stateless ([keeper.go](../vendor/hyperlane-cosmos/x/core/01_interchain_security/keeper/keeper.go#L14-L18)) and `CoreKeeper.Verify()` charges a flat `10,000` gas ([keeper.go](../vendor/hyperlane-cosmos/x/core/keeper/keeper.go#L114-L118)), so a Sync Committee ISM requires a dedicated stateful `IsmRouter` module, `MsgServer`, and explicit pairing gas metering.
- **Scheme A — Native Altair Sync Committee BLS12-381 Light Client (`specs/BlsSyncCommitteeLightClient.tla`)**:
  - Eliminates external bridge validators (zero `reorg_halt`) and preserves `NoPhantomDelivery` across multi-reorg horizons (`DefenseSyncCommitteeHonest`: `6,016` states, `MaxReorgs=2`, `MutationSyncThresholdLow` `exit=12`; Lean 4 `sync_committee_finalized_safety` on `Fin 5`).
  - Residual no-ZK boundaries: 512-node Sync Committee lacks Casper FFG slashing (`RefutationSyncCommitteeCorrupt` 5-state CE; Lean 4 `sync_committee_unslashed_forgery`), and missing >1 ~27.3h rotation period stalls updates permanently (`RefutationRotationStall` 5-state CE).
- **Scheme B — Fork-Bound Accountable BLS12-381 ASM (`specs/BlsForkBoundAsm.tla`)**:
  - Binding checkpoints to `(index, root, dispatchBlockHash)` breaks the `reorg_halt` Accountability vs. Liveness deadlock (`DefenseAsmBreaksReorgHalt`: `2,087,058` distinct states, 0 dead actions, `MutationDropForkId` `exit=12`; Lean 4 `fork_bound_asm_breaks_accountability_liveness_deadlock` on `Fin 4`) while preserving exact same-fork Byzantine signer-bitmap attribution (strictly superior to opaque TSS).
  - Does **not** cure pre-finality Safety (`RefutationAsmStillPhantom`, 7-state CE under `ReorgPeriod = 0 < MaxReorgDepth`). Because fork binding is curve-agnostic, small committees (`n <= 30`) achieve the same `reorg_halt` fix with standard ECDSA at ~1/10th EVM gas.
- **Synthesis**: The two schemes solve orthogonal halves—for `Eth -> Cosmos` without ZK, composing a pure-Go Altair Sync Committee light client ISM with a `reorgPeriod = "finalized"` Multisig guardian via `AggregationISM` simultaneously closes pre-finality phantom execution, validator `reorg_halt`, and the unslashed 512-node bribery gap.

Remaining unverified directions are tracked in [[index]].
