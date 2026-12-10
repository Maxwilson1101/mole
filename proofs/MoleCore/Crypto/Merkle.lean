import MoleCore.Crypto.Assumptions

/-!
# Incremental Merkle Tree and Multisig ISM Digest Models

Captures the structural difference between Hyperlane's two default Multisig ISMs:
- `MerkleRootMultisigIsm`: verifies `messageIndex <= signedIndex` and recomputes
  `signedRoot = branchRoot(messageId, proof, messageIndex)` before hashing the
  checkpoint digest (`AbstractMerkleRootMultisigIsm.sol:33-56`,
  `merkle_root_multisig.go:23-36, 123-134`).
- `MessageIdMultisigIsm`: binds validator signatures directly to `(root, index, messageId)`
  without a Merkle branch (`AbstractMessageIdMultisigIsm.sol:29-41`,
  `message_id_multisig.go:22-31, 119-127`).
-/

namespace MoleCore.Crypto

/-- Collision-resistant binary hash node combiner for Merkle branches. -/
structure PairHash (Hash : Type) where
  combine : Hash → Hash → Hash
  collisionResistant :
    ∀ a₁ b₁ a₂ b₂, combine a₁ b₁ = combine a₂ b₂ → a₁ = a₂ ∧ b₁ = b₂

/-- One sibling step in a Merkle inclusion proof. -/
structure ProofStep (Hash : Type) where
  isRight : Bool
  sibling : Hash
  deriving DecidableEq

/-- Fold a leaf upward through a Merkle branch proof to compute the signed root. -/
def branchRoot {Hash : Type} (ph : PairHash Hash) (leaf : Hash) :
    List (ProofStep Hash) → Hash
  | [] => leaf
  | step :: rest =>
    let parent :=
      if step.isRight then
        ph.combine step.sibling leaf
      else
        ph.combine leaf step.sibling
    branchRoot ph parent rest

/-- Under collision resistance, equal `branchRoot` along the same sibling path binds the leaf. -/
theorem branchRoot_leaf_injective {Hash : Type} (ph : PairHash Hash)
    (path : List (ProofStep Hash)) :
    ∀ leaf₁ leaf₂,
      branchRoot ph leaf₁ path = branchRoot ph leaf₂ path →
      leaf₁ = leaf₂ := by
  induction path with
  | nil =>
    intro leaf₁ leaf₂ h
    exact h
  | cons step rest ih =>
    intro leaf₁ leaf₂ h
    have hparent := ih _ _ h
    cases hdir : step.isRight
    · simp [hdir] at hparent
      exact (ph.collisionResistant _ _ _ _ hparent).1
    · simp [hdir] at hparent
      exact (ph.collisionResistant _ _ _ _ hparent).2

/-- Checkpoint digest produced by `MerkleRootMultisigIsm` for a message at `messageIndex`. -/
structure MerkleRootMetadata (Addr Hash MsgId : Type) where
  merkleTreeHook : Addr
  messageIndex : Nat
  signedIndex : Nat
  signedMessageId : MsgId
  proof : List (ProofStep Hash)

/-- Predicate stating that `MerkleRootMultisigIsm` accepts metadata index ordering and produces `cp`. -/
def MerkleRootIsmCheckpoint {Domain Addr Hash : Type}
    (ph : PairHash Hash)
    (origin : Domain)
    (msgId : Hash)
    (metaData : MerkleRootMetadata Addr Hash Hash)
    (cp : Checkpoint Domain Addr Hash Hash) : Prop :=
  metaData.messageIndex ≤ metaData.signedIndex ∧
  cp = {
    origin := origin
    merkleTreeHook := metaData.merkleTreeHook
    root := branchRoot ph msgId metaData.proof
    index := metaData.signedIndex
    messageId := metaData.signedMessageId
  }

/-- Checkpoint directly bound by `MessageIdMultisigIsm`. -/
def MessageIdIsmCheckpoint {Domain Addr Root MsgId : Type}
    (origin : Domain)
    (merkleTreeHook : Addr)
    (root : Root)
    (index : Nat)
    (msgId : MsgId) : Checkpoint Domain Addr Root MsgId :=
  { origin, merkleTreeHook, root, index, messageId := msgId }

end MoleCore.Crypto
