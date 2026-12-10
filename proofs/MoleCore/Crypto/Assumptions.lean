/-!
# Explicit Cryptographic Assumptions for Hyperlane Default Multisig ISMs

Pass cryptographic hardness properties as explicit Lean `structure` parameters
rather than global `axiom` declarations so every premise remains auditable in
theorem signatures and passes `checkmole`'s 3-axiom allowlist.

Anchored to:
- `vendor/hyperlane-cosmos/x/core/01_interchain_security/types/merkle_root_multisig.go:163-183`
- `vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol:95-123`
-/

namespace MoleCore.Crypto

/-- Hyperlane checkpoint domain separator: `(origin, merkleTreeHook)`. -/
structure DomainSeparator (Domain Addr : Type) where
  origin : Domain
  merkleTreeHook : Addr
  deriving DecidableEq

/-- Explicit domain-separation injectivity assumption (`keccak256(origin, hook, "HYPERLANE")`). -/
structure DomainSeparationAssumptions (Domain Addr Digest : Type) where
  domainHash : DomainSeparator Domain Addr → Digest
  injective : ∀ d₁ d₂, domainHash d₁ = domainHash d₂ → d₁ = d₂

/-- Explicit hash collision-resistance assumption. -/
structure HashAssumptions (Input Digest : Type) where
  hash : Input → Digest
  collisionResistant : ∀ a b, hash a = hash b → a = b

/-- Hyperlane validator checkpoint signed by Multisig ISM validators. -/
structure Checkpoint (Domain Addr Root MsgId : Type) where
  origin : Domain
  merkleTreeHook : Addr
  root : Root
  index : Nat
  messageId : MsgId
  deriving DecidableEq

/-- Explicit symbolic EUF-CMA unforgeability assumption for validator ECDSA signatures. -/
structure SignatureAssumptions (Validator Digest : Type) where
  signed : Validator → Digest → Prop
  validSig : Validator → Digest → Prop
  unforgeable : ∀ v d, validSig v d → signed v d

end MoleCore.Crypto
