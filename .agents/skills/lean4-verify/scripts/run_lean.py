#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Isolated Lean 4 verification runner and CheckMole provenance auditor for Mole."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

EXIT_PASS = 0
EXIT_REJECTED = 1
EXIT_INFRA_FAULT = 3

ALLOWED_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]
REQUIRED_MATHLIB_CACHE_REL = Path(
    ".lake/packages/mathlib/.lake/build/lib/lean/Mathlib/Data/Finset/Card.olean"
)
CLEAN_ENV_BLOCKLIST = re.compile(r"^(LAKE($|_)|LEAN_|ELAN_TOOLCHAIN$)")


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_env(extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if not CLEAN_ENV_BLOCKLIST.match(k)}
    if extra:
        env.update(extra)
    return env


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def write_json_atomic(path: Path, payload: dict) -> None:
    write_text_atomic(path, json.dumps(payload, indent=2) + "\n")


def infra_fault(msg: str) -> None:
    print(f"[INFRA_FAULT] {msg}", file=sys.stderr)
    sys.exit(EXIT_INFRA_FAULT)


class DirLock:
    """Atomic directory lock with stale-lock check and signal-safe release."""

    def __init__(self, lock_dir: Path, timeout_sec: int = 1800, stale_sec: int = 3600):
        self.lock_dir = lock_dir
        self.timeout_sec = timeout_sec
        self.stale_sec = stale_sec
        self.held = False
        self._prev_sigterm = None
        self._prev_sigint = None

    def _handle_signal(self, signum, _frame):
        self.release()
        sys.exit(128 + signum)

    def acquire(self) -> None:
        self.lock_dir.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout_sec
        while True:
            try:
                self.lock_dir.mkdir()
                self.held = True
                self._prev_sigterm = signal.signal(signal.SIGTERM, self._handle_signal)
                self._prev_sigint = signal.signal(signal.SIGINT, self._handle_signal)
                return
            except FileExistsError:
                try:
                    age = time.time() - self.lock_dir.stat().st_mtime
                    if age > self.stale_sec:
                        self.lock_dir.rmdir()
                        continue
                except OSError:
                    continue
                if time.monotonic() >= deadline:
                    infra_fault(
                        f"Timed out waiting for Lean core lock: {self.lock_dir}"
                    )
                time.sleep(0.5)

    def release(self) -> None:
        if self.held:
            try:
                self.lock_dir.rmdir()
            except OSError:
                pass
            self.held = False
            if self._prev_sigterm is not None:
                signal.signal(signal.SIGTERM, self._prev_sigterm)
            if self._prev_sigint is not None:
                signal.signal(signal.SIGINT, self._prev_sigint)

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, _exc_type, _exc, _tb):
        self.release()
        return False


def needs_core_rebuild(core_dir: Path) -> bool:
    checkmole_bin = core_dir / ".lake/build/bin/checkmole"
    core_olean = core_dir / ".lake/build/lib/lean/MoleCore.olean"
    if not (
        checkmole_bin.is_file()
        and os.access(checkmole_bin, os.X_OK)
        and core_olean.is_file()
    ):
        return True
    bin_mtime = checkmole_bin.stat().st_mtime
    for trigger in (core_dir / "lakefile.toml", core_dir / "CheckMole.lean"):
        if trigger.exists() and trigger.stat().st_mtime > bin_mtime:
            return True
    olean_mtime = core_olean.stat().st_mtime
    core_sources = [core_dir / "MoleCore.lean"] + list(
        (core_dir / "MoleCore").rglob("*.lean")
    )
    for src in core_sources:
        if src.exists() and src.stat().st_mtime > olean_mtime:
            return True
    return False


def resolve_core_tool(core_dir: Path, args: list[str]) -> str:
    res = subprocess.run(
        ["lake", "env", *args],
        cwd=core_dir,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        infra_fault(
            f"Failed to resolve {' '.join(args)} in {core_dir}: {res.stderr.strip()}"
        )
    return res.stdout.strip().splitlines()[-1]


def topo_sort_spec_modules(spec_dir: Path) -> list[tuple[str, Path]]:
    files = sorted(spec_dir.rglob("*.lean"))
    mod_to_file: dict[str, Path] = {}
    for f in files:
        rel = f.relative_to(spec_dir).with_suffix("")
        mod_to_file[".".join(rel.parts)] = f

    import_re = re.compile(r"^\s*import\s+([A-Za-z_][A-Za-z0-9_'.]*)", re.MULTILINE)
    deps: dict[str, list[str]] = {m: [] for m in mod_to_file}
    for m, f in mod_to_file.items():
        text = f.read_text(encoding="utf-8")
        for imp in import_re.findall(text):
            if imp in mod_to_file and imp != m:
                deps[m].append(imp)

    order: list[tuple[str, Path]] = []
    state: dict[str, int] = {}

    def visit(mod: str) -> None:
        st = state.get(mod, 0)
        if st == 1:
            infra_fault(
                f"Cyclic import detected inside artifacts/spec involving module {mod}"
            )
        if st == 2:
            return
        state[mod] = 1
        for dep in sorted(deps[mod]):
            visit(dep)
        state[mod] = 2
        order.append((mod, mod_to_file[mod]))

    for m in sorted(mod_to_file):
        visit(m)
    return order


def validate_source_map(
    repo_root: Path, source_map_path: Path
) -> tuple[bool, list[str]]:
    if not source_map_path.exists():
        return False, []
    errors: list[str] = []
    try:
        sm = json.loads(source_map_path.read_text(encoding="utf-8"))
        anchors = sm.get("anchors", [])
        if not isinstance(anchors, list) or len(anchors) == 0:
            errors.append("source_map.json must contain a non-empty anchors list")
        for idx, anchor in enumerate(anchors):
            vp = anchor.get("vendor_path", "")
            lines = anchor.get("lines")
            target = repo_root / vp
            if not vp or not target.is_file():
                errors.append(f"anchor[{idx}] missing vendor file: {vp}")
                continue
            total = len(target.read_text(encoding="utf-8").splitlines())
            if (
                not isinstance(lines, list)
                or len(lines) != 2
                or not all(isinstance(x, int) for x in lines)
                or lines[0] < 1
                or lines[0] > lines[1]
                or lines[1] > total
            ):
                errors.append(
                    f"anchor[{idx}] invalid line range {lines} for {vp} (1..{total})"
                )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        errors.append(f"failed to parse source_map.json: {exc}")
    return True, errors


def git_short_sha(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (
        res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "unknown"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Isolated Lean 4 verification runner.")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[4]),
        help="Path to Mole repository root",
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-dir", default="")
    parser.add_argument("--entry", default="RunSpec")
    parser.add_argument("--no-witness-check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    for cmd in ("elan", "lake"):
        if shutil.which(cmd) is None:
            infra_fault(f"Required command not found: {cmd}")

    repo_root = Path(args.repo_root).resolve()
    core_dir = repo_root / "formal/lean/core"
    if not core_dir.is_dir():
        infra_fault(f"Lean core workspace missing: {core_dir}")
    if not (core_dir / "lakefile.toml").is_file():
        infra_fault(f"Missing declarative lakefile.toml: {core_dir / 'lakefile.toml'}")
    if (core_dir / "lakefile.lean").exists() or (
        core_dir / "lakefile.lean"
    ).is_symlink():
        infra_fault(
            f"Forbidden lakefile.lean present in {core_dir}; use lakefile.toml only"
        )

    mathlib_marker = core_dir / REQUIRED_MATHLIB_CACHE_REL
    if not mathlib_marker.is_file():
        infra_fault(
            f"Prebuilt Mathlib cache missing ({mathlib_marker}). Run: bash scripts/setup.sh --only lean"
        )

    run_dir = (
        Path(args.run_dir).resolve()
        if args.run_dir
        else (repo_root / "research/runs" / args.run_id).resolve()
    )
    spec_dir = run_dir / "artifacts/spec"
    entry_file = spec_dir / Path(*args.entry.split(".")).with_suffix(".lean")
    if not entry_file.is_file():
        infra_fault(f"Entry Lean file not found: {entry_file}")

    artifacts_dir = run_dir / "artifacts"
    work_olean_dir = run_dir / "work/olean"
    output_log = artifacts_dir / "output.log"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    work_olean_dir.mkdir(parents=True, exist_ok=True)

    started_at = now_utc_iso()
    start_epoch = time.monotonic()

    # Build MoleCore & checkmole under atomic lock only if out-of-date.
    if needs_core_rebuild(core_dir):
        with DirLock(core_dir / ".lake/check.lock"):
            if needs_core_rebuild(core_dir):
                res = subprocess.run(
                    ["lake", "build", "MoleCore", "checkmole"],
                    cwd=core_dir,
                    env=clean_env(),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if res.returncode != 0:
                    output_log.write_text(res.stdout + res.stderr, encoding="utf-8")
                    infra_fault(
                        f"Failed to build MoleCore / checkmole (see {output_log})"
                    )

    checkmole_bin = core_dir / ".lake/build/bin/checkmole"
    if not (checkmole_bin.is_file() and os.access(checkmole_bin, os.X_OK)):
        infra_fault(f"checkmole executable not found: {checkmole_bin}")
    checkmole_sha_before = sha256_file(checkmole_bin)

    core_lean_path = resolve_core_tool(core_dir, ["printenv", "LEAN_PATH"])
    core_lean_bin = resolve_core_tool(core_dir, ["which", "lean"])

    # Fresh per-run .olean scratch directory prevents stale module leakage.
    shutil.rmtree(work_olean_dir, ignore_errors=True)
    work_olean_dir.mkdir(parents=True, exist_ok=True)
    combined_lean_path = f"{work_olean_dir}:{core_lean_path}"
    isolated_env = clean_env({"LEAN_PATH": combined_lean_path})

    compile_ok = True
    log_chunks: list[str] = []
    for mod, src in topo_sort_spec_modules(spec_dir):
        out_olean = work_olean_dir / Path(*mod.split(".")).with_suffix(".olean")
        out_olean.parent.mkdir(parents=True, exist_ok=True)
        cmd = [core_lean_bin, f"--root={spec_dir}", "-o", str(out_olean), str(src)]
        res = subprocess.run(
            cmd, env=isolated_env, capture_output=True, text=True, check=False
        )
        log_chunks.append(
            f"=== compile {mod} (exit={res.returncode}) ===\n{res.stdout}{res.stderr}"
        )
        if res.returncode != 0:
            compile_ok = False
            break

    # Verify checkmole binary remained bit-for-bit identical across compilation.
    checkmole_sha_after = sha256_file(checkmole_bin)
    if checkmole_sha_before != checkmole_sha_after:
        infra_fault("checkmole binary SHA-256 changed during compilation")

    verdict: dict
    final_exit: int
    if not compile_ok:
        verdict = {
            "status": "rejected",
            "reason": "compile-error",
            "module": args.entry,
            "message": "Lean compilation failed; inspect artifacts/output.log",
        }
        final_exit = EXIT_REJECTED
    else:
        check_cmd = [str(checkmole_bin), args.entry]
        if args.no_witness_check:
            check_cmd.append("--no-witness-check")
        chk = subprocess.run(
            check_cmd,
            cwd=core_dir,
            env=isolated_env,
            capture_output=True,
            text=True,
            check=False,
        )
        log_chunks.append(
            f"=== checkmole {args.entry} (exit={chk.returncode}) ===\n{chk.stdout}{chk.stderr}"
        )
        if chk.returncode == EXIT_INFRA_FAULT:
            output_log.write_text("".join(log_chunks), encoding="utf-8")
            infra_fault(chk.stderr.strip() or "checkmole exited with INFRA_FAULT")
        lines = [ln for ln in chk.stdout.splitlines() if ln.strip()]
        if not lines:
            output_log.write_text("".join(log_chunks), encoding="utf-8")
            infra_fault("checkmole produced empty stdout")
        try:
            verdict = json.loads(lines[-1])
        except json.JSONDecodeError as exc:
            output_log.write_text("".join(log_chunks), encoding="utf-8")
            infra_fault(f"Failed to parse checkmole JSON output: {exc}")
        final_exit = EXIT_PASS if chk.returncode == 0 else EXIT_REJECTED

    output_log.write_text("".join(log_chunks), encoding="utf-8")

    source_map_present, source_map_errors = validate_source_map(
        repo_root, artifacts_dir / "source_map.json"
    )
    if final_exit == EXIT_PASS and source_map_errors:
        verdict["status"] = "rejected"
        verdict["reason"] = "invalid-source-map"
        verdict["message"] = "; ".join(source_map_errors)
        final_exit = EXIT_REJECTED

    toolchain = (core_dir / "lean-toolchain").read_text(encoding="utf-8").strip()
    manifest_path = core_dir / "lake-manifest.json"
    manifest_sha = sha256_file(manifest_path) if manifest_path.is_file() else None

    core_files = {}
    for p in sorted(
        [core_dir / "MoleCore.lean"] + list((core_dir / "MoleCore").rglob("*.lean"))
    ):
        if p.is_file():
            core_files[str(p.relative_to(repo_root))] = sha256_file(p)
    spec_files = {
        str(p.relative_to(run_dir)): sha256_file(p)
        for p in sorted(spec_dir.rglob("*.lean"))
    }

    provenance = {
        "lean_toolchain": toolchain,
        "lakefile_sha256": sha256_file(core_dir / "lakefile.toml"),
        "lake_manifest_sha256": manifest_sha,
        "checkmole_sha256": checkmole_sha_after,
        "core_files_sha256": core_files,
        "spec_files_sha256": spec_files,
    }

    axiom_audit = {
        "schema_version": "1.0",
        "run_id": args.run_id,
        "entry_module": args.entry,
        "require_witness": not args.no_witness_check,
        "allowed_axioms": ALLOWED_AXIOMS,
        "kernel_replay_passed": verdict.get("status") == "accepted",
        "verdict": verdict,
        "source_map_present": source_map_present,
        "source_map_valid": len(source_map_errors) == 0,
        "source_map_errors": source_map_errors,
        "provenance": provenance,
    }

    finished_at = now_utc_iso()
    duration_sec = round(time.monotonic() - start_epoch)

    witness = {
        "schema_version": "1.0",
        "run_id": args.run_id,
        "kind": "lean4",
        "status": verdict.get("status"),
        "exit_code": final_exit,
        "reason": verdict.get("reason"),
        "git_sha": git_short_sha(repo_root),
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_sec": duration_sec,
        "entry_module": args.entry,
        "params": {
            "lean_toolchain": toolchain,
            "entry_module": args.entry,
            "require_witness": not args.no_witness_check,
            "lake_manifest_sha256": manifest_sha,
            "checkmole_sha256": checkmole_sha_after,
        },
        "theorems": [t["name"] for t in verdict.get("theorems", [])],
        "witnesses": verdict.get("witnesses", []),
        "application_coupled_witnesses": verdict.get(
            "application_coupled_witnesses", []
        ),
        "domain_coupled_witnesses": verdict.get("domain_coupled_witnesses", []),
        "source_map_valid": len(source_map_errors) == 0,
    }

    write_json_atomic(artifacts_dir / "axiom_audit.json", axiom_audit)
    write_json_atomic(artifacts_dir / "witness.json", witness)

    summary_path = run_dir / "summary.md"
    if not summary_path.exists():
        run_date = started_at[:10]
        entry_rel = Path("artifacts/spec") / Path(*args.entry.split(".")).with_suffix(
            ".lean"
        )
        scaffold = "\n".join(
            [
                "---",
                f"id: {args.run_id}",
                "kind: lean4",
                f"date: {run_date}",
                "tags: [lean4, unbounded-proof]",
                "---",
                "",
                f"# {args.run_id}",
                "",
                "## Claim & Context",
                "",
                f"TODO: Describe the unbounded theorems proved in `{args.entry}` and link related notes with `[[runs/...]]` or `[[memory/...]]`.",
                "",
                "## Outcome & Key Metrics",
                "",
                f"- **Kernel Verdict**: `{verdict.get('status')}` ({len(witness['theorems'])} theorems, {len(witness['witnesses'])} witnesses).",
                "",
                "## Deep-Dive Map",
                "",
                "| Need | File |",
                "| --- | --- |",
                "| Re-run Lean kernel check | [run.sh](./run.sh) |",
                f"| Inspect Lean specification | [{entry_rel.name}](./{entry_rel.as_posix()}) |",
                "| Audit vendor source anchors | [source_map.json](./artifacts/source_map.json) |",
                "| Inspect axiom & provenance audit | [axiom_audit.json](./artifacts/axiom_audit.json) |",
                "| Inspect machine witness summary | [witness.json](./artifacts/witness.json) |",
                "| Inspect raw compile/checkmole log | [output.log](./artifacts/output.log) |",
                "",
            ]
        )
        write_text_atomic(summary_path, scaffold)

    if args.json:
        print(json.dumps(witness, indent=2))
    elif final_exit == EXIT_PASS:
        print(
            f"[PASS] Lean verification accepted for {args.run_id} "
            f"({len(witness['theorems'])} theorems, {len(witness['witnesses'])} witnesses)."
        )
    else:
        print(
            f"[REJECTED] Lean verification failed for {args.run_id}: "
            f"{verdict.get('reason')} - {verdict.get('message')}",
            file=sys.stderr,
        )

    return final_exit


if __name__ == "__main__":
    sys.exit(main())
