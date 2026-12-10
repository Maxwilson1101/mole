SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:
.DELETE_ON_ERROR:

ROOT := $(CURDIR)
DC := docker compose -f $(ROOT)/testbed/docker-compose.yml

.PHONY: help setup check testbed-up testbed-down testbed-logs tlc lean lean-core

help:
	@echo "Mole polyglot monorepo targets:"
	@echo "  make setup         Bootstrap submodules, TLA+ jars, Lean proofs, and Cosmos image"
	@echo "  make check         Read-only environment diagnostics (tools/setup.sh --check)"
	@echo "  make testbed-up    Start isolated Ethereum + Cosmos Hyperlane testbed"
	@echo "  make testbed-logs  Export compose logs to testbed/.runtime/logs/compose.log"
	@echo "  make testbed-down  Stop testbed and remove isolated volumes/networks"
	@echo "  make tlc           Run specs/Makefile TLA+/TLC targets (when present)"
	@echo "  make lean-core     Build proofs/ MoleCore library and checkmole verifier"
	@echo "  make lean          Build & checkmole all proofs/Experiments/*.lean (or ENTRY=<Mod>)"

setup:
	bash $(ROOT)/tools/setup.sh

check:
	bash $(ROOT)/tools/setup.sh --check

testbed-up:
	$(DC) up -d --wait

testbed-logs:
	mkdir -p $(ROOT)/testbed/.runtime/logs
	$(DC) logs --no-color > $(ROOT)/testbed/.runtime/logs/compose.log
	@echo "[OK] Exported logs to testbed/.runtime/logs/compose.log"

testbed-down:
	$(DC) down -v

tlc:
	if [[ ! -f "$(ROOT)/specs/Makefile" ]]; then \
	  echo "[INFO] No specs/Makefile on this branch; skipping TLC."; \
	  exit 0; \
	fi
	$(MAKE) -C "$(ROOT)/specs"

lean-core:
	[[ -d "$(ROOT)/proofs/.lake/packages/mathlib" ]] || { echo "[ERROR] Missing Mathlib cache. Run: bash tools/setup.sh --only lean" >&2; exit 3; }
	cd "$(ROOT)/proofs"
	env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME lake build MoleCore checkmole

lean: lean-core
	mkdir -p "$(ROOT)/traces/lean"
	cd "$(ROOT)/proofs"
	if [[ -n "$${ENTRY:-}" ]]; then \
	  mods=("$${ENTRY}"); \
	else \
	  shopt -s nullglob; \
	  files=(Experiments/*.lean); \
	  mods=(); \
	  for f in "$${files[@]}"; do \
	    stem="$${f#Experiments/}"; \
	    stem="$${stem%.lean}"; \
	    mods+=("Experiments.$${stem}"); \
	  done; \
	fi
	if [[ "$${#mods[@]}" -eq 0 ]]; then \
	  echo "[INFO] No Lean experiment modules under proofs/Experiments/; built MoleCore + checkmole only."; \
	  exit 0; \
	fi
	for mod in "$${mods[@]}"; do \
	  slug="$${mod##*.}"; \
	  out_json="$(ROOT)/traces/lean/$${slug}.checkmole.json"; \
	  out_log="$(ROOT)/traces/lean/$${slug}.output.log"; \
	  echo "=== [Lean build & checkmole] $${mod} ==="; \
	  env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME \
	    lake build "$${mod}" > "$${out_log}" 2>&1; \
	  env -u LEAN_PATH -u LEAN_SRC_PATH -u ELAN_TOOLCHAIN -u LAKE -u LAKE_HOME \
	    lake env "$(ROOT)/proofs/.lake/build/bin/checkmole" "$${mod}" \
	    > "$${out_json}" 2>> "$${out_log}"; \
	  cat "$${out_json}" >> "$${out_log}"; \
	  echo "[PASS] Compiled and kernel-replayed $${mod} -> traces/lean/$${slug}.checkmole.json"; \
	done
