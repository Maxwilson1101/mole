import MoleCore.Crypto.Assumptions
import MoleCore.Protocol.Multisig

/-!
# Heterogeneous Finality and Cross-Chain Security Invariants

Models the structural asymmetry between a probabilistic/reorg-capable PoS origin
chain (`Ethereum`) and a 1-block instant-finality BFT destination chain
(`Cosmos / CometBFT`), together with the Safety, Liveness, and Accountability
invariants defined in `README.md`.
-/

namespace MoleCore.Protocol

open MoleCore.Crypto

/-- Finality configuration of a reorg-capable PoS origin chain (`Ethereum`). -/
structure OriginPosParams where
  reorgPeriod : Nat
  maxReorgDepth : Nat
  deriving DecidableEq

/-- A confirmation depth is finalized iff it meets or exceeds `maxReorgDepth`. -/
def isFinalizedAt (p : OriginPosParams) (confirmDepth : Nat) : Prop :=
  p.maxReorgDepth ≤ confirmDepth

/-- An off-chain validator configured with `reorgPeriod` signs once `confirmDepth >= reorgPeriod`. -/
def eligibleToSign (p : OriginPosParams) (confirmDepth : Nat) : Prop :=
  p.reorgPeriod ≤ confirmDepth

/-- Off-chain validator behavior when a source reorg alters the canonical root at an already-signed index. -/
inductive ValidatorReorgPolicy where
  /-- Re-sign the same checkpoint index with the new canonical root (causes honest equivocation). -/
  | resignNewCanonical
  /-- Refuse to re-sign an index already persisted in local DB (causes quorum stall / liveness loss). -/
  | lockSignedIndex
  deriving DecidableEq

/-- Cryptographic double-sign evidence at checkpoint index `index` for two distinct roots. -/
structure EquivocationEvidence (V Root : Type) where
  validator : V
  index : Nat
  root₁ : Root
  root₂ : Root
  distinctRoots : root₁ ≠ root₂

/-- Phantom execution: destination Multisig ISM accepts a digest whose origin tx is not canonical. -/
def PhantomExecution {V D : Type} [DecidableEq V]
    (cfg : MultisigConfig V)
    (sig : SignatureAssumptions V D)
    (canonical : D → Prop)
    (d : D) : Prop :=
  MeetsThreshold cfg sig d ∧ ¬ canonical d

/-- Safety holds iff no accepted digest is non-canonical (no phantom execution). -/
def SafetyNoPhantom {V D : Type} [DecidableEq V]
    (cfg : MultisigConfig V)
    (sig : SignatureAssumptions V D)
    (canonical : D → Prop) : Prop :=
  ∀ d, MeetsThreshold cfg sig d → canonical d

/-- Accountability requires that any equivocating validator outside the Byzantine set is impossible. -/
def AccountabilityNoHonestEquivocation {V Root : Type}
    (byzantine : Finset V)
    (ev : EquivocationEvidence V Root) : Prop :=
  ev.validator ∈ byzantine

end MoleCore.Protocol
