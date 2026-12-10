# Proposal: Mole Autoresearch System Architecture

## 1. Context and Motivation

Maintaining per-experiment `<run_id>` directories under `research/runs/` creates structural friction when combining empirical testbeds, TLA+/TLC models, and Lean 4 proofs in open-ended protocol research:

- Duplicating `Makefile`s, `.env` files, `README.md` frontmatter, and `spec/` folders per run adds boilerplate and splits Lean 4 files outside the Lake workspace (breaking native `lake build` and editor LSP support).
- Mixing multi-tier experiments across separate `<run_id>` folders forces artificial cross-run path wiring when a single hypothesis needs Docker trace capture, TLA+ trace/BFS checking, and Lean 4 proofs together.

This architecture adopts a **branch-isolated monorepo starter, skill-as-tool, git-tracked memory** model:

- **`main` as a Clean Monorepo Starter**: Holds only shared infrastructure (`testbed/`, `proofs/MoleCore/`, `tools/`, `vendor/`, `.agents/`, root `Makefile`) and git-tracked `memory/`.
- **Git Branches as Experiment Isolation (`exp/YYYY-MM-DD/<slug>`)**: Each exploration lives on a dedicated branch combining `testbed/` (at most one active testbed per branch), `specs/`, `proofs/Experiments/`, and `traces/` freely. Valuable branches remain in Git as reproducible snapshots; failed or low-signal branches distill their lessons into `memory/` and are deleted.
- **Deterministic Hooks vs. Probabilistic Skills**: Zero-tolerance guardrails (`vendor-guard`, `memory-lint`) run deterministically via Antigravity `.agents/hooks.json`, while domain workflows and active sampling/auditing scripts (`capture_trace.py`, `tla-verify/scripts/audit.py`, `lean4-verify/scripts/audit.py`) live inside `.agents/skills/`.

---

## 2. Repository Topology (Polyglot Formal-Verification Monorepo)

```text
mole/
├── AGENTS.md                   # Minimal orientation map
├── README.md                   # Research objective, protocol scope, core invariants
├── Makefile                    # Native polyglot entrypoints (setup / testbed / tlc / lean)
├── testbed/                    # Single Docker Compose + Eth/Cosmos infra + branch scenario
├── specs/                      # TLA+ specifications, cfgs, source_map.json, specs/Makefile
├── proofs/                     # Single native Lean 4 Lake project (MoleCore + CheckMole + Experiments/)
├── traces/                     # Cross-tool structured evidence (trace.json, tla/*.json, lean/*.json)
├── memory/                     # Git-tracked distilled knowledge (index.md, protocol/, engineering/)
├── tools/                      # setup.sh + gitignored TLA+ jars (tools/tla/)
├── vendor/                     # Read-only pinned submodules (enforced by vendor-guard hook)
└── .agents/
    ├── hooks.json              # PreToolUse vendor-guard + Stop memory-lint
    ├── hooks/                  # vendor_guard.py, memory_lint.py
    └── skills/                 # docker-testbed, tla-verify, lean4-verify, memory-curate
```

---

## 3. Verification Tracks and Evidence Policy

- **Empirical Testbed (`testbed/`)**: One Compose stack (`testbed/docker-compose.yml` + `testbed/.env`) per branch using dynamic `127.0.0.1:0` loopback ports and overridable `COMPOSE_PROJECT_NAME` (worktree-safe). Ephemeral container files stay in gitignored `testbed/.runtime/`; structured traces captured via `.agents/skills/docker-testbed/scripts/capture_trace.py` live in `traces/trace.json`.
- **Bounded Model Checking (`specs/`)**: Native SANY + TLC (`make tlc`) with `tools/tla/` JARs and `/tmp` `-metadir`. Audited by `.agents/skills/tla-verify/scripts/audit.py` (freshness, non-trivial `TypeOK`, `-coverage 1`, `source_map.json`, counterexamples, and `mutation.cfg` non-vacuity), writing `traces/tla/*.witness.json`.
- **Unbounded Proofs (`proofs/`)**: Single Lake workspace (`proofs/lakefile.toml`) containing `MoleCore`, `CheckMole`, and branch modules under `proofs/Experiments/`. Built and kernel-replayed via `make lean`, audited by `.agents/skills/lean4-verify/scripts/audit.py` (3-axiom allowlist, non-vacuity witness coupling, `source_map.json`, SHA-256 provenance), writing `traces/lean/*.{checkmole,axiom_audit,witness}.json`.
- **Git Tracking Policy**: Preserved branches commit structured JSON evidence under `traces/` (`trace.json`, `tla/*.json`, `lean/*.json`), while verbose logs (`traces/**/*.log`), `testbed/.runtime/`, `specs/*_TTrace_*`, `tools/tla/*.jar`, and `proofs/.lake/` remain gitignored.

---

## 4. Hooks and Skills Separation

- **`.agents/hooks.json` (Deterministic Enforcement)**:
  - `vendor-guard` (`PreToolUse` on `write_file|edit_file`): Hard-denies writes under `vendor/`.
  - `memory-lint` (`Stop`): Fast-path stdlib linter validating `memory/` `[[wikilinks]]`, relative links, and `memory/index.md` coverage whenever `memory/` has uncommitted edits.
- **`.agents/skills/` (On-Demand Domain Capabilities)**:
  - `docker-testbed`: `SKILL.md` + `scripts/capture_trace.py`
  - `tla-verify`: `SKILL.md` + `scripts/audit.py`
  - `lean4-verify`: `SKILL.md` + `scripts/audit.py`
  - `memory-curate`: `SKILL.md`
