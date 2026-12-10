---
trigger: model_decision
description: Use when authoring, reviewing, or modifying Bash shell scripts (*.sh).
globs:
  - "*.sh"
---

# Shell Script Authoring Rules

All Bash shell scripts (`*.sh`) MUST follow these general-purpose safety, maintainability, and static-analysis rules.

## Safety and Core Bash Syntax

- Executable scripts MUST start with `#!/usr/bin/env bash` and `set -euo pipefail`.
- Shared library files intended to be sourced MUST start with `# shellcheck shell=bash`.
- Scripts MUST double-quote all variable expansions (`"${var}"`). Multi-argument flag sets MUST use Bash arrays (`FLAGS=(...)`) expanded as `"${FLAGS[@]}"` rather than unquoted strings.
- Scripts SHOULD prefer native Bash syntax (`[[ ... ]]`, `$()`, and arithmetic loops `for ((i = 1; i <= N; i++))`) over `[ ... ]`, backticks, and external `$(seq ...)`.
- Under `set -euo pipefail`, avoid `((count++))` when `count` may be `0` (it evaluates to `0` and exits `1`); use `((count += 1))` or `count=$((count + 1))`, and handle expected non-zero exits (such as `grep` finding no match) explicitly.
- Scripts MUST read lines with `IFS= read -r` or `mapfile`/`readarray` rather than unquoted `for x in $(...)` loops that trigger word splitting and globbing.
- Functions MUST declare all internal variables with `local` to avoid polluting global scope.
- Logic exceeding ~150-200 lines or requiring complex data structures or JSON manipulation SHOULD be implemented in Python rather than Bash. Inline `python3 -c` calls MUST pass shell values via positional arguments (`sys.argv`), NEVER via direct string interpolation.

## Arguments, Environment, and Reliability

- Scripts MUST verify required external binaries with `command -v` before executing core logic.
- Option parsers MUST validate `[[ $# -ge 2 ]]` before consuming a flag value, and MUST exit non-zero with a clear usage message when required arguments are missing or unknown flags are passed.
- Loading `.env` files MUST NOT overwrite environment variables already exported by the caller; only unset variables SHOULD receive `.env` defaults.
- Polling and retry loops MUST track completion explicitly and exit non-zero with diagnostic output on stderr if the timeout expires; scripts MUST NOT continue silently after a timed-out loop.
- Files read by external processes or health checks MUST be written atomically via a same-directory temporary file and `mv -f`.
- Scripts that create temporary resources or spawn background processes MUST allocate temp paths via `mktemp` / `mktemp -d` (never hardcoded `/tmp/...` paths) and register `trap` handlers (`EXIT`, `TERM`, `INT`) to clean up resources and terminate plus `wait` on child PIDs.

## Modularity and Static Analysis

- Reusable helpers SHOULD live in a shared library script rather than being duplicated across scripts.
- Repeated `jq` or similar filter invocations SHOULD be wrapped in semantic helper functions inside the library rather than passing single-quoted filter strings through generic wrappers (preventing `SC2016`).
- Scripts sourcing sibling libraries SHOULD resolve `SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"` and source via `"${SCRIPT_DIR}/..."` so runtime paths match `shellcheck -x -P SCRIPTDIR`.
- Every `source` directive SHOULD include a `# shellcheck source=<relative-path>` annotation.
- Before finishing any shell script change, you MUST run `shellcheck -x -P SCRIPTDIR <modified-scripts...>` and resolve all warnings and errors from root cause; `# shellcheck disable=` directives SHOULD NOT be added unless strictly justified.
