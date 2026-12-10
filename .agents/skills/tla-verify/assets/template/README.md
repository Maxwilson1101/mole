---
id: <run_id>
kind: tlc
date: YYYY-MM-DD
tags: [tlc, <claim-type>, <topic>]
---

# <run_id>

## Claim & Context

Describe the bounded claim or refutation tested by `spec/<Model>.tla` and link related notes with `[[runs/...]]` or `[[memory/...]]`.

## Reproduce

```bash
make -C research/runs/<run_id>
uv run .agents/skills/tla-verify/scripts/audit_tla.py \
  --run-id <run_id> --spec spec/Model.tla --cfg spec/Model.cfg \
  --mode bfs --claim-type refutation
```

## Outcome & Key Metrics

- **TLC Verdict**: Record `claim_type`, `tlc_mode`, `tlc_exit_code`, distinct states, diameter, and violated property (if any).

## Directory Map

| Need | File |
| --- | --- |
| Re-run audited TLC verification | [Makefile](./Makefile) |
| Inspect TLA+ specification | [spec/](./spec/) |
| Audit pinned `vendor/` source anchors | [source_map.json](./source_map.json) |
| Inspect machine witness & coverage | [witness.json](./artifacts/witness.json) |
| Inspect raw SANY/TLC output | [output.log](./artifacts/output.log) |
| Inspect counterexample trace (on refutation) | [counterexample.json](./artifacts/counterexample.json) |
