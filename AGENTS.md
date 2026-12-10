# AGENTS.md

Read [README.md](README.md) for the research objective, protocol scope, and core invariants.

Start from [memory/index.md](memory/index.md) to orient on verified insights, preserved experiment branches, and open questions.

Use `main` as a clean monorepo starter and isolate exploratory work on `exp/YYYY-MM-DD/<slug>` git branches; combine `testbed/` (at most one active testbed per branch), `specs/`, `proofs/`, and `traces/` as needed.

Treat [docs/proposal/](docs/proposal/README.md) as macro, forward-looking design proposals rather than live documentation.

## Verification Baselines

- **Docker testbed**: Keep host ports bound dynamically to `127.0.0.1:0` (query via `docker compose -f testbed/docker-compose.yml port`), keep container-internal RPC addresses fixed (`http://eth-pos:8545`, `http://cosmos-pbft:26657`), and run chain CLIs inside containers via `docker compose -f testbed/docker-compose.yml exec -T`.
- **TLA+ / TLC**: Validate live `traces/trace.json` via a non-deterministic `TraceSpec.tla` reading `IOEnv.TRACE_PATH` (`JsonDeserialize` / `ndJsonDeserialize`) rather than external log-stitching parsers; pair passing bounded defense models with `-coverage 1` and a 1-parameter sabotage `mutation.cfg` non-vacuity check.
- **Lean 4**: Author and kernel-replay proofs inside the single `proofs/` Lake project (`MoleCore` + `checkmole`), keep all verified theorems and witnesses within the strict `[propext, Classical.choice, Quot.sound]` allowlist, and include application-coupled non-degenerate `witness_*` theorems to enforce non-vacuity directly in the kernel.
