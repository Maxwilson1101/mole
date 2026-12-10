---
trigger: model_decision
description: >-
  Standards for authoring project-evolution proposals and formatting workflow
  evolution commits. Use when drafting or revising proposals, or committing
  non-research repository changes.
---

# Project Evolution Rules (Proposals & Evolution Commits)

These rules govern how Mole records macro architectural evolution—both in forward-looking proposals under `docs/proposal/` and in Git commit history—so future sessions and eventual `autoresearch` workflows can inspect past trade-offs and rejected designs without repeating dead ends.

## 1. Macro Proposal Authoring (`docs/proposal/`)

### Grounding and Challenge Before Drafting

- Before drafting or revising a proposal, you MUST inspect current `README.md`, `AGENTS.md`, and prior workflow evolution commits on `main` (`git log main --extended-regexp --invert-grep --grep="^docs\(memory\):"`) plus recorded `Rejected:` trailers to recover historical constraints and previously rejected designs.
- Do NOT write a polished long-form proposal immediately from a brief prompt. First surface non-obvious assumptions, non-goals, and concrete reasons *not* to build or adopt the change yet (or simpler alternatives), letting the user decide the trade-offs before compiling the document.
- Prefer an independent review pass (fresh context or read-only reviewer) to strip vague filler, challenge premature abstraction, and verify that every listed trade-off is concrete rather than decorative.

### Abstraction Level and Required Content

- Proposals MUST stay at the macro architectural level: problem motivation, system boundaries, core invariants, alternatives considered with concrete trade-offs, and readiness/exit criteria (observable signals that justify starting the proposed phase) plus migration/rollback considerations.
- Proposals MUST include a `Status` line near the top (`Draft`, `Deferred`, `Active`, or `Superseded`).
- Proposals MUST include an explicit **Non-Goals** section and an **Alternatives Considered** section stating why rejected options were not chosen.
- Proposals MUST NOT hardcode volatile implementation details (such as live repository directory trees, exact script filenames, or hook internals) that go stale on routine refactors.
- Routine refactors of the active workspace MUST NOT rewrite or sync files under `docs/proposal/` unless the user explicitly asks to revise a proposal.

## 2. Evolution Commit Schema

### Scope and Separation

On `main`, **every commit is workflow/system evolution by default**—including infrastructure fixes, verification harness hardening, repo/`Makefile`/`tools/` adjustments, `.agents/` or `AGENTS.md` updates, `docs/proposal/` changes, and structural changes to `memory/` (`refactor(memory):`, `feat(memory):`, `fix(memory):`).

Separate research work cleanly so evolution history is searchable by simple exclusion:

- **Research content updates under `memory/`**: MUST use the reserved subject prefix **`docs(memory): <summary>`** (for distilling verified findings, updating preserved branch links, or editing open questions), with no evolution trailers. MUST NOT use `docs(memory):` for structural or tooling changes to `memory/`.
- **Exploratory experiment branches (`exp/YYYY-MM-DD/<slug>`)**: Use normal Conventional Commits without evolution trailers.
- **All other commits on `main` (workflow evolution)**: Use Conventional Commits `<type>(<scope>): <summary>` where `<scope>` names the area (for example `repo`, `agents`, `skills`, `rules`, `hooks`, `memory`, `docker-testbed`, `tla`, `lean`, `proposal`, `autoresearch`), and append evolution Git trailers in the commit body.

### Format (Conventional Subject + Git Trailers)

```text
<type>(<scope>): <concise summary>

Why: <single-line root motivation or problem solved>
Rejected: <rejected alternative and concise reason>
Supersedes: <short-sha>
Proposal: <filename under docs/proposal/>
```

Trailer rules:

- **`Why` (REQUIRED)**: One concise line stating the root structural motivation (what broke or what constraint drove the change), not a restatement of the diff.
- **`Rejected` (OPTIONAL, repeatable)**: Include whenever a real alternative (including keeping the status quo or a heavier abstraction) was considered and rejected; state both the option and why it was rejected.
- **`Supersedes` (OPTIONAL, repeatable)**: Short commit SHA of an earlier evolution commit whose mechanism this change replaces.
- **`Proposal` (OPTIONAL)**: Basename of a related proposal under `docs/proposal/` (e.g., `autoresearch-architecture.md`).

### Searching Evolution History

Use native Git queries against `main` whenever orienting on past design evolution or before authoring a new proposal:

```bash
# List all workflow/system evolution commits on main (including historical commits)
git log main --extended-regexp --invert-grep --grep="^docs\(memory\):" --oneline

# Filter workflow evolution by scope/area (e.g. agents/rules/skills/hooks)
git log main --extended-regexp --grep="^[a-z]+\((agents|rules|skills|hooks)\):" --oneline

# Inspect evolution commits with Why and Rejected trailers
git log main --extended-regexp --invert-grep --grep="^docs\(memory\):" --format="%h %ad %s%n  %(trailers:key=Why,key=Rejected,separator=%x0a  )" --date=short

# Extract every recorded rejected design alternative across history
git log main --grep="^Rejected:" --format="%h %s%n  %(trailers:key=Rejected,separator=%x0a  )"
```
