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

## Demo Layout

- Reference the starter layout in [assets/template/](assets/template/) (`README.md`, `Makefile`, `source_map.json`).
- Keep authored files (`README.md`, `Makefile`, `spec/`, `source_map.json`) at the run root and machine outputs strictly under `artifacts/` so `make clean && make` reproduces the run cleanly.
- Demo `Makefile`s MUST execute native `tla2sany.SANY` / `tlc2.TLC` directly and MUST NOT hardcode paths back into `.agents/skills/`.

## Workflow

1. **Bootstrap JARs if missing**:
   ```bash
   bash scripts/setup.sh --only tla
   ```

2. **Author frozen inputs and run native SANY + TLC via `Makefile`**:
   - Place `.tla` and `.cfg` files under `research/runs/<run_id>/spec/`, author `research/runs/<run_id>/source_map.json` mapping modeled state variables, actions, and invariants to exact `vendor/` file paths and line ranges, and add a self-contained `research/runs/<run_id>/Makefile` invoking `formal/tla/tla2tools.jar` natively (routing `-metadir` to `mktemp -d` and cleaning `*_TTrace_*` files on exit).
   - Execute the run natively:
     ```bash
     make -C research/runs/<run_id>
     ```
   - Passing `bfs` + `bounded_check` runs MUST include a `mutation` target running `spec/mutation.cfg` into `artifacts/mutation.log` for the sabotage non-vacuity check.
   - For `trace` validation against a Docker `artifacts/trace.json`, export `TRACE_PATH=<path>` in the `Makefile` target; agents SHOULD write a non-deterministic `TraceSpec.tla` using `Json` (`JsonDeserialize` / `ndJsonDeserialize`) to absorb unobserved internal steps inside TLC rather than external log-stitching scripts.

3. **Audit run artifacts with `audit_tla.py`**:
   ```bash
   uv run .agents/skills/tla-verify/scripts/audit_tla.py \
     --run-id <run_id> \
     --spec spec/<Spec>.tla \
     --cfg spec/<Model>.cfg \
     --mode <bfs|simulate|trace> \
     --claim-type <refutation|bounded_check|trace_validation>
   ```
   - For `bfs` + `bounded_check` runs, pass `--mutation-cfg spec/mutation.cfg` (audits `artifacts/mutation.log`).
   - `audit_tla.py` is a pure auditor: it verifies artifact freshness (`spec/` mtime <= logs), `TypeOK`, state counts, `-coverage 1` action coverage, `source_map.json`, `counterexample.json`, and mutation sabotage, writes `artifacts/witness.json`, and NEVER modifies `README.md`.
   - Exit codes: `0` (accepted), `1` (rejected by anti-slop gate), `3` (missing log/spec infra fault).

4. **Author `research/runs/<run_id>/README.md`**:
   - `README.md` MUST use the four-field YAML frontmatter (`id`, `kind: tlc`, `date`, `tags`) without `status` or `signal`.
   - `README.md` SHOULD record the claim, reproduce command (`make -C research/runs/<run_id>`), state-space or counterexample metrics, path-anchored `[[wikilinks]]`, and a directory map.
   - Following Model-Based Test-Case Generation (MBTCG), high-value `artifacts/counterexample.json` refutations SHOULD be translated into live `docker-testbed` scenarios when empirical confirmation is valuable.

## Redlines

- Agents MUST NOT present a passing TLC run (`tlc_exit_code = 0`) as an unbounded security proof across arbitrary validator counts, thresholds, or chain lengths.
- Specifications MUST NOT add safety guards inside `Next` that do not exist in pinned `vendor/` code, unless explicitly evaluating a proposed mitigation (`claim_type: "bounded_check"`) and documenting every modified guard in `README.md`.
- Every non-trace specification MUST define a non-trivial `TypeOK` (`TypeOK == TRUE` is forbidden) and MUST list `TypeOK` under `INVARIANT` in its `.cfg`.
- Specifications MUST use stuttering-invariant temporal syntax (`[][Next]_vars`) with explicit `UNCHANGED` clauses.
- Agents MUST NOT disable deadlock checking (`--no-deadlock-check` or `CHECK_DEADLOCK FALSE`) on reactive protocol models unless terminal states are explicitly required (such as `TraceSpec.tla`) and justified in `README.md`.
- Liveness specifications MUST use Weak Fairness (`WF_vars`) by default; Strong Fairness (`SF_vars`) MUST NOT be used unless realistic network assumptions justify it in `README.md`.
- Passing `bfs` runs MUST explore `distinct_states > 1`, have zero unjustified zero-coverage actions under `-coverage 1` (allowlisted dead actions MUST include reasons in `source_map.json`), and confirm the sabotage `mutation.cfg` exits in `11`/`12`/`13`. `refutation` runs MUST exit in `11`/`12`/`13` with a non-empty `artifacts/counterexample.json`.
- Ephemeral TLC `-metadir` scratch MUST stay in `/tmp` (never inside `<run_id>/work/`), and `_TTrace_` files MUST NOT be committed.
