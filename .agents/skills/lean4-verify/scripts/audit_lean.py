#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Pure auditor for Lean 4 verification runs; validates checkmole verdict, source_map, and provenance."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

EXIT_PASS = 0
EXIT_REJECTED = 1
EXIT_INFRA_FAULT = 3

ALLOWED_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def infra_fault(msg: str) -> None:
    print(f"[INFRA_FAULT] {msg}", file=sys.stderr)
    sys.exit(EXIT_INFRA_FAULT)


def git_short_sha(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (
        res.stdout.strip()
        if res.returncode == 0 and res.stdout.strip()
        else "unknown"
    )


def validate_source_map(
    repo_root: Path, source_map_path: Path
) -> tuple[bool, list[str]]:
    if not source_map_path.is_file():
        return False, ["Missing source_map.json"]
    errors: list[str] = []
    vendor_root = (repo_root / "vendor").resolve()
    try:
        sm = json.loads(source_map_path.read_text(encoding="utf-8"))
        if not isinstance(sm, dict):
            return True, ["source_map.json root must be a JSON object"]
        anchors = sm.get("anchors", [])
        if not isinstance(anchors, list) or len(anchors) == 0:
            errors.append("source_map.json must contain a non-empty anchors list")
            return True, errors
        for idx, anchor in enumerate(anchors):
            if not isinstance(anchor, dict):
                errors.append(f"anchor[{idx}] must be a JSON object")
                continue
            vp = anchor.get("vendor_path", "")
            lines = anchor.get("lines")
            if (
                not isinstance(vp, str)
                or not vp.startswith("vendor/")
                or Path(vp).is_absolute()
            ):
                errors.append(
                    f"anchor[{idx}] vendor_path must be relative under vendor/: {vp!r}"
                )
                continue
            target = (repo_root / vp).resolve()
            if not target.is_relative_to(vendor_root) or not target.is_file():
                errors.append(f"anchor[{idx}] missing vendor file under vendor/: {vp}")
                continue
            total = len(target.read_text(encoding="utf-8").splitlines())
            if (
                not isinstance(lines, list)
                or len(lines) != 2
                or not all(
                    isinstance(x, int) and not isinstance(x, bool) for x in lines
                )
                or lines[0] < 1
                or lines[0] > lines[1]
                or lines[1] > total
            ):
                errors.append(
                    f"anchor[{idx}] invalid line range {lines} for {vp} (1..{total})"
                )
    except (
        OSError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
    ) as exc:
        errors.append(f"failed to parse source_map.json: {exc}")
    return True, errors


def check_freshness(
    sources: list[Path], artifact_path: Path, repo_root: Path
) -> list[str]:
    artifact_mtime = artifact_path.stat().st_mtime
    stale: list[str] = []
    for src in sources:
        if src.is_file() and src.stat().st_mtime > artifact_mtime + 1e-6:
            try:
                rel = src.relative_to(repo_root)
            except ValueError:
                rel = src
            stale.append(
                f"Stale {artifact_path.name}: {rel} is newer than {artifact_path.name} (re-run make)"
            )
    return stale


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit Lean 4 checkmole output, source_map.json, and SHA-256 provenance."
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[4]),
        help="Mole repository root",
    )
    parser.add_argument("--run-id", required=True, help="Run ID under research/runs/")
    parser.add_argument("--run-dir", default="", help="Override run directory path")
    parser.add_argument(
        "--entry", default="RunSpec", help="Entry Lean module name (default: RunSpec)"
    )
    parser.add_argument(
        "--no-witness-check",
        action="store_true",
        help="Skip requiring non-vacuity witness_* theorems",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print witness JSON to stdout"
    )
    args = parser.parse_args()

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

    run_dir = (
        Path(args.run_dir).resolve()
        if args.run_dir
        else (repo_root / "research/runs" / args.run_id).resolve()
    )
    spec_dir = run_dir / "spec"
    entry_file = spec_dir / Path(*args.entry.split(".")).with_suffix(".lean")
    if not entry_file.is_file():
        infra_fault(f"Entry Lean file not found: {entry_file}")

    artifacts_dir = run_dir / "artifacts"
    checkmole_json_path = artifacts_dir / "checkmole.json"
    if not checkmole_json_path.is_file():
        infra_fault(
            f"Missing {checkmole_json_path}. Run make -C {run_dir} first."
        )

    checkmole_bin = core_dir / ".lake/build/bin/checkmole"
    if not checkmole_bin.is_file():
        infra_fault(f"checkmole binary not found: {checkmole_bin}")

    raw_lines = [
        ln.strip()
        for ln in checkmole_json_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    if not raw_lines:
        infra_fault(f"Empty checkmole output in {checkmole_json_path}")
    try:
        verdict = json.loads(raw_lines[-1])
    except json.JSONDecodeError as exc:
        infra_fault(f"Failed to parse {checkmole_json_path}: {exc}")
    if not isinstance(verdict, dict):
        infra_fault(f"Expected JSON object in {checkmole_json_path}")

    kernel_replay_passed = verdict.get("status") == "accepted"
    audit_errors: list[str] = []

    if not kernel_replay_passed:
        audit_errors.append(
            f"checkmole rejected ({verdict.get('reason')}): {verdict.get('message')}"
        )
    if verdict.get("module") != args.entry:
        audit_errors.append(
            f"checkmole module mismatch: expected {args.entry!r}, got {verdict.get('module')!r}"
        )

    theorems = verdict.get("theorems", [])
    if not isinstance(theorems, list) or len(theorems) == 0:
        audit_errors.append("checkmole reported zero theorems")
    else:
        allowed_set = set(ALLOWED_AXIOMS)
        for thm in theorems:
            axioms = thm.get("axioms", []) if isinstance(thm, dict) else []
            disallowed = [a for a in axioms if a not in allowed_set]
            if disallowed:
                audit_errors.append(
                    f"theorem {thm.get('name')} uses disallowed axioms: {disallowed}"
                )

    witnesses = verdict.get("witnesses", [])
    app_coupled = verdict.get("application_coupled_witnesses", [])
    dom_coupled = verdict.get("domain_coupled_witnesses", [])
    if not args.no_witness_check:
        if not witnesses:
            audit_errors.append("missing non-vacuity witness_* theorem")
        elif not app_coupled and not dom_coupled:
            audit_errors.append(
                "no witness theorem couples to a main theorem or project domain"
            )

    core_lean_files = sorted(
        p
        for p in [core_dir / "MoleCore.lean", core_dir / "CheckMole.lean"]
        + list((core_dir / "MoleCore").rglob("*.lean"))
        if p.is_file()
    )
    spec_lean_files = sorted(spec_dir.rglob("*.lean"))
    audit_errors.extend(
        check_freshness(
            spec_lean_files + core_lean_files, checkmole_json_path, repo_root
        )
    )

    source_map_present, source_map_errors = validate_source_map(
        repo_root, run_dir / "source_map.json"
    )
    audit_errors.extend(source_map_errors)

    final_exit = EXIT_PASS if not audit_errors else EXIT_REJECTED
    if final_exit != EXIT_PASS and kernel_replay_passed:
        verdict = dict(verdict)
        verdict["status"] = "rejected"
        verdict["reason"] = (
            "invalid-source-map" if source_map_errors else "audit-failed"
        )
        verdict["message"] = "; ".join(audit_errors)

    toolchain = (core_dir / "lean-toolchain").read_text(encoding="utf-8").strip()
    manifest_path = core_dir / "lake-manifest.json"
    manifest_sha = sha256_file(manifest_path) if manifest_path.is_file() else None

    core_files = {
        str(p.relative_to(repo_root)): sha256_file(p)
        for p in sorted(
            p
            for p in [core_dir / "MoleCore.lean"]
            + list((core_dir / "MoleCore").rglob("*.lean"))
            if p.is_file()
        )
    }
    spec_files = {
        str(p.relative_to(run_dir)): sha256_file(p) for p in spec_lean_files
    }

    provenance = {
        "lean_toolchain": toolchain,
        "lakefile_sha256": sha256_file(core_dir / "lakefile.toml"),
        "lake_manifest_sha256": manifest_sha,
        "checkmole_sha256": sha256_file(checkmole_bin),
        "core_files_sha256": core_files,
        "spec_files_sha256": spec_files,
    }

    axiom_audit = {
        "schema_version": "1.0",
        "run_id": args.run_id,
        "entry_module": args.entry,
        "require_witness": not args.no_witness_check,
        "allowed_axioms": ALLOWED_AXIOMS,
        "kernel_replay_passed": kernel_replay_passed,
        "verdict": verdict,
        "source_map_present": source_map_present,
        "source_map_valid": len(source_map_errors) == 0,
        "source_map_errors": source_map_errors,
        "provenance": provenance,
    }

    witness = {
        "schema_version": "1.0",
        "run_id": args.run_id,
        "kind": "lean4",
        "status": "passed" if final_exit == EXIT_PASS else "rejected",
        "exit_code": final_exit,
        "reason": "accepted"
        if final_exit == EXIT_PASS
        else "; ".join(audit_errors),
        "git_sha": git_short_sha(repo_root),
        "audited_at": now_utc_iso(),
        "entry_module": args.entry,
        "params": {
            "entry": args.entry,
            "require_witness": not args.no_witness_check,
        },
        "theorems": [t.get("name") for t in theorems if isinstance(t, dict)],
        "witnesses": witnesses,
        "application_coupled_witnesses": app_coupled,
        "domain_coupled_witnesses": dom_coupled,
        "source_map_valid": len(source_map_errors) == 0,
    }

    write_json_atomic(artifacts_dir / "axiom_audit.json", axiom_audit)
    write_json_atomic(artifacts_dir / "witness.json", witness)

    if args.json:
        print(json.dumps(witness, indent=2))
    elif final_exit == EXIT_PASS:
        print(
            f"[PASS] Lean audit accepted for {args.run_id} "
            f"({len(witness['theorems'])} theorems, {len(witness['witnesses'])} witnesses)."
        )
    else:
        print(
            f"[REJECTED] Lean audit failed for {args.run_id}: {witness['reason']}",
            file=sys.stderr,
        )

    return final_exit


if __name__ == "__main__":
    sys.exit(main())
