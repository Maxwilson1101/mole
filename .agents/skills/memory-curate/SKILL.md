---
name: memory-curate
description: >-
  Distill verified protocol findings, falsified directions, and preserved branch
  references into persistent memory notes. Use when wrapping up or organizing
  research explorations.
---

# Memory Curation Skill

Maintain `memory/` as a concise, flat, git-tracked knowledge base focused on problem-space exploration across `main` and preserved `exp/YYYY-MM-DD/<slug>` experiment branches.

## Structure

- `memory/index.md`: Entry map listing all verified notes, a **Preserved Branches** summary table, and a concise **Open Questions** queue.
- `memory/<slug>.md`: Flat atomic notes covering verified protocol mechanisms, flaws, impossibility results, mitigation trade-offs, and falsified directions.

## Workflow

1. **Orient**: Read `memory/index.md` and the relevant topic notes under `memory/`.
2. **Distill verified outcomes**:
   - For **preserved branches**, record the branch name and commit SHA (for example `` `exp/2026-12-10/reorg-baselines` (`<sha>`) ``) in both the topic note and the **Preserved Branches** table in `memory/index.md`, along with exact pinned `vendor/` source line links.
   - For **falsified or unviable directions**, record why the approach does not work directly in the relevant topic note (or `Open Questions`) as problem-space knowledge; MUST NOT mention or reference discarded branches.
   - Engineering, testbed, and tooling issues SHOULD be resolved directly in code, `AGENTS.md`, or domain skills rather than logged in `memory/`.
   - Retire items from `Open Questions` in `memory/index.md` once answered by verified evidence.
3. **Verify links**:
   - All internal cross-references inside `memory/` MUST use flat `[[wikilinks]]`: `[[index]]` or `[[<slug>]]`.
   - External source citations (`vendor/`, `proofs/`, `testbed/`) MUST use standard relative Markdown links with `#L<start>-L<end>` line anchors where applicable.
   - The `memory-lint` `Stop` hook automatically checks flat structure, links, and index coverage whenever `memory/` has uncommitted changes; you MAY also run `uv run .agents/hooks/memory_lint.py` manually at any time.

## Redlines

- `memory/` MUST remain flat (`memory/index.md` + `memory/<slug>.md`); agents MUST NOT create subdirectories under `memory/`.
- Topic notes under `memory/` MUST contain only verified findings or confirmed unviable directions; unverified hypotheses MUST stay in `Open Questions` inside `memory/index.md`, and discarded branches MUST NOT be referenced.
- Every topic note under `memory/` MUST be linked from `memory/index.md`.

## Gotchas

- Never use prefixed wikilinks (`[[protocol/...]]`, `[[engineering/...]]`, `[[runs/...]]`, `[[memory/...]]`); `memory-lint` rejects them deterministically.
