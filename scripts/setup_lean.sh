#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./lib.sh
source "${SCRIPT_DIR}/lib.sh"

FULL_CACHE=0
EXTRA_MODULES=()

usage() {
  cat >&2 <<'EOF'
Usage: scripts/setup_lean.sh [options]

Options:
  --full                 Download the complete Mathlib4 prebuilt cache (~9000 files)
  --module <ModName>     Fetch prebuilt cache for an additional Mathlib module (repeatable)
  -h, --help             Show this help message
EOF
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --full)
      FULL_CACHE=1
      shift
      ;;
    --module)
      [[ $# -ge 2 ]] || usage
      EXTRA_MODULES+=("$2")
      shift 2
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "[ERROR] Unknown argument: $1" >&2
      usage
      ;;
  esac
done

require_cmd elan lake lean python3 shasum git

CORE_DIR="${MOLE_ROOT_DIR}/formal/lean/core"
[[ -d "${CORE_DIR}" ]] || die "Lean core workspace not found: ${CORE_DIR}"
[[ -f "${CORE_DIR}/lakefile.toml" ]] || die "Missing declarative lakefile.toml in ${CORE_DIR}"
[[ ! -e "${CORE_DIR}/lakefile.lean" ]] || die "Forbidden lakefile.lean detected in ${CORE_DIR}; use lakefile.toml only"

CACHE_CMD=(lake exe cache get)
if [[ "${FULL_CACHE}" -eq 0 ]]; then
  CACHE_CMD+=(Mathlib.Data.Finset.Card Mathlib.Data.Fintype.Card)
  if [[ "${#EXTRA_MODULES[@]}" -gt 0 ]]; then
    CACHE_CMD+=("${EXTRA_MODULES[@]}")
  fi
fi

echo "[INFO] Setting up Lean 4 core workspace at ${CORE_DIR}"
(
  cd "${CORE_DIR}"
  env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME \
    "${CACHE_CMD[@]}"
  env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME \
    lake build MoleCore checkmole
)

MATHLIB_MARKER="${CORE_DIR}/.lake/packages/mathlib/.lake/build/lib/lean/Mathlib/Data/Finset/Card.olean"
CHECKMOLE_BIN="${CORE_DIR}/.lake/build/bin/checkmole"

[[ -f "${MATHLIB_MARKER}" ]] || die "Prebuilt Mathlib cache marker missing after cache get: ${MATHLIB_MARKER}"
[[ -x "${CHECKMOLE_BIN}" ]] || die "checkmole executable missing after build: ${CHECKMOLE_BIN}"

CHECKMOLE_SHA="$(shasum -a 256 "${CHECKMOLE_BIN}" | awk '{print $1}')"
TOOLCHAIN="$(tr -d '[:space:]' < "${CORE_DIR}/lean-toolchain")"

echo "[PASS] Lean 4 core ready."
echo "  toolchain : ${TOOLCHAIN}"
echo "  mathlib   : ${MATHLIB_MARKER}"
echo "  checkmole : ${CHECKMOLE_BIN} (sha256: ${CHECKMOLE_SHA})"
