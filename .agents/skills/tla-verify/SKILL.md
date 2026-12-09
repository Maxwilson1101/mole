---
name: tla-verify
description: >-
  Use when authoring, running, or auditing TLA+ specifications and TLC
  model-checking runs for bounded counterexample discovery, asynchronous
  interleaving and reorg-window analysis, temporal liveness checks (WF_vars),
  deep random simulation (-simulate), or non-deterministic Docker trace
  validation (TraceSpec.tla). Prefer docker-testbed for live container
  reproduction and lean4-verify for unbounded validator-set proofs.
---

# TLA+ and TLC Verification Skill

Use TLA+ and TLC to explore bounded state spaces, produce minimal counterexample traces, validate empirical Docker traces, and test bounded protocol mitigations.

## Workflow

1. **Bootstrap JARs once if missing**:
   ```bash
   bash scripts/setup_tla.sh
   ```
   Installs `formal/tla/tla2tools.jar` and `formal/tla/CommunityModules-deps.jar`.

2. **Place frozen inputs inside the run directory**:
   - Write `.tla` and `.cfg` files under `research/runs/<run_id>/artifacts/spec/` (decompose into focused protocol slices rather than monolithic full-stack specs).
   - Write `research/runs/<run_id>/artifacts/source_map.json` mapping modeled state variables, actions, and invariants to exact `vendor/` file paths and line ranges.
   - Add a self-contained `research/runs/<run_id>/run.sh` wrapper invoking `scripts/run_tla.sh`.

3. **Run audited SANY + TLC verification**:
   ```bash
   bash scripts/run_tla.sh \
     --run-id <run_id> \
     --spec artifacts/spec/<Spec>.tla \
     --cfg artifacts/spec/<Model>.cfg \
     --mode <bfs|simulate|trace> \
     --claim-type <refutation|bounded_check|trace_validation>
   ```
   - For `bfs` + `bounded_check`, pass `--mutation-cfg artifacts/spec/mutation.cfg` (mandatory non-vacuity sabotage check).
   - For `trace` validation against a Docker run's `artifacts/trace.json`, pass `--trace-json <path>` (exported via `IOEnv.TRACE_PATH`) and write a non-deterministic `TraceSpec.tla` using `Json` (`JsonDeserialize` / `ndJsonDeserialize`) to absorb unobserved internal agent steps inside TLC.
   - Exit codes: `0` (accepted), `1` (rejected by anti-slop gate), `3` (infra/SANY fault).
   - Machine outputs are written exclusively under `artifacts/` (`witness.json`, `output.log`, and `counterexample.json` on exit `11`/`12`/`13`). `run_tla.sh` scaffolds `summary.md` only if missing and never overwrites an existing `summary.md`.

4. **Author `research/runs/<run_id>/summary.md`**:
   - Include YAML frontmatter (`id`, `kind: tlc`, `date`, `tags`), the claim and scope, observed state-space/counterexample metrics, path-anchored `[[wikilinks]]` (e.g., `[[runs/baseline-reorg-asymmetry]]`), and a deep-dive table pointing to `artifacts/`.
   - Following Model-Based Test-Case Generation (MBTCG), consider translating high-value `artifacts/counterexample.json` refutations into live `docker-testbed` scenarios.

## Anti-Slop Redlines

- **Bounded Claim Discipline**: Never present a passing TLC run (`tlc_exit_code = 0`) as an unbounded proof across arbitrary validator counts, thresholds, or chain lengths.
- **No Fabricated Guards**: Never add safety guards inside `Next` that do not exist in pinned `vendor/` code, unless explicitly evaluating a proposed mitigation (`claim_type: "bounded_check"`) and documenting every modified guard in `summary.md`.
- **Specification Hygiene**: Define a non-trivial `TypeOK` (tautological `TypeOK == TRUE` is forbidden) and list `TypeOK` under `INVARIANT` in every non-trace `.cfg`. Use stuttering-invariant syntax (`[][Next]_vars`) with explicit `UNCHANGED` clauses.
- **Deadlock and Fairness**: Do not disable deadlock checking (`--no-deadlock-check` / `CHECK_DEADLOCK FALSE`) on reactive protocol models unless terminal states are explicitly required (e.g., `TraceSpec.tla`) and justified in `summary.md`. Use Weak Fairness (`WF_vars`) by default; justify any `SF_vars` in `summary.md`.
- **Anti-Vacuity Gates**: Passing `bfs` runs must have `distinct_states > 1`, zero unjustified dead actions in `-coverage 1` (allowlist justified zero-coverage actions in `source_map.json`), and a passing sabotage `mutation.cfg` (`tlc_exit_code` in `11`/`12`/`13`). `refutation` runs must exit `11`/`12`/`13` with a non-empty `artifacts/counterexample.json`.
- **Clean Workspace**: Route `-metadir` strictly into gitignored `work/tlc-meta/` and never commit state dumps or `_TTrace_` files.
