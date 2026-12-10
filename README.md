# Mole: Hyperlane Default Multisig Heterogeneous Finality Autoresearch

## Research Objective

This project investigates why Hyperlane's **default Interchain Security Modules (Multisig ISMs)** and their off-chain Validator and Relayer protocol contract fail to preserve necessary cross-chain security properties under **heterogeneous finality inconsistency** between a probabilistic/delayed-finality Proof-of-Stake chain (**Ethereum**) and an instant-finality BFT chain (**Cosmos / CometBFT**).

The research MUST answer two core questions across both cross-chain directions (`Ethereum -> Cosmos` and `Cosmos -> Ethereum`):

- What deep structural causes in Hyperlane's default Multisig ISM and Validator/Relayer protocol contract break necessary cross-chain properties under heterogeneous finality, and under what minimal adversarial, network, or configuration conditions do those failures occur?
- Within the Multisig ISM paradigm (excluding ZK light clients or external consensus-proof bridges), which confirmation policies, checkpoint rules, or protocol-level mitigations restore those properties, what fundamental trade-offs remain, and do those guarantees hold for unbounded validator set sizes?

## Protocol Scope

- **Origin and Destination Chains**: Bidirectional messaging between Ethereum PoS (reorg-capable head, probabilistic/epoch finality) and Cosmos PBFT (CometBFT 1-block instant finality, irreversible execution).
- **On-Chain Default Multisig ISMs**: Hyperlane's default Multisig ISM family (`MerkleRootMultisigIsm` and `MessageIdMultisigIsm`) across Solidity (`hyperlane-monorepo`) and Cosmos SDK native `x/core` (`hyperlane-cosmos`). Alternative paradigms such as ZK light-client ISMs are explicitly out of scope.
- **Off-Chain Agent Logic**: Hyperlane Validator finality confirmation (`reorgPeriod`, checkpoint indexing, local DB index tracking, signing, and announcement) and Relayer metadata assembly and delivery semantics.
- **Pinned Upstream Baselines**: All source-level citations and testbed deployments MUST anchor to `hyperlane-xyz/hyperlane-monorepo@agents-v4.0.0` (`229da1a110ab0fb04eb73acce37d0870adc71122`) and `bcp-innovations/hyperlane-cosmos@v1.1.0` (`2b72ff4a1ded6868540c30a1afabdb18024e7134`), pinned as Git submodules in [.gitmodules](./.gitmodules), with digest-pinned container images in [testbed/.env](./testbed/.env).

## Necessary Properties (Invariants)

All experiments MUST evaluate three core properties:

- **Safety**: A destination Multisig ISM MUST NOT accept a message whose origin transaction is non-finalized or later erased by a source-chain reorganization (preventing phantom execution and cross-chain double spend).
- **Liveness**: Honest finalized messages MUST eventually pass Multisig ISM verification and reach delivery under bounded delay, without permanent stalling caused by finality lag, checkpoint index forks, validator DB locks, or destination-chain reorganizations.
- **Accountability**: When conflicting validator checkpoints appear at the same index, the protocol SHOULD distinguish honest re-signing caused by a PoS reorganization from malicious Byzantine equivocation, preventing false slashing and preserving fault attribution.
