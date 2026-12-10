---
name: research-curate
description: >-
  Curate completed research runs into index maps and atomic memory notes. Use
  when organizing runs, distilling verified findings, or auditing research links.
---

# Research Curation Skill

Maintain `research/runs/index.md` and `research/memory/` as concise, progressive-disclosure maps over immutable run directories.

## Workflow

1. **Inspect recent or unindexed runs**:
   - Read `research/runs/index.md`, `research/memory/index.md`, and the `README.md` of any new or unindexed run under `research/runs/`.
   - Agents SHOULD open files under `spec/` or `artifacts/` only when verifying specific metrics, theorem names, or `vendor/` anchors.

2. **Curate `research/runs/index.md`**:
   - Completed `research/runs/<run_id>/` directories MUST remain immutable; agents MUST NOT add retrospective `status` or `signal` fields to old `README.md` files.
   - `research/runs/index.md` MUST list every run directory under either **Key Runs** (authoritative baselines and findings) or **Superseded or Low-Signal Runs** (with a one-line skip rationale such as `smoke test only` or `superseded by [[runs/...]]`).

3. **Distill verified knowledge into `research/memory/`**:
   - Topic notes under `research/memory/protocol/` and `research/memory/engineering/` MUST contain only verified findings; unverified research directions MUST stay confined to the concise `Open Questions` section of `research/memory/index.md`.
   - Every distilled claim SHOULD cite path-anchored `[[runs/<run_id>]]` wikilinks and exact pinned `vendor/` source lines.
   - Agents MUST keep `research/memory/index.md` synchronized with every topic note and SHOULD retire entries from `Open Questions` once answered by verified runs.

4. **Run deterministic lint**:
   ```bash
   uv run .agents/skills/research-curate/scripts/lint_research.py
   ```
   Agents MUST run `.agents/skills/research-curate/scripts/lint_research.py` and resolve all reported frontmatter, wikilink, or index-coverage errors before finishing.
