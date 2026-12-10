---
id: <run_id>
kind: docker_testbed
date: YYYY-MM-DD
tags: [docker, <topic>]
---

# <run_id>

## Claim & Context

Describe the protocol claim or empirical behavior tested and link related notes with `[[runs/...]]` or `[[memory/...]]`.

## Reproduce

```bash
docker compose --env-file .env --env-file research/runs/<run_id>/.env up -d --wait
bash research/runs/<run_id>/scenario.sh
docker compose --env-file .env --env-file research/runs/<run_id>/.env logs --no-color > research/runs/<run_id>/artifacts/logs/compose.log
docker compose --env-file .env --env-file research/runs/<run_id>/.env down -v
```

## Outcome & Key Metrics

- **Observed Verdict**: Summarize concrete tx hashes, block numbers, balances, and trace event count.

## Directory Map

| Need | File |
| --- | --- |
| Configure isolated Compose project & reorg periods | [.env](./.env) |
| Inspect scenario script | [scenario.sh](./scenario.sh) |
| Inspect structured execution trace | [trace.json](./artifacts/trace.json) |
| Inspect machine runtime metadata | [runtime.json](./artifacts/runtime.json) |
