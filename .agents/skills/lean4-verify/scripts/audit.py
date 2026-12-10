#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Pure auditor for Lean 4 proofs under proofs/ and traces/lean/; validates checkmole verdict, source_map, and SHA-256 provenance."""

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
        else "uncommitted"
    )


def validate_source_map(
    repo_root: Path, source_map_path: Path
) -> tuple[bool, list[str]]:
    if not source_map_path.is_file():
        return False, [f"Missing {source_map_path.name} at {source_map_path}"]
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
                f"Stale {artifact_path.name}: {rel} is newer than {artifact_path.name} (re-run make lean)"
            )
    return stale


def discover_default_entry(proofs_dir: Path) -> str:
    exp_dir = proofs_dir / "Experiments"
    if not exp_dir.is_dir():
        infra_fault(f"Missing {exp_dir}; pass --entry <ModuleName> explicitly.")
    files = sorted(exp_dir.glob("*.lean"))
    if len(files) == 1:
        return f"Experiments.{files[0].stem}"
    if len(files) == 0:
        infra_fault(
            f"No .lean modules found under {exp_dir}; pass --entry <ModuleName> explicitly."
        )
    names = ", ".join(f"Experiments.{p.stem}" for p in files)
    infra_fault(f"Multiple Lean modules found ({names}); pass --entry <ModuleName>.")
    raise AssertionError("unreachable")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit Lean 4 checkmole output, source_map.json, and SHA-256 provenance."
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[4]),
        help="Mole repository root",
    )
    parser.add_argument(
        "--entry",
        default="",
        help="Lean entry module name (e.g. Experiments.ReorgBaselines; auto-detected if single file)",
    )
    parser.add_argument(
        "--checkmole-json",
        default="",
        help="Path to checkmole JSON output (default: traces/lean/<slug>.checkmole.json)",
    )
    parser.add_argument(
        "--source-map",
        default="proofs/source_map.json",
        help="Path to source_map.json (relative to repo root)",
    )
    parser.add_argument(
        "--out-dir",
        default="traces/lean",
        help="Directory for axiom_audit and witness JSON outputs (relative to repo root)",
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
    proofs_dir = repo_root / "proofs"
    if not proofs_dir.is_dir():
        infra_fault(f"Lean proofs workspace missing: {proofs_dir}")
    if not (proofs_dir / "lakefile.toml").is_file():
        infra_fault(f"Missing declarative lakefile.toml: {proofs_dir / 'lakefile.toml'}")
    if (proofs_dir / "lakefile.lean").exists() or (
        proofs_dir / "lakefile.lean"
    ).is_symlink():
        infra_fault(
            f"Forbidden lakefile.lean present in {proofs_dir}; use lakefile.toml only"
        )

    entry = args.entry or discover_default_entry(proofs_dir)
    slug = entry.split(".")[-1]
    entry_file = proofs_dir / Path(*entry.split(".")).with_suffix(".lean")
    if not entry_file.is_file():
        infra_fault(f"Entry Lean file not found: {entry_file}")

    out_dir = (
        Path(args.out_dir).resolve()
        if Path(args.out_dir).is_absolute()
        else (repo_root / args.out_dir).resolve()
    )
    checkmole_json_path = (
        (
            Path(args.checkmole_json).resolve()
            if Path(args.checkmole_json).is_absolute()
            else (repo_root / args.checkmole_json).resolve()
        )
        if args.checkmole_json
        else (out_dir / f"{slug}.checkmole.json").resolve()
    )
    if not checkmole_json_path.is_file():
        infra_fault(
            f"Missing {checkmole_json_path}. Run `make lean ENTRY={entry}` first."
        )

    checkmole_bin = proofs_dir / ".lake/build/bin/checkmole"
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
    if verdict.get("module") != entry:
        audit_errors.append(
            f"checkmole module mismatch: expected {entry!r}, got {verdict.get('module')!r}"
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
        for p in [proofs_dir / "MoleCore.lean", proofs_dir / "CheckMole.lean"]
        + list((proofs_dir / "MoleCore").rglob("*.lean"))
        if p.is_file()
    )
    entry_sub_dir = entry_file.with_suffix("")
    entry_lean_files = sorted(
        [entry_file]
        + (list(entry_sub_dir.rglob("*.lean")) if entry_sub_dir.is_dir() else [])
    )
    audit_errors.extend(
        check_freshness(
            entry_lean_files + core_lean_files, checkmole_json_path, repo_root
        )
    )

    sm_path = (
        Path(args.source_map).resolve()
        if Path(args.source_map).is_absolute()
        else (repo_root / args.source_map).resolve()
    )
    source_map_present, source_map_errors = validate_source_map(repo_root, sm_path)
    audit_errors.extend(source_map_errors)

    final_exit = EXIT_PASS if not audit_errors else EXIT_REJECTED
    if final_exit != EXIT_PASS and kernel_replay_passed:
        verdict = dict(verdict)
        verdict["status"] = "rejected"
        verdict["reason"] = (
            "invalid-source-map" if source_map_errors else "audit-failed"
        )
        verdict["message"] = "; ".join(audit_errors)

    toolchain = (proofs_dir / "lean-toolchain").read_text(encoding="utf-8").strip()
    manifest_path = proofs_dir / "lake-manifest.json"
    manifest_sha = sha256_file(manifest_path) if manifest_path.is_file() else None

    core_files = {
        str(p.relative_to(repo_root)): sha256_file(p)
        for p in sorted(
            p
            for p in [proofs_dir / "MoleCore.lean"]
            + list((proofs_dir / "MoleCore").rglob("*.lean"))
            if p.is_file()
        )
    }
    spec_files = {
        str(p.relative_to(repo_root)): sha256_file(p) for p in entry_lean_files
    }

    provenance = {
        "lean_toolchain": toolchain,
        "lakefile_sha256": sha256_file(proofs_dir / "lakefile.toml"),
        "lake_manifest_sha256": manifest_sha,
        "checkmole_sha256": sha256_file(checkmole_bin),
        "core_files_sha256": core_files,
        "spec_files_sha256": spec_files,
    }

    axiom_audit = {
        "schema_version": "2.0",
        "entry_module": entry,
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
        "schema_version": "2.0",
        "kind": "lean4",
        "status": "passed" if final_exit == EXIT_PASS else "rejected",
        "exit_code": final_exit,
        "reason": "accepted"
        if final_exit == EXIT_PASS
        else "; ".join(audit_errors),
        "git_sha": git_short_sha(repo_root),
        "audited_at": now_utc_iso(),
        "entry_module": entry,
        "params": {
            "entry": entry,
            "require_witness": not args.no_witness_check,
        },
        "theorems": [t.get("name") for t in theorems if isinstance(t, dict)],
        "witnesses": witnesses,
        "application_coupled_witnesses": app_coupled,
        "domain_coupled_witnesses": dom_coupled,
        "source_map_valid": len(source_map_errors) == 0,
    }

    write_json_atomic(out_dir / f"{slug}.axiom_audit.json", axiom_audit)
    write_json_atomic(out_dir / f"{slug}.witness.json", witness)

    if args.json:
        print(json.dumps(witness, indent=2))
    elif final_exit == EXIT_PASS:
        print(
            f"[PASS] Lean audit accepted for {entry} "
            f"({len(witness['theorems'])} theorems, {len(witness['witnesses'])} witnesses)."
        )
    else:
        print(
            f"[REJECTED] Lean audit failed for {entry}: {witness['reason']}",
            file=sys.stderr,
        )

    return final_exit


if __name__ == "__main__":
    sys.exit(main())
