---
trigger: model_decision
description: Use when authoring, reviewing, or modifying SKILL.md files.
---

# Skill Authoring Rules

All workspace skills (`.agents/skills/<name>/SKILL.md`) MUST follow these frontmatter, normative-language, and progressive-disclosure standards.

## Rules for `description`

- `description` MUST be a concise `What + When` summary of 1-2 short sentences (roughly 15-30 words) stating only what the skill does and when to activate it.
- `description` MUST NOT contain file paths, CLI flags, specific module/library/container names, procedural steps, or cross-skill comparisons; all operational details and tool boundaries MUST live in the `SKILL.md` body.

## RFC 2119 Requirement Levels

- Normative guidance in the `SKILL.md` body MUST use uppercase RFC 2119 keywords (`MUST`, `MUST NOT`, `SHOULD`, `SHOULD NOT`, `MAY`).
- Authors MUST reserve `MUST` and `MUST NOT` strictly for hard invariants, safety boundaries, and non-negotiable verification gates. Overusing `MUST` for soft preferences dilutes critical constraints.
- Authors SHOULD use `SHOULD` and `SHOULD NOT` for strong defaults, recommended patterns, and selection heuristics.
- Authors MAY use `MAY` for genuinely optional flags, alternative approaches, or exploratory freedom.

## Progressive Disclosure and Scope

- `SKILL.md` SHOULD stay focused on activation boundaries, runnable workflow entrypoints, and non-negotiable redlines.
- Bulky manuals, templates, or reference tables SHOULD be placed in sibling `references/` or `examples/` subdirectories and linked from `SKILL.md` rather than inlined.
