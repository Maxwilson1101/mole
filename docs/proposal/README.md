# Proposals (`docs/proposal/`)

This directory holds macro, forward-looking design proposals for Mole's long-term evolution rather than live documentation of the active workspace (see [README.md](../../README.md) and [AGENTS.md](../../AGENTS.md)).

## Phased Research Strategy

Jumping straight into full automation before the underlying research methodology, verification baselines, and agent configuration are mature is a mistake. Mole therefore separates its evolution into two phases:

1. **Current Phase — Agent-Assisted Research**: Build and stabilize the human-in-the-loop research setup first—clean branch-isolated monorepo starter (`main` + `exp/YYYY-MM-DD/<slug>`), deterministic verification baselines (`testbed/`, `specs/`, `proofs/`), modular skills (`.agents/skills/`), and flat problem-space curation (`memory/`).
2. **Future Phase — Autoresearch (`agy` `run_workflow`)**: Once the agent-assisted research configuration and verification gates are proven solid in practice, layer Antigravity (`agy`) `run_workflow` orchestration on top to evolve toward an automated protocol-checking workflow. Proposals in this directory (such as [autoresearch-architecture.md](./autoresearch-architecture.md)) record design ideas for that subsequent phase.
