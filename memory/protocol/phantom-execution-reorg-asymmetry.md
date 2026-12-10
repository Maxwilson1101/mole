# Phantom Execution Under Heterogeneous Finality Asymmetry

## Verified Mechanism

When an origin chain has probabilistic or delayed finality (Ethereum PoS) and the destination chain has instant, irreversible finality (Cosmos / CometBFT), Hyperlane's default Multisig ISMs ([merkle_root_multisig.go](../../vendor/hyperlane-cosmos/x/core/01_interchain_security/types/merkle_root_multisig.go#L23-L36), [AbstractMultisigIsm.sol](../../vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol#L95-L123)) verify only a stateless threshold of validator signatures over a checkpoint root or message ID without checking origin canonical finality. Whenever `reorgPeriod < reorgDepth`, validators can sign an unfinalized origin checkpoint, the relayer delivers it irreversibly on Cosmos, and a subsequent origin PoS reorg erases the dispatch transaction, leaving unbacked synthetic assets permanently minted on Cosmos.

## Evidence Across All Three Tiers

Preserved on branch `exp/2026-12-10/reorg-baselines` (`348c01c`):

- **Empirical Docker Baseline** (`testbed/scenario.sh`, `traces/trace.json`): Reproduced `PHANTOM_SAFETY_VIOLATION` on live pinned `hyperlane-monorepo@agents-v4.0.0` and `hyperlane-cosmos@v1.1.0` containers (`eth_reorg_period = 0`). Cosmos minted `+777777` synthetic tokens irreversibly before `anvil_reorg(depth=4)` erased the Ethereum origin transaction (`eth_getTransactionReceipt = null`).
- **Bounded Model & Trace Validation** (`specs/TraceSpec.tla`, `specs/HyperlaneReorgAsymmetry.tla`, `specs/Refutation.cfg`): Validated all 6 events of the live Docker trace non-deterministically via `TraceSpec.tla` and reproduced a minimal 8-state BFS counterexample violating `NoPhantomDelivery` (`traces/tla/asymmetry_counterexample.json`).
- **Unbounded Combinatorial Proof** (`proofs/Experiments/ReorgBaselines.lean`): Proved `Experiments.ReorgBaselines.phantom_execution_when_reorg_exceeds_period` for arbitrary finite validator sets `V` and thresholds `t` whenever `reorgPeriod < maxReorgDepth` (`checkmole` 3-axiom clean, application-coupled witness on `Fin 3, t = 2`).

## Verified Guard Condition and Boundary

- On `exp/2026-12-10/reorg-baselines` (`specs/DefenseGuarded.cfg`, `specs/SimulateDeep.cfg`), bounded BFS (`12,940` distinct states) and deep random simulation (`1,000` traces, depth `30`) verified that `ReorgPeriod >= MaxReorgDepth` prevents `NoPhantomDelivery` **given** a monotonic Casper-FFG-style finalized floor (`FinalizedHeight`).
- Reducing `ReorgPeriod` by a single block (`specs/mutation.cfg`, `ReorgPeriod = 1 < MaxReorgDepth = 2`) immediately restores the `NoPhantomDelivery` violation (`tlc_exit_code = 12`).
- Open boundary: whether `ReorgPeriod = k` holds across chained short reorgs (`d1 + d2 > k`) when no monotonic finalized floor exists remains tracked under `Open Questions` in [[index]].
