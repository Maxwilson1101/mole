# Testbed and Formal Tooling Baselines

Verified operational lessons distilled from the initial empirical, TLC, and Lean 4 baselines.

## Docker Testbed Isolation

- Branches `smoke` (`5cf4ba4`) and `exp/2026-12-10/reorg-baselines` (`348c01c`) confirmed clean bidirectional (`Eth <-> Cosmos`) delivery and controlled `anvil_reorg` fault injection on pinned `hyperlane-monorepo@agents-v4.0.0` and `hyperlane-cosmos@v1.1.0` containers using `testbed/docker-compose.yml` + `testbed/.env` with dynamic `127.0.0.1:0` loopback ports (`docker compose -f testbed/docker-compose.yml port`).
- Keep container-internal RPC addresses fixed (`http://eth-pos:8545`, `http://cosmos-pbft:26657`) while executing `cast` and `hypd` inside running containers via native `docker compose -f testbed/docker-compose.yml exec -T eth-pos cast` / `exec -T cosmos-pbft hypd`.

## Smart Casual TLA+ Trace Alignment

- Branch `exp/2026-12-10/reorg-baselines` (`specs/TraceSpec.tla`) demonstrated that validating a live Docker `traces/trace.json` works cleanly via a non-deterministic `TraceSpec.tla` reading `IOEnv.TRACE_PATH` with `JsonDeserialize` / `ndJsonDeserialize`, absorbing unobserved internal validator/relayer steps inside TLC (`56` distinct states, depth `47`) rather than writing brittle log-stitching parsers.
- For passing bounded defense models (`specs/DefenseGuarded.cfg`), pairing `-coverage 1` with a 1-parameter sabotage `specs/mutation.cfg` (`ReorgPeriod = 1 < MaxReorgDepth = 2`) reliably catches vacuous specs and dead actions.

## Lean 4 Kernel Audit Hygiene

- The single Lake project under `proofs/` (`MoleCore` + `Mathlib4 v4.35.0` + `CheckMole.lean` + `Experiments/`) compiles experiment modules directly via `lake build` and kernel-replays them with `checkmole`.
- Application-coupled witnesses (`witness_*` invoking the main theorem on non-degenerate `Fin 3, t = 2` domains) enforce non-vacuity directly in the Lean kernel term under the strict `[propext, Classical.choice, Quot.sound]` allowlist.
