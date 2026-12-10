SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:
.DELETE_ON_ERROR:

ROOT := $(abspath ../../..)
TLA_CP := $(ROOT)/formal/tla/tla2tools.jar:$(ROOT)/formal/tla/CommunityModules-deps.jar
SPEC ?= Model.tla
CFG ?= Model.cfg

.PHONY: all clean

all:
	[[ -s "$(ROOT)/formal/tla/tla2tools.jar" ]] || { echo "Missing formal/tla/tla2tools.jar. Run: bash scripts/setup.sh --only tla" >&2; exit 3; }
	mkdir -p "$(CURDIR)/artifacts"
	rm -f "$(CURDIR)/artifacts/counterexample.json"
	tmp_meta="$$(mktemp -d -t mole-tlc-XXXXXX)"
	trap 'rm -rf "$${tmp_meta}" "$(CURDIR)/spec"/*_TTrace_*.tla "$(CURDIR)/spec"/*_TTrace_*.bin' EXIT
	rc=0
	(
	  cd "$(CURDIR)/spec"
	  echo "=== [SANY] $(SPEC) ==="
	  java -XX:+UseParallelGC -cp "$(TLA_CP)" tla2sany.SANY "$(SPEC)"
	  echo "=== [TLC mode=bfs] $(SPEC) ($(CFG)) ==="
	  java -XX:+UseParallelGC -cp "$(TLA_CP)" tlc2.TLC \
	    -workers auto -coverage 1 -metadir "$${tmp_meta}" \
	    -dumpTrace json "$(CURDIR)/artifacts/counterexample.json" \
	    -config "$(CFG)" "$(SPEC)"
	) > "$(CURDIR)/artifacts/output.log" 2>&1 || rc=$$?
	echo "=== [TLC exit=$${rc}] ===" >> "$(CURDIR)/artifacts/output.log"
	[[ "$${rc}" -eq 11 || "$${rc}" -eq 12 || "$${rc}" -eq 13 ]] || { echo "[ERROR] Expected refutation exit 11/12/13, got $${rc}. See artifacts/output.log" >&2; exit 1; }
	echo "[PASS] TLC refutation finished (exit=$${rc})."

clean:
	rm -rf artifacts
