#!/usr/bin/env bash
set -euo pipefail

# Unified idempotent environment bootstrap and read-only doctor for Mole.
# Components: submodules, tla, lean, docker

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MOLE_ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

TLA_DIR="${MOLE_ROOT_DIR}/formal/tla"
TLA2TOOLS_JAR="${TLA_DIR}/tla2tools.jar"
COMMUNITY_JAR="${TLA_DIR}/CommunityModules-deps.jar"
TLA2TOOLS_URL="${TLA2TOOLS_URL:-https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar}"
TLA2TOOLS_SHA256="${TLA2TOOLS_SHA256:-28db9aefb82351b746c3d87cfab58a9c82ae704ebcc9ee7544b79e68462d6f1b}"
COMMUNITY_URL="${COMMUNITY_URL:-https://github.com/tlaplus/CommunityModules/releases/latest/download/CommunityModules-deps.jar}"
COMMUNITY_SHA256="${COMMUNITY_SHA256:-8271a0f6aeba89b4491c597a19ddf9c08e38405455d767af622d887892f4d71d}"

LEAN_CORE_DIR="${MOLE_ROOT_DIR}/formal/lean/core"
MATHLIB_MARKER="${LEAN_CORE_DIR}/.lake/packages/mathlib/.lake/build/lib/lean/Mathlib/Data/Finset/Card.olean"
CHECKMOLE_BIN="${LEAN_CORE_DIR}/.lake/build/bin/checkmole"

ALL_COMPONENTS=(submodules tla lean docker)
ONLY_LIST=""
SKIP_LIST=""
CHECK_ONLY=0
FORCE=0
LEAN_FULL=0
LEAN_MODULES=()
TMP_FILES=()
FAIL_COUNT=0

usage() {
  cat >&2 <<'EOF'
Usage: scripts/setup.sh [options]

Idempotent workspace bootstrap and read-only environment doctor for Mole.

Options:
  --check                  Read-only diagnostics (doctor mode); modifies nothing
  --only <csv>             Run only listed components (submodules,tla,lean,docker)
  --skip <csv>             Skip listed components (submodules,tla,lean,docker)
  --force                  Force re-download or rebuild even when already ready
  --lean-full              Download complete Mathlib4 prebuilt cache (~9000 files)
  --lean-module <ModName>  Fetch additional Mathlib module cache (repeatable)
  -h, --help               Show this help message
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

die() {
  echo "[ERROR] $*" >&2
  exit 1
}

record_pass() {
  echo "[PASS] $*"
}

record_fail() {
  echo "[FAIL] $*" >&2
  FAIL_COUNT=$((FAIL_COUNT + 1))
}

load_dotenv() {
  local env_file="${MOLE_ROOT_DIR}/.env"
  [[ -f "${env_file}" ]] || return 0
  local line key val
  while IFS= read -r line || [[ -n "${line}" ]]; do
    [[ -z "${line}" || "${line}" == \#* ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    if [[ -z "${!key+x}" ]]; then
      export "${key}=${val}"
    fi
  done < "${env_file}"
}

sha256_of() {
  local file="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "${file}" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "${file}" | awk '{print $1}'
  else
    die "Neither sha256sum nor shasum found."
  fi
}

validate_component() {
  local comp="$1"
  local valid
  for valid in "${ALL_COMPONENTS[@]}"; do
    [[ "${comp}" == "${valid}" ]] && return 0
  done
  die "Unknown component '${comp}'. Valid components: ${ALL_COMPONENTS[*]}"
}

component_selected() {
  local comp="$1"
  local item
  if [[ -n "${ONLY_LIST}" ]]; then
    local matched=0
    local IFS=','
    for item in ${ONLY_LIST}; do
      [[ "${item}" == "${comp}" ]] && matched=1
    done
    [[ "${matched}" -eq 1 ]] || return 1
  fi
  if [[ -n "${SKIP_LIST}" ]]; then
    local IFS=','
    for item in ${SKIP_LIST}; do
      [[ "${item}" == "${comp}" ]] && return 1
    done
  fi
  return 0
}

check_cmds() {
  local missing=()
  local cmd
  for cmd in "$@"; do
    command -v "${cmd}" >/dev/null 2>&1 || missing+=("${cmd}")
  done
  if [[ "${#missing[@]}" -gt 0 ]]; then
    record_fail "Missing required command(s): ${missing[*]}"
    return 1
  fi
  return 0
}

download_verified_jar() {
  local url="$1"
  local dest="$2"
  local expected_sha="$3"
  local name actual_sha tmp
  name="$(basename "${dest}")"

  if [[ -s "${dest}" && "${FORCE}" -eq 0 ]]; then
    actual_sha="$(sha256_of "${dest}")"
    if [[ -z "${expected_sha}" || "${actual_sha}" == "${expected_sha}" ]]; then
      echo "[INFO] ${name} already verified (${actual_sha:0:12})."
      return 0
    fi
    echo "[INFO] ${name} checksum mismatch (${actual_sha:0:12} != ${expected_sha:0:12}); re-downloading..."
  fi

  mkdir -p "$(dirname "${dest}")"
  tmp="$(mktemp "$(dirname "${dest}")/.${name}.tmp.XXXXXX")"
  TMP_FILES+=("${tmp}")
  echo "[INFO] Downloading ${name} from ${url}..."
  curl -fL --retry 3 --retry-delay 2 -o "${tmp}" "${url}"
  [[ -s "${tmp}" ]] || die "Downloaded file is empty: ${dest}"

  actual_sha="$(sha256_of "${tmp}")"
  if [[ -n "${expected_sha}" && "${actual_sha}" != "${expected_sha}" ]]; then
    die "SHA-256 mismatch for ${name}: got ${actual_sha}, expected ${expected_sha}"
  fi
  mv -f "${tmp}" "${dest}"
  record_pass "Saved ${dest} (sha256: ${actual_sha:0:12})"
}

setup_submodules() {
  echo "==> [submodules]"
  check_cmds git || return 0
  local uninit
  uninit="$(git -C "${MOLE_ROOT_DIR}" submodule status | grep '^-' || true)"
  if [[ "${CHECK_ONLY}" -eq 1 ]]; then
    if [[ -n "${uninit}" ]]; then
      record_fail "Uninitialized git submodules. Run: bash scripts/setup.sh --only submodules"
    else
      record_pass "Git submodules initialized."
    fi
    return 0
  fi

  if [[ -z "${uninit}" && "${FORCE}" -eq 0 ]]; then
    record_pass "Git submodules already initialized."
    return 0
  fi
  echo "[INFO] Syncing top-level vendor git submodules..."
  git -C "${MOLE_ROOT_DIR}" submodule update --init
  record_pass "Git submodules synced."
}

verify_tla_jars() {
  local jar expected actual
  for jar in "${TLA2TOOLS_JAR}" "${COMMUNITY_JAR}"; do
    if [[ ! -s "${jar}" ]]; then
      record_fail "Missing ${jar}. Run: bash scripts/setup.sh --only tla"
      return 1
    fi
  done

  actual="$(sha256_of "${TLA2TOOLS_JAR}")"
  expected="${TLA2TOOLS_SHA256}"
  if [[ -n "${expected}" && "${actual}" != "${expected}" ]]; then
    record_fail "Checksum mismatch for tla2tools.jar (${actual:0:12}). Run: bash scripts/setup.sh --only tla --force"
    return 1
  fi
  actual="$(sha256_of "${COMMUNITY_JAR}")"
  expected="${COMMUNITY_SHA256}"
  if [[ -n "${expected}" && "${actual}" != "${expected}" ]]; then
    record_fail "Checksum mismatch for CommunityModules-deps.jar (${actual:0:12}). Run: bash scripts/setup.sh --only tla --force"
    return 1
  fi

  local cp="${TLA2TOOLS_JAR}:${COMMUNITY_JAR}"
  local tlc_help sany_help
  tlc_help="$(java -cp "${cp}" tlc2.TLC -h 2>&1 || true)"
  sany_help="$(java -cp "${cp}" tla2sany.SANY 2>&1 || true)"
  if [[ "${tlc_help}" != *"TLC"* || "${sany_help}" != *"SANY"* ]]; then
    record_fail "Java failed to load TLC/SANY from ${cp}."
    return 1
  fi
  record_pass "TLA+ toolchain ready (${TLA_DIR})."
}

setup_tla() {
  echo "==> [tla]"
  if [[ "${CHECK_ONLY}" -eq 1 ]]; then
    check_cmds java || return 0
    verify_tla_jars || true
    return 0
  fi

  check_cmds java curl || die "Cannot set up TLA+ without java and curl."
  mkdir -p "${TLA_DIR}"
  download_verified_jar "${TLA2TOOLS_URL}" "${TLA2TOOLS_JAR}" "${TLA2TOOLS_SHA256}"
  download_verified_jar "${COMMUNITY_URL}" "${COMMUNITY_JAR}" "${COMMUNITY_SHA256}"
  verify_tla_jars || die "TLA+ verification failed after download."
}

setup_lean() {
  echo "==> [lean]"
  if [[ "${CHECK_ONLY}" -eq 1 ]]; then
    check_cmds elan lake lean || return 0
    if [[ ! -f "${LEAN_CORE_DIR}/lakefile.toml" || -e "${LEAN_CORE_DIR}/lakefile.lean" ]]; then
      record_fail "Invalid Lean core workspace at ${LEAN_CORE_DIR} (require lakefile.toml only)."
      return 0
    fi
    if [[ ! -f "${MATHLIB_MARKER}" ]]; then
      record_fail "Mathlib cache missing (${MATHLIB_MARKER}). Run: bash scripts/setup.sh --only lean"
      return 0
    fi
    if [[ ! -x "${CHECKMOLE_BIN}" ]]; then
      record_fail "checkmole binary missing (${CHECKMOLE_BIN}). Run: bash scripts/setup.sh --only lean"
      return 0
    fi
    record_pass "Lean 4 core ready (toolchain=$(tr -d '[:space:]' < "${LEAN_CORE_DIR}/lean-toolchain"), checkmole=$(sha256_of "${CHECKMOLE_BIN}" | cut -c1-12))."
    return 0
  fi

  check_cmds elan lake lean || die "Cannot set up Lean 4 without elan/lake/lean."
  [[ -d "${LEAN_CORE_DIR}" ]] || die "Lean core workspace not found: ${LEAN_CORE_DIR}"
  [[ -f "${LEAN_CORE_DIR}/lakefile.toml" ]] || die "Missing declarative lakefile.toml in ${LEAN_CORE_DIR}"
  [[ ! -e "${LEAN_CORE_DIR}/lakefile.lean" ]] || die "Forbidden lakefile.lean detected in ${LEAN_CORE_DIR}"

  if [[ -f "${MATHLIB_MARKER}" && -x "${CHECKMOLE_BIN}" && "${FORCE}" -eq 0 && "${LEAN_FULL}" -eq 0 && "${#LEAN_MODULES[@]}" -eq 0 ]]; then
    record_pass "Lean 4 core already ready (use --force to rebuild)."
    return 0
  fi

  local cache_cmd=(lake exe cache get)
  if [[ "${LEAN_FULL}" -eq 0 ]]; then
    cache_cmd+=(Mathlib.Data.Finset.Card Mathlib.Data.Fintype.Card)
    if [[ "${#LEAN_MODULES[@]}" -gt 0 ]]; then
      cache_cmd+=("${LEAN_MODULES[@]}")
    fi
  fi

  echo "[INFO] Fetching Mathlib cache and building MoleCore + checkmole..."
  (
    cd "${LEAN_CORE_DIR}"
    env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME "${cache_cmd[@]}"
    env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME lake build MoleCore checkmole
  )

  [[ -f "${MATHLIB_MARKER}" ]] || die "Mathlib cache marker missing after setup: ${MATHLIB_MARKER}"
  [[ -x "${CHECKMOLE_BIN}" ]] || die "checkmole binary missing after build: ${CHECKMOLE_BIN}"
  record_pass "Lean 4 core ready (checkmole=$(sha256_of "${CHECKMOLE_BIN}" | cut -c1-12))."
}

setup_docker() {
  echo "==> [docker]"
  local cosmos_image="${MOLE_COSMOS_IMAGE:-mole-cosmos-pbft:v1.1.0}"
  if [[ "${CHECK_ONLY}" -eq 1 ]]; then
    check_cmds docker jq curl python3 uv shellcheck || true
    if ! docker info >/dev/null 2>&1; then
      record_fail "Docker daemon is not running."
      return 0
    fi
    if ! docker image inspect "${cosmos_image}" >/dev/null 2>&1; then
      record_fail "Cosmos image '${cosmos_image}' not built locally. Run: bash scripts/setup.sh --only docker"
      return 0
    fi
    record_pass "Docker daemon running and ${cosmos_image} image ready."
    return 0
  fi

  check_cmds docker jq curl python3 uv || die "Missing required tools for docker testbed."
  if ! docker info >/dev/null 2>&1; then
    die "Docker daemon is not running. Start Docker/OrbStack and retry."
  fi

  if docker image inspect "${cosmos_image}" >/dev/null 2>&1 && [[ "${FORCE}" -eq 0 ]]; then
    record_pass "Cosmos image ${cosmos_image} already built (use --force to rebuild)."
    return 0
  fi

  echo "[INFO] Building ${cosmos_image} via docker compose..."
  docker compose -f "${MOLE_ROOT_DIR}/docker-compose.yml" build cosmos-pbft
  record_pass "Docker testbed image ${cosmos_image} ready."
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check)
      CHECK_ONLY=1
      shift
      ;;
    --only)
      [[ $# -ge 2 ]] || usage
      ONLY_LIST="$2"
      shift 2
      ;;
    --skip)
      [[ $# -ge 2 ]] || usage
      SKIP_LIST="$2"
      shift 2
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --lean-full)
      LEAN_FULL=1
      shift
      ;;
    --lean-module)
      [[ $# -ge 2 ]] || usage
      LEAN_MODULES+=("$2")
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

for list in "${ONLY_LIST}" "${SKIP_LIST}"; do
  if [[ -n "${list}" ]]; then
    IFS=',' read -r -a parsed <<< "${list}"
    for item in "${parsed[@]}"; do
      validate_component "${item}"
    done
  fi
done

load_dotenv

for comp in "${ALL_COMPONENTS[@]}"; do
  if component_selected "${comp}"; then
    "setup_${comp}"
  fi
done

if [[ "${FAIL_COUNT}" -gt 0 ]]; then
  echo "[FAIL] Setup check finished with ${FAIL_COUNT} issue(s)." >&2
  exit 1
fi

echo "[OK] Mole setup complete."
