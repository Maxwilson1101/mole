#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./lib.sh
source "${SCRIPT_DIR}/lib.sh"

TLA_DIR="${MOLE_ROOT_DIR}/formal/tla"
TLA2TOOLS_JAR="${TLA_DIR}/tla2tools.jar"
COMMUNITY_JAR="${TLA_DIR}/CommunityModules-deps.jar"

RUN_ID=""
RUN_DIR=""
SPEC_ARG=""
CFG_ARG=""
TLC_MODE="bfs"
CLAIM_TYPE=""
MUTATION_CFG_ARG=""
TRACE_JSON_ARG=""
DRAFT_REF=""
WORKERS="auto"
SIM_NUM="1000"
SIM_DEPTH="30"
NO_DEADLOCK_CHECK=0
JSON_OUTPUT=0
UPSTREAM_RUNS=()

usage() {
  cat >&2 <<'EOF'
Usage: scripts/run_tla.sh --run-id <id> --spec <Spec.tla> --cfg <Spec.cfg> [options]

Required:
  --run-id <id>                 Unique run identifier (default dir: research/runs/<id>/)
  --spec <path>                 TLA+ specification file (.tla)
  --cfg <path>                  TLC configuration file (.cfg)

Options:
  --run-dir <path>              Override run directory path
  --mode <bfs|simulate|trace>   TLC execution mode (default: bfs)
  --claim-type <type>           refutation | bounded_check | trace_validation
  --mutation-cfg <path>         Sabotage .cfg for non-vacuity check (required for bfs bounded_check)
  --trace-json <path>           Path to trace JSON exported via IOEnv.TRACE_PATH
  --upstream-run <id>           Upstream run ID (may be specified multiple times)
  --draft-ref <path>            Optional related draft path recorded in meta.json
  --workers <val>               TLC worker count (default: auto)
  --sim-num <int>               TLC simulation trace count (default: 1000)
  --sim-depth <int>             TLC simulation max depth (default: 30)
  --no-deadlock-check           Pass -deadlock to TLC (use only for terminating/trace models)
  --json                        Emit machine-readable audit JSON on stdout

Exit codes:
  0  ACCEPTED (TLC outcome matches claim_type and all anti-slop gates passed)
  1  REJECTED (anti-slop gate failure, unexpected TLC exit, dead action, or bad source_map)
  3  INFRA_FAULT (missing JARs/commands/files or SANY syntax failure)
EOF
  exit 3
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --run-id)
      [[ $# -ge 2 ]] || usage
      RUN_ID="$2"
      shift 2
      ;;
    --run-dir)
      [[ $# -ge 2 ]] || usage
      RUN_DIR="$2"
      shift 2
      ;;
    --spec)
      [[ $# -ge 2 ]] || usage
      SPEC_ARG="$2"
      shift 2
      ;;
    --cfg)
      [[ $# -ge 2 ]] || usage
      CFG_ARG="$2"
      shift 2
      ;;
    --mode)
      [[ $# -ge 2 ]] || usage
      TLC_MODE="$2"
      shift 2
      ;;
    --claim-type)
      [[ $# -ge 2 ]] || usage
      CLAIM_TYPE="$2"
      shift 2
      ;;
    --mutation-cfg)
      [[ $# -ge 2 ]] || usage
      MUTATION_CFG_ARG="$2"
      shift 2
      ;;
    --trace-json)
      [[ $# -ge 2 ]] || usage
      TRACE_JSON_ARG="$2"
      shift 2
      ;;
    --upstream-run)
      [[ $# -ge 2 ]] || usage
      UPSTREAM_RUNS+=("$2")
      shift 2
      ;;
    --draft-ref)
      [[ $# -ge 2 ]] || usage
      DRAFT_REF="$2"
      shift 2
      ;;
    --workers)
      [[ $# -ge 2 ]] || usage
      WORKERS="$2"
      shift 2
      ;;
    --sim-num)
      [[ $# -ge 2 ]] || usage
      SIM_NUM="$2"
      shift 2
      ;;
    --sim-depth)
      [[ $# -ge 2 ]] || usage
      SIM_DEPTH="$2"
      shift 2
      ;;
    --no-deadlock-check)
      NO_DEADLOCK_CHECK=1
      shift
      ;;
    --json)
      JSON_OUTPUT=1
      shift
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "[INFRA_FAULT] Unknown argument: $1" >&2
      usage
      ;;
  esac
done

[[ -n "${RUN_ID}" && -n "${SPEC_ARG}" && -n "${CFG_ARG}" ]] || usage

case "${TLC_MODE}" in
  bfs|simulate|trace) ;;
  *)
    echo "[INFRA_FAULT] Invalid --mode '${TLC_MODE}'. Must be bfs, simulate, or trace." >&2
    exit 3
    ;;
esac

if [[ -z "${CLAIM_TYPE}" ]]; then
  if [[ "${TLC_MODE}" == "trace" ]]; then
    CLAIM_TYPE="trace_validation"
  else
    CLAIM_TYPE="bounded_check"
  fi
fi

case "${CLAIM_TYPE}" in
  refutation|bounded_check|trace_validation) ;;
  *)
    echo "[INFRA_FAULT] Invalid --claim-type '${CLAIM_TYPE}'." >&2
    exit 3
    ;;
esac

for cmd in java python3; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "[INFRA_FAULT] Required command not found: ${cmd}" >&2
    exit 3
  fi
done

if [[ ! -s "${TLA2TOOLS_JAR}" || ! -s "${COMMUNITY_JAR}" ]]; then
  echo "[INFRA_FAULT] Missing TLA+ JARs in ${TLA_DIR}. Run: bash scripts/setup_tla.sh" >&2
  exit 3
fi

RUN_DIR="$(resolve_run_dir_from_args "${RUN_ID}" "${RUN_DIR}")"
SPEC_DIR="${RUN_DIR}/artifacts/spec"
WORK_DIR="${RUN_DIR}/work"
META_DIR="${WORK_DIR}/tlc-meta"
OUTPUT_LOG="${RUN_DIR}/artifacts/output.log"
COUNTEREXAMPLE_FILE="${RUN_DIR}/artifacts/counterexample.json"

mkdir -p "${SPEC_DIR}" "${META_DIR}"

resolve_input_file() {
  local raw="$1"
  if [[ -f "${raw}" ]]; then
    abs_path "${raw}"
  elif [[ -f "${SPEC_DIR}/${raw}" ]]; then
    abs_path "${SPEC_DIR}/${raw}"
  elif [[ -f "${RUN_DIR}/${raw}" ]]; then
    abs_path "${RUN_DIR}/${raw}"
  elif [[ -f "${MOLE_ROOT_DIR}/${raw}" ]]; then
    abs_path "${MOLE_ROOT_DIR}/${raw}"
  else
    echo "[INFRA_FAULT] Input file not found: ${raw}" >&2
    exit 3
  fi
}

stage_into_spec_dir() {
  local src="$1"
  local base dst
  base="$(basename "${src}")"
  dst="${SPEC_DIR}/${base}"
  if [[ "${src}" != "${dst}" ]]; then
    cp -f "${src}" "${dst}"
  fi
  printf '%s\n' "${dst}"
}

SPEC_SRC="$(resolve_input_file "${SPEC_ARG}")"
CFG_SRC="$(resolve_input_file "${CFG_ARG}")"
SPEC_FILE="$(stage_into_spec_dir "${SPEC_SRC}")"
CFG_FILE="$(stage_into_spec_dir "${CFG_SRC}")"

MUTATION_CFG_FILE=""
if [[ -n "${MUTATION_CFG_ARG}" ]]; then
  MUTATION_CFG_SRC="$(resolve_input_file "${MUTATION_CFG_ARG}")"
  MUTATION_CFG_FILE="$(stage_into_spec_dir "${MUTATION_CFG_SRC}")"
fi

TRACE_JSON_ABS=""
if [[ -n "${TRACE_JSON_ARG}" ]]; then
  TRACE_JSON_ABS="$(resolve_input_file "${TRACE_JSON_ARG}")"
fi

TLA_CP="${TLA2TOOLS_JAR}:${COMMUNITY_JAR}"
STARTED_AT="$(now_utc_iso)"
START_EPOCH="$(date +%s)"
GIT_SHA="$(git_head_sha)"

rm -rf "${META_DIR}"
mkdir -p "${META_DIR}"
rm -f "${COUNTEREXAMPLE_FILE}"

# 1. Run SANY syntax and semantic check
SANY_EXIT=0
{
  echo "=== [SANY] $(basename "${SPEC_FILE}") ==="
} > "${OUTPUT_LOG}"

set +e
(
  cd "${SPEC_DIR}"
  java -XX:+UseParallelGC -cp "${TLA_CP}" tla2sany.SANY "$(basename "${SPEC_FILE}")"
) >> "${OUTPUT_LOG}" 2>&1
SANY_EXIT=$?
set -e

if [[ "${SANY_EXIT}" -eq 0 ]] && grep -qE '^\*\*\* Errors:|Parsing or semantic analysis failed' "${OUTPUT_LOG}"; then
  SANY_EXIT=150
fi

if [[ "${SANY_EXIT}" -ne 0 ]]; then
  echo "[INFRA_FAULT] SANY failed with exit code ${SANY_EXIT}. See ${OUTPUT_LOG}" >&2
  FINISHED_AT="$(now_utc_iso)"
  DURATION_SEC="$(( $(date +%s) - START_EPOCH ))"
  AUDIT_ARGS=(
    --repo-root "${MOLE_ROOT_DIR}"
    --run-id "${RUN_ID}"
    --run-dir "${RUN_DIR}"
    --spec "${SPEC_FILE}"
    --cfg "${CFG_FILE}"
    --mode "${TLC_MODE}"
    --claim-type "${CLAIM_TYPE}"
    --sany-exit "${SANY_EXIT}"
    --tlc-exit 150
    --started-at "${STARTED_AT}"
    --finished-at "${FINISHED_AT}"
    --duration-sec "${DURATION_SEC}"
    --git-sha "${GIT_SHA}"
    --workers "${WORKERS}"
    --sim-num "${SIM_NUM}"
    --sim-depth "${SIM_DEPTH}"
  )
  if [[ "${JSON_OUTPUT}" -eq 1 ]]; then
    AUDIT_ARGS+=(--json)
  fi
  python3 -I "${SCRIPT_DIR}/tla_audit.py" "${AUDIT_ARGS[@]}" || true
  exit 3
fi

# 2. Run TLC in requested mode
TLC_ARGS=(
  -workers "${WORKERS}"
  -metadir "${META_DIR}"
  -config "$(basename "${CFG_FILE}")"
  -dumpTrace json "${COUNTEREXAMPLE_FILE}"
)

if [[ "${NO_DEADLOCK_CHECK}" -eq 1 ]]; then
  TLC_ARGS+=(-deadlock)
fi

case "${TLC_MODE}" in
  bfs|trace)
    TLC_ARGS+=(-coverage 1)
    ;;
  simulate)
    TLC_ARGS+=(-simulate "num=${SIM_NUM}" -depth "${SIM_DEPTH}" -coverage 1)
    ;;
esac

{
  echo ""
  echo "=== [TLC mode=${TLC_MODE}] $(basename "${SPEC_FILE}") ($(basename "${CFG_FILE}")) ==="
} >> "${OUTPUT_LOG}"

TLC_EXIT=0
set +e
(
  cd "${SPEC_DIR}"
  if [[ -n "${TRACE_JSON_ABS}" ]]; then
    TRACE_PATH="${TRACE_JSON_ABS}" java -XX:+UseParallelGC -cp "${TLA_CP}" tlc2.TLC "${TLC_ARGS[@]}" "$(basename "${SPEC_FILE}")"
  else
    java -XX:+UseParallelGC -cp "${TLA_CP}" tlc2.TLC "${TLC_ARGS[@]}" "$(basename "${SPEC_FILE}")"
  fi
) >> "${OUTPUT_LOG}" 2>&1
TLC_EXIT=$?
set -e
rm -f "${SPEC_DIR}"/*_TTrace_*.tla "${SPEC_DIR}"/*_TTrace_*.bin

# 3. Optional sabotage mutation check
MUTATION_EXIT="-1"
MUTATION_LOG="${WORK_DIR}/mutation.log"
if [[ -n "${MUTATION_CFG_FILE}" ]]; then
  MUTATION_META="${WORK_DIR}/tlc-meta-mutation"
  MUTATION_CE="${WORK_DIR}/mutation-counterexample.json"
  rm -rf "${MUTATION_META}" "${MUTATION_CE}"
  mkdir -p "${MUTATION_META}"

  MUT_ARGS=(
    -workers "${WORKERS}"
    -metadir "${MUTATION_META}"
    -config "$(basename "${MUTATION_CFG_FILE}")"
    -dumpTrace json "${MUTATION_CE}"
  )
  if [[ "${NO_DEADLOCK_CHECK}" -eq 1 ]]; then
    MUT_ARGS+=(-deadlock)
  fi

  set +e
  (
    cd "${SPEC_DIR}"
    java -XX:+UseParallelGC -cp "${TLA_CP}" tlc2.TLC "${MUT_ARGS[@]}" "$(basename "${SPEC_FILE}")"
  ) > "${MUTATION_LOG}" 2>&1
  MUTATION_EXIT=$?
  set -e
  rm -f "${SPEC_DIR}"/*_TTrace_*.tla "${SPEC_DIR}"/*_TTrace_*.bin
fi

FINISHED_AT="$(now_utc_iso)"
DURATION_SEC="$(( $(date +%s) - START_EPOCH ))"

# 4. Run anti-slop auditor and emit witness.json, meta.json, summary.md
AUDIT_ARGS=(
  --repo-root "${MOLE_ROOT_DIR}"
  --run-id "${RUN_ID}"
  --run-dir "${RUN_DIR}"
  --spec "${SPEC_FILE}"
  --cfg "${CFG_FILE}"
  --mode "${TLC_MODE}"
  --claim-type "${CLAIM_TYPE}"
  --sany-exit "${SANY_EXIT}"
  --tlc-exit "${TLC_EXIT}"
  --started-at "${STARTED_AT}"
  --finished-at "${FINISHED_AT}"
  --duration-sec "${DURATION_SEC}"
  --git-sha "${GIT_SHA}"
  --workers "${WORKERS}"
  --sim-num "${SIM_NUM}"
  --sim-depth "${SIM_DEPTH}"
)

if [[ -n "${MUTATION_CFG_FILE}" ]]; then
  AUDIT_ARGS+=(--mutation-cfg "${MUTATION_CFG_FILE}" --mutation-exit "${MUTATION_EXIT}")
fi
if [[ -n "${TRACE_JSON_ABS}" ]]; then
  AUDIT_ARGS+=(--trace-json "${TRACE_JSON_ABS}")
fi
if [[ -n "${DRAFT_REF}" ]]; then
  AUDIT_ARGS+=(--draft-ref "${DRAFT_REF}")
fi
if [[ "${NO_DEADLOCK_CHECK}" -eq 1 ]]; then
  AUDIT_ARGS+=(--no-deadlock-check)
fi
if [[ "${JSON_OUTPUT}" -eq 1 ]]; then
  AUDIT_ARGS+=(--json)
fi
for u in "${UPSTREAM_RUNS[@]+"${UPSTREAM_RUNS[@]}"}"; do
  [[ -n "${u}" ]] && AUDIT_ARGS+=(--upstream-run "${u}")
done

exec python3 -I "${SCRIPT_DIR}/tla_audit.py" "${AUDIT_ARGS[@]}"
