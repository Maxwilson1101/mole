---
id: <run_id>
kind: lean4
date: YYYY-MM-DD
tags: [lean4, unbounded-proof, <topic>]
---

# <run_id>

## Claim & Context

Describe the unbounded theorems proved in `spec/RunSpec.lean` and link related notes with `[[runs/...]]` or `[[memory/...]]`.

## Reproduce

```bash
make -C research/runs/<run_id>
uv run .agents/skills/lean4-verify/scripts/audit_lean.py --run-id <run_id> --entry RunSpec
```

## Outcome & Key Metrics

- **Kernel Verdict**: Record `checkmole` status, theorem names, non-vacuity witnesses, and 3-axiom clean check.

## Directory Map

| Need | File |
| --- | --- |
| Re-run Lean compilation & `checkmole` audit | [Makefile](./Makefile) |
| Inspect Lean proofs & witnesses | [RunSpec.lean](./spec/RunSpec.lean) |
| Audit pinned `vendor/` source anchors | [source_map.json](./source_map.json) |
| Inspect kernel replay & SHA-256 provenance | [axiom_audit.json](./artifacts/axiom_audit.json) |
| Inspect machine witness & build log | [witness.json](./artifacts/witness.json), [output.log](./artifacts/output.log) |
