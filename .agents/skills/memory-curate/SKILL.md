---
name: memory-curate
description: >-
  Distill verified findings, branch references, and dead-end lessons into
  persistent memory notes. Use when wrapping up or organizing research branches.
---

# Memory Curation Skill

Maintain `memory/` as a concise, git-tracked knowledge base over `main` and preserved `exp/YYYY-MM-DD/<slug>` experiment branches.

## Structure

- `memory/index.md`: Entry map listing all verified notes, a **Preserved Branches** summary table, and a concise **Open Questions** queue.
- `memory/protocol/`: Atomic verified protocol mechanisms, flaws, impossibility results, and mitigation trade-offs.
- `memory/engineering/`: Atomic verified testbed, agent, formal-tooling, and negative/dead-end operational lessons.

## Workflow

1. **Orient**: Read `memory/index.md` and the relevant topic notes under `memory/protocol/` or `memory/engineering/`.
2. **Distill verified outcomes**:
   - For **preserved branches**, record the branch name and commit SHA (for example `` `exp/2026-12-10/reorg-baselines` (`<sha>`) ``) in both the topic note and the **Preserved Branches** table in `memory/index.md`, along with exact pinned `vendor/` source line links.
   - For **discarded or failed branches**, distill why the hypothesis failed or which engineering dead end was hit directly into the matching topic note (or `Open Questions`) before deleting the branch; MUST NOT leave dangling references to deleted branches.
   - Retire items from `Open Questions` in `memory/index.md` once answered by verified evidence.
3. **Verify links**:
   - All internal cross-references inside `memory/` MUST use path-anchored `[[wikilinks]]` relative to `memory/`: `[[index]]`, `[[protocol/<slug>]]`, `[[engineering/<slug>]]`.
   - External source citations (`vendor/`, `proofs/`, `testbed/`) MUST use standard relative Markdown links with `#L<start>-L<end>` line anchors where applicable.
   - The `memory-lint` `Stop` hook automatically checks all links and index coverage whenever `memory/` has uncommitted changes; you MAY also run `python3 .agents/hooks/memory_lint.py` manually at any time.

## Redlines

- Topic notes under `memory/protocol/` and `memory/engineering/` MUST contain only verified findings or confirmed negative results; unverified hypotheses MUST stay in `Open Questions` inside `memory/index.md`.
- Every topic note under `memory/protocol/` and `memory/engineering/` MUST be linked from `memory/index.md`.

## Gotchas

- Never use obsolete `[[runs/...]]` or `[[memory/...]]` wikilink prefixes; `memory-lint` rejects them deterministically.
