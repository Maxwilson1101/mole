import Mathlib.Data.Finset.Card
import MoleCore.Crypto.Assumptions

/-!
# Unbounded m-of-n Multisig Verification and Quorum Intersection

Formalizes Hyperlane's stateless destination Multisig verification and unbounded
`Finset` quorum-intersection / accountability bounds.

Anchored to:
- `vendor/hyperlane-monorepo/solidity/contracts/isms/multisig/AbstractMultisigIsm.sol:95-123`
- `vendor/hyperlane-cosmos/x/core/01_interchain_security/types/multisig.go:20-54`
-/

namespace MoleCore.Protocol

open MoleCore.Crypto

/-- Configuration of a destination Multisig ISM (`validators`, `threshold`). -/
structure MultisigConfig (V : Type) [DecidableEq V] where
  validators : Finset V
  threshold : Nat
  threshold_pos : 0 < threshold
  threshold_le : threshold ≤ validators.card

/-- Destination `verify()` succeeds iff at least `threshold` distinct validators sign `digest`. -/
def MeetsThreshold {V D : Type} [DecidableEq V]
    (cfg : MultisigConfig V)
    (sig : SignatureAssumptions V D)
    (digest : D) : Prop :=
  ∃ Q : Finset V,
    Q ⊆ cfg.validators ∧
    cfg.threshold ≤ Q.card ∧
    ∀ v ∈ Q, sig.validSig v digest

/-- Fundamental unbounded quorum-intersection cardinality inequality. -/
theorem quorum_intersection_card {V : Type} [DecidableEq V]
    {S Q₁ Q₂ : Finset V}
    (h₁ : Q₁ ⊆ S) (h₂ : Q₂ ⊆ S) :
    Q₁.card + Q₂.card ≤ (Q₁ ∩ Q₂).card + S.card := by
  have hunion : (Q₁ ∪ Q₂).card ≤ S.card :=
    Finset.card_le_card (Finset.union_subset h₁ h₂)
  have hadd : (Q₁ ∩ Q₂).card + (Q₁ ∪ Q₂).card = Q₁.card + Q₂.card :=
    Finset.card_inter_add_card_union Q₁ Q₂
  omega

/-- If `2 * threshold > |V| + |byzantine|`, any two quorums share at least one honest validator. -/
theorem quorum_honest_intersection {V : Type} [DecidableEq V]
    (cfg : MultisigConfig V)
    (byzantine Q₁ Q₂ : Finset V)
    (hQ₁ : Q₁ ⊆ cfg.validators)
    (hQ₂ : Q₂ ⊆ cfg.validators)
    (ht₁ : cfg.threshold ≤ Q₁.card)
    (ht₂ : cfg.threshold ≤ Q₂.card)
    (hbound : cfg.validators.card + byzantine.card < 2 * cfg.threshold) :
    ∃ v, v ∈ Q₁ ∧ v ∈ Q₂ ∧ v ∉ byzantine := by
  by_contra hnone
  push Not at hnone
  have hsub : Q₁ ∩ Q₂ ⊆ byzantine := by
    intro v hv
    rcases Finset.mem_inter.mp hv with ⟨hv₁, hv₂⟩
    exact hnone v hv₁ hv₂
  have hinter_le : (Q₁ ∩ Q₂).card ≤ byzantine.card := Finset.card_le_card hsub
  have hcard := quorum_intersection_card hQ₁ hQ₂
  omega

/-- Under unforgeability and `2 * t > n + f`, two conflicting quorums imply an honest double-signer. -/
theorem conflicting_quorums_imply_honest_double_sign {V D : Type} [DecidableEq V]
    (cfg : MultisigConfig V)
    (sig : SignatureAssumptions V D)
    (byzantine : Finset V)
    (d₁ d₂ : D)
    (hm₁ : MeetsThreshold cfg sig d₁)
    (hm₂ : MeetsThreshold cfg sig d₂)
    (hbound : cfg.validators.card + byzantine.card < 2 * cfg.threshold) :
    ∃ v, v ∈ cfg.validators ∧ v ∉ byzantine ∧ sig.signed v d₁ ∧ sig.signed v d₂ := by
  rcases hm₁ with ⟨Q₁, hQ₁sub, hQ₁card, hQ₁sig⟩
  rcases hm₂ with ⟨Q₂, hQ₂sub, hQ₂card, hQ₂sig⟩
  rcases quorum_honest_intersection cfg byzantine Q₁ Q₂ hQ₁sub hQ₂sub hQ₁card hQ₂card hbound with
    ⟨v, hv₁, hv₂, hvHonest⟩
  exact ⟨v, hQ₁sub hv₁, hvHonest,
    sig.unforgeable v d₁ (hQ₁sig v hv₁),
    sig.unforgeable v d₂ (hQ₂sig v hv₂)⟩

end MoleCore.Protocol
