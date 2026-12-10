---
name: tla-verify
description: >-
  Author and run audited TLA+ and TLC model checks or trace validations. Use
  when bounded state-space or counterexample analysis is needed.
---

# TLA+ and TLC Verification Skill

Use TLA+ and TLC (`formal/tla/tla2tools.jar` + `CommunityModules-deps.jar`) for bounded counterexample discovery, asynchronous interleaving and reorg-window analysis, temporal liveness checks, deep simulation, and non-deterministic Docker trace validation.

## Scope

- Agents SHOULD use this skill for bounded state-space exploration, minimal counterexample synthesis, and Docker trace alignment; use `docker-testbed` for live runtime behavior and `lean4-verify` for unbounded validator-set proofs.
- Specifications SHOULD be decomposed into focused protocol slices rather than monolithic full-stack models.

## Workflow

1. **Bootstrap JARs if missing**:
   ```bash
   bash scripts/setup.sh --only tla
   ```

2. **Stage frozen inputs inside the run directory**:
   - Place `.tla` and `.cfg` files under `research/runs/<run_id>/artifacts/spec/` and add a self-contained `research/runs/<run_id>/run.sh` wrapper invoking `.agents/skills/tla-verify/scripts/run_tla.py`.
   - Every run MUST include `research/runs/<run_id>/artifacts/source_map.json` mapping modeled state variables, actions, and invariants to exact `vendor/` file paths and line ranges.

3. **Run audited SANY + TLC verification**:
   ```bash
   uv run .agents/skills/tla-verify/scripts/run_tla.py \
     --run-id <run_id> \
     --spec artifacts/spec/<Spec>.tla \
     --cfg artifacts/spec/<Model>.cfg \
     --mode <bfs|simulate|trace> \
     --claim-type <refutation|bounded_check|trace_validation>
   ```
   - Passing `bfs` + `bounded_check` runs MUST supply `--mutation-cfg artifacts/spec/mutation.cfg` for the sabotage non-vacuity check.
   - For `trace` validation against a Docker `artifacts/trace.json`, pass `--trace-json <path>` (exported via `IOEnv.TRACE_PATH`); agents SHOULD write a non-deterministic `TraceSpec.tla` using `Json` (`JsonDeserialize` / `ndJsonDeserialize`) to absorb unobserved internal steps inside TLC rather than external log-stitching scripts.
   - `run_tla.py` writes machine outputs exclusively under `artifacts/` (`witness.json`, `output.log`, and `counterexample.json` on exit `11`/`12`/`13`) and MUST NOT overwrite an existing `summary.md`.
   - Exit codes: `0` (accepted), `1` (rejected by anti-slop gate), `3` (infra or SANY fault).

4. **Author `research/runs/<run_id>/summary.md`**:
   - `summary.md` MUST use the four-field YAML frontmatter (`id`, `kind: tlc`, `date`, `tags`) without `status` or `signal`.
   - `summary.md` SHOULD record the claim, state-space or counterexample metrics, path-anchored `[[wikilinks]]`, and a deep-dive map into `artifacts/`.
   - Following Model-Based Test-Case Generation (MBTCG), high-value `artifacts/counterexample.json` refutations SHOULD be translated into live `docker-testbed` scenarios when empirical confirmation is valuable.

## Redlines

- Agents MUST NOT present a passing TLC run (`tlc_exit_code = 0`) as an unbounded security proof across arbitrary validator counts, thresholds, or chain lengths.
- Specifications MUST NOT add safety guards inside `Next` that do not exist in pinned `vendor/` code, unless explicitly evaluating a proposed mitigation (`claim_type: "bounded_check"`) and documenting every modified guard in `summary.md`.
- Every non-trace specification MUST define a non-trivial `TypeOK` (`TypeOK == TRUE` is forbidden) and MUST list `TypeOK` under `INVARIANT` in its `.cfg`.
- Specifications MUST use stuttering-invariant temporal syntax (`[][Next]_vars`) with explicit `UNCHANGED` clauses.
- Agents MUST NOT disable deadlock checking (`--no-deadlock-check` or `CHECK_DEADLOCK FALSE`) on reactive protocol models unless terminal states are explicitly required (such as `TraceSpec.tla`) and justified in `summary.md`.
- Liveness specifications MUST use Weak Fairness (`WF_vars`) by default; Strong Fairness (`SF_vars`) MUST NOT be used unless realistic network assumptions justify it in `summary.md`.
- Passing `bfs` runs MUST explore `distinct_states > 1`, have zero unjustified zero-coverage actions under `-coverage 1` (allowlisted dead actions MUST include reasons in `source_map.json`), and confirm the sabotage `mutation.cfg` exits in `11`/`12`/`13`. `refutation` runs MUST exit in `11`/`12`/`13` with a non-empty `artifacts/counterexample.json`.
- TLC `-metadir` MUST stay inside gitignored `work/tlc-meta/`, and `_TTrace_` files MUST NOT be committed.
