---
name: tla-verify
description: >-
  Author and audit TLA+ specifications with TLC model checking or trace
  validation. Use when bounded state-space or counterexample analysis is needed.
---

# TLA+ and TLC Verification Skill

Use TLA+ and TLC (`tools/tla/tla2tools.jar` + `CommunityModules-deps.jar`) under `specs/` for bounded counterexample search, asynchronous interleaving/liveness checks, deep simulation, and non-deterministic trace validation against `traces/trace.json`.

## Scope

- Agents SHOULD use this skill for bounded state-space exploration, minimal counterexample synthesis, and live trace alignment; decompose specs into focused protocol slices rather than monolithic models.
- A branch MAY maintain multiple `.tla` modules and `.cfg` configurations under `specs/`, driven by `specs/Makefile` (`make tlc`).

## Workflow

1. **Bootstrap JARs if missing**:
   ```bash
   bash tools/setup.sh --only tla
   ```

2. **Author specifications and run native SANY + TLC**:
   - Place `.tla`, `.cfg`, `source_map.json` (anchoring modeled state/actions to exact `vendor/` file paths and line ranges), and `Makefile` under `specs/`.
   - Route TLC `-metadir` to `mktemp -d`, clean `*_TTrace_*` files on exit, write logs to gitignored `traces/tla/*.log`, and dump counterexamples to `traces/tla/*.json`.
   - Execute natively:
     ```bash
     make tlc
     ```
   - For `trace` validation against `traces/trace.json`, export `TRACE_PATH=$(abspath ../traces/trace.json)` and write a non-deterministic `TraceSpec.tla` using `Json` (`JsonDeserialize` / `ndJsonDeserialize`) to absorb unobserved internal steps inside TLC rather than external log-stitching scripts.
   - Passing `bfs` + `bounded_check` models MUST include a 1-parameter sabotage `mutation.cfg` target to verify non-vacuity.

3. **Audit TLC outputs with bundled `audit.py`**:
   - Run [scripts/audit.py](./scripts/audit.py) (execute directly; do not load into context unless debugging) for each check to verify freshness, `TypeOK`, state counts, `-coverage 1` action coverage, `source_map.json`, `counterexample.json`, and mutation sabotage, emitting `traces/tla/<label>.witness.json`:
     ```bash
     uv run .agents/skills/tla-verify/scripts/audit.py \
       --spec specs/<Spec>.tla \
       --cfg specs/<Model>.cfg \
       --mode <bfs|simulate|trace> \
       --claim-type <refutation|bounded_check|trace_validation> \
       --output-log traces/tla/<log>.log \
       --counterexample traces/tla/<ce>.json \
       --witness-out traces/tla/<label>.witness.json
     ```
   - For `bfs` + `bounded_check`, pass `--mutation-cfg specs/mutation.cfg --mutation-log traces/tla/mutation.log`.
   - Exit codes: `0` (accepted), `1` (rejected by anti-slop gate), `3` (missing log/spec infra fault).

## Redlines

- Agents MUST NOT claim a passing TLC run (`tlc_exit_code = 0`) as an unbounded security proof across arbitrary validator counts, thresholds, or chain lengths.
- Specifications MUST NOT add safety guards inside `Next` that do not exist in pinned `vendor/` code, unless explicitly evaluating a proposed mitigation (`claim_type: "bounded_check"`).
- Every non-trace specification MUST define a non-trivial `TypeOK` (`TypeOK == TRUE` is forbidden) and MUST list `TypeOK` under `INVARIANT` in its `.cfg`.
- Specifications MUST use stuttering-invariant temporal syntax (`[][Next]_vars`) with explicit `UNCHANGED` clauses.
- Agents MUST NOT disable deadlock checking (`CHECK_DEADLOCK FALSE`) on reactive protocol models unless terminal states are structurally required (such as `TraceSpec.tla`).
- Liveness checks MUST use Weak Fairness (`WF_vars`) by default; Strong Fairness (`SF_vars`) MUST NOT be used without explicit justification.
- Passing `bfs` runs MUST explore `distinct_states > 1`, have zero unjustified zero-coverage actions under `-coverage 1` (allowlisted dead actions MUST include reasons in `specs/source_map.json`), and confirm `mutation.cfg` exits in `11`/`12`/`13`. `refutation` runs MUST exit in `11`/`12`/`13` with a non-empty counterexample JSON.
- `specs/Makefile` MUST invoke native `tla2sany.SANY` / `tlc2.TLC` directly and MUST NOT reference `.agents/skills/`.

## Gotchas

- TLC prints `-coverage 1` action counts only when TLC runs to completion or hits a violation; always wrap TLC invocations in `=== [TLC exit=<code>] ===` markers when capturing logs so `audit.py` infers exit codes unambiguously.
- Keep `traces/tla/*.log` gitignored and commit only the structured JSON outputs (`*.witness.json`, `*counterexample.json`) on preserved branches.
