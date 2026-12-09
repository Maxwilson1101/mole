---
trigger: model_decision
description: Use when authoring, reviewing, or running TLA+ specifications and TLC model-checking runs under research/.
---

# TLA+ and TLC Anti-Slop Verification Rules

Apply these rules whenever you author or verify TLA+ specifications (`tool_kind: "tlc"`) in this workspace.

## Scope, Protocol Slicing, and Claim Discipline

- Use TLA+ and TLC for bounded counterexample discovery, asynchronous interleaving and reorg-window analysis, temporal liveness checks (`WF_vars`), deep random simulation (`-simulate`), inductive-invariant debugging, and non-deterministic Docker trace validation.
- Decompose models into focused protocol slices (such as finality and checkpoint-index persistence, ISM composition algebra, or bidirectional relayer liveness) rather than writing monolithic full-stack specifications.
- You MUST NOT present a passing TLC check (`tlc_exit_code = 0`) as an unbounded security proof across arbitrary validator set sizes, thresholds, or chain lengths.
- Every run MUST declare an explicit `claim_type` (`"refutation"`, `"bounded_check"`, or `"trace_validation"`) and `tlc_mode` (`"bfs"`, `"simulate"`, or `"trace"`) in `meta.json` and `artifacts/witness.json`.

## Source Grounding and Smart Casual Trace Alignment

- Every TLA+ run MUST include `artifacts/source_map.json` mapping every modeled state variable, action, and invariant to exact file paths and line ranges in pinned `vendor/hyperlane-monorepo` or `vendor/hyperlane-cosmos` sources (and to an upstream `docker_testbed` `run_id` when available).
- You MUST NOT add safety guards inside `Next` transitions that do not exist in the pinned Hyperlane implementation, unless the run explicitly evaluates a proposed mitigation with `claim_type: "bounded_check"` and documents every modified guard in `summary.md`.
- When validating an empirical `docker_testbed` `artifacts/trace.json`, you SHOULD write a non-deterministic `TraceSpec.tla` module using `Json` (`JsonDeserialize` or `ndJsonDeserialize` via `IOEnv.TRACE_PATH`) that absorbs unobserved internal agent steps inside TLC rather than relying on complex external Python log-stitching scripts.
- Following Model-Based Test-Case Generation (MBTCG), high-value `artifacts/counterexample.json` refutations SHOULD be translated into concrete Foundry unit tests or Docker `scenario.sh` runs to confirm the flaw on live pinned contracts and agents.

## Specification Hygiene

- Every core specification MUST define a non-trivial `TypeOK` invariant bounding every state variable and MUST list `TypeOK` under `INVARIANT` in every non-trace `.cfg` file; tautologies such as `TypeOK == TRUE` are forbidden.
- Every specification MUST use stuttering-invariant temporal syntax (`[][Next]_vars`) and explicitly state `UNCHANGED` variables in every action.
- You MUST NOT disable deadlock checking (`-deadlock` or `CHECK_DEADLOCK FALSE`) on reactive cross-chain protocol models unless terminal states are explicitly required by the scenario (such as `TraceSpec.tla` trace completion) and justified in `summary.md`.
- Liveness specifications MUST use Weak Fairness (`WF_vars`) by default; you MUST NOT use Strong Fairness (`SF_vars`) unless realistic network assumptions justify it in `summary.md`.

## Execution and Anti-Vacuity Gates

- Keep `tla2tools.jar` and `CommunityModules-deps.jar` in `formal/tla/` (bootstrapped via `bash scripts/setup_tla.sh`) and execute runs through `bash scripts/run_tla.sh` (backed by `scripts/tla_audit.py`).
- Every run MUST execute SANY (`tla2sany.SANY`) before invoking `tlc2.TLC`, route `-metadir` strictly into the gitignored `work/tlc-meta` directory, and pass `-dumpTrace json artifacts/counterexample.json`.
- For bounded BFS (`tlc_mode: "bfs"`) and trace runs, TLC MUST pass `-coverage 1`; for deep multi-reorg or multi-message exploration where BFS faces state explosion, use `tlc_mode: "simulate"` (`-simulate num=... -depth ...`).
- For any passing `bfs` run (`tlc_exit_code = 0`), action coverage in `artifacts/output.log` MUST confirm that every modeled protocol and adversary action executed at least once (`zero_coverage_actions` MUST be empty unless explicitly allowlisted with justification in `artifacts/source_map.json`).
- For any passing `claim_type: "bounded_check"` run, `run.sh` MUST execute a companion sabotage configuration (`artifacts/spec/mutation.cfg`) that weakens a defense parameter or injects a known flaw (such as `ReorgPeriod < MaxReorgDepth`) and confirms TLC exits with code `11`, `12`, or `13` (`mutation_check_passed: true`).
- For any `claim_type: "refutation"` run, TLC MUST exit with code `11`, `12`, or `13` and produce a non-empty `artifacts/counterexample.json`.

## Artifact Envelope

- Every TLC run MUST satisfy the `tool_kind: "tlc"` directory layout in [research/README.md](../../research/README.md) (`run.sh`, `meta.json`, `summary.md`, `artifacts/spec/`, `artifacts/source_map.json`, `artifacts/output.log`, `artifacts/witness.json`, and `artifacts/counterexample.json` on violations).
- You MUST NOT commit TLC fingerprint files, `.st` state dumps, or temporary logs inside `research/runs/*/work/`.
