#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./lib.sh
source "${SCRIPT_DIR}/lib.sh"

TLA_DIR="${MOLE_ROOT_DIR}/formal/tla"
TLA2TOOLS_JAR="${TLA_DIR}/tla2tools.jar"
COMMUNITY_JAR="${TLA_DIR}/CommunityModules-deps.jar"

TLA2TOOLS_URL="${TLA2TOOLS_URL:-https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar}"
COMMUNITY_URL="${COMMUNITY_URL:-https://github.com/tlaplus/CommunityModules/releases/latest/download/CommunityModules-deps.jar}"

FORCE=0
CHECK_ONLY=0
TMP_FILES=()

usage() {
  cat >&2 <<'EOF'
Usage: scripts/setup_tla.sh [options]

Downloads tla2tools.jar and CommunityModules-deps.jar into formal/tla/ and
verifies Java classpath loading.

Options:
  --force       Re-download JARs even if they already exist
  --check-only  Verify existing JARs and Java runtime without downloading
  -h, --help    Show this help message
EOF
  exit 1
}

cleanup() {
  local f
  for f in "${TMP_FILES[@]+"${TMP_FILES[@]}"}"; do
    if [[ -n "${f}" && -f "${f}" ]]; then
      rm -f "${f}"
    fi
  done
}
trap cleanup EXIT INT TERM

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force)
      FORCE=1
      shift
      ;;
    --check-only)
      CHECK_ONLY=1
      shift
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

require_cmd java
if [[ "${CHECK_ONLY}" -eq 0 ]]; then
  require_cmd curl
fi

download_jar() {
  local url="$1"
  local dest="$2"
  local name
  name="$(basename "${dest}")"

  if [[ -f "${dest}" && "${FORCE}" -eq 0 ]]; then
    echo "[INFO] ${name} already present: ${dest}"
    return 0
  fi

  local tmp="${dest}.tmp.$$"
  TMP_FILES+=("${tmp}")
  echo "[INFO] Downloading ${name} from ${url}..."
  curl -fL --retry 3 --retry-delay 2 -o "${tmp}" "${url}"
  [[ -s "${tmp}" ]] || die "Downloaded file is empty: ${dest}"
  mv -f "${tmp}" "${dest}"
  echo "[PASS] Saved ${dest}"
}

mkdir -p "${TLA_DIR}"

if [[ "${CHECK_ONLY}" -eq 1 ]]; then
  [[ -s "${TLA2TOOLS_JAR}" ]] || die "Missing ${TLA2TOOLS_JAR}. Run: bash scripts/setup_tla.sh"
  [[ -s "${COMMUNITY_JAR}" ]] || die "Missing ${COMMUNITY_JAR}. Run: bash scripts/setup_tla.sh"
else
  download_jar "${TLA2TOOLS_URL}" "${TLA2TOOLS_JAR}"
  download_jar "${COMMUNITY_URL}" "${COMMUNITY_JAR}"
fi

TLA_CP="${TLA2TOOLS_JAR}:${COMMUNITY_JAR}"
echo "[INFO] Verifying TLA+ JARs with Java..."
TLC_HELP="$(java -cp "${TLA_CP}" tlc2.TLC -h 2>&1 || true)"
[[ "${TLC_HELP}" == *"TLC"* ]] || die "Failed to invoke tlc2.TLC from ${TLA_CP}"
SANY_HELP="$(java -cp "${TLA_CP}" tla2sany.SANY 2>&1 || true)"
[[ "${SANY_HELP}" == *"SANY"* ]] || die "Failed to invoke tla2sany.SANY from ${TLA_CP}"

echo "[PASS] TLA+ toolchain ready in ${TLA_DIR}"
