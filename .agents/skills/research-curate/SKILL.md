---
name: research-curate
description: >-
  Use when curating research/runs/ into research/runs/index.md and
  research/memory/, distilling verified protocol insights or testbed lessons
  into atomic wiki notes, marking superseded or low-signal runs, or auditing
  research layout and wikilinks with scripts/lint_research.py.
---

# Research Curation Skill

Maintain `research/runs/index.md` and `research/memory/` as high-signal, progressive-disclosure maps over immutable run directories.

## Workflow

1. **Inspect recent or unindexed runs**:
   - Read `research/runs/index.md`, `research/memory/index.md`, and the `summary.md` of any new or unindexed run under `research/runs/`.
   - Drill into `artifacts/` only when verifying specific metrics, theorem names, or `vendor/` anchors.

2. **Curate `research/runs/index.md` (without mutating old runs)**:
   - Keep completed `research/runs/<run_id>/` directories immutable; do not retroactively add self-rating tags to old `summary.md` files.
   - Organize `runs/index.md` into two clear groups:
     - **Key Runs**: Currently authoritative empirical, bounded-model, and unbounded-proof baselines/results.
     - **Superseded or Low-Signal Runs**: Smoke tests, exploratory detours, or superseded baselines, with a concise one-line rationale (e.g., `smoke test only`, `superseded by [[runs/...]]`) so future sessions can skip them by default.

3. **Distill verified knowledge into `research/memory/`**:
   - Store only verified findings in atomic topic notes under `research/memory/protocol/` (protocol mechanisms, structural flaws, trade-offs, finality boundaries) and `research/memory/engineering/` (Hyperlane v4 agent quirks, testbed wiring, formal tooling lessons).
   - Ground every claim with path-anchored `[[runs/<run_id>]]` wikilinks and exact pinned `vendor/` source line links.
   - Update `research/memory/index.md` to index all topic notes and keep the trailing `Open Questions` section concise (retire questions once answered by verified runs).

4. **Run deterministic lint**:
   ```bash
   uv run scripts/lint_research.py
   ```
   Resolve every reported issue (missing or malformed frontmatter, unresolved `[[wikilink]]`, or run directory missing from `research/runs/index.md`) before finishing.
