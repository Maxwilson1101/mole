SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:
.DELETE_ON_ERROR:

ROOT := $(abspath ../../..)
CORE := $(ROOT)/formal/lean/core
ENTRY ?= RunSpec

.PHONY: all clean

all:
	[[ -d "$(CORE)/.lake/packages/mathlib" ]] || { echo "Missing Mathlib cache. Run: bash scripts/setup.sh --only lean" >&2; exit 3; }
	mkdir -p "$(CURDIR)/artifacts"
	tmp_olean="$$(mktemp -d -t mole-lean-XXXXXX)"
	trap 'rm -rf "$${tmp_olean}"' EXIT
	flock "$(CORE)/.lake/check.lock" bash -c 'cd "$$1" && lake build MoleCore checkmole' _ "$(CORE)"
	core_lean_path="$$(cd "$(CORE)" && lake env printenv LEAN_PATH | tail -n 1)"
	lean_bin="$$(cd "$(CORE)" && lake env which lean | tail -n 1)"
	LEAN_PATH="$${tmp_olean}:$${core_lean_path}" "$${lean_bin}" \
	  --root="$(CURDIR)/spec" \
	  -o "$${tmp_olean}/$(ENTRY).olean" \
	  "$(CURDIR)/spec/$(ENTRY).lean" > "$(CURDIR)/artifacts/output.log" 2>&1
	(cd "$(CORE)" && LEAN_PATH="$${tmp_olean}:$${core_lean_path}" \
	  "$(CORE)/.lake/build/bin/checkmole" "$(ENTRY)") \
	  > "$(CURDIR)/artifacts/checkmole.json" \
	  2>> "$(CURDIR)/artifacts/output.log"
	cat "$(CURDIR)/artifacts/checkmole.json" >> "$(CURDIR)/artifacts/output.log"
	echo "[PASS] Lean compiled & checkmole accepted $(ENTRY)."

clean:
	rm -rf artifacts
