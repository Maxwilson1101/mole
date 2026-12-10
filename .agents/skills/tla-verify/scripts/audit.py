#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Pure auditor for TLA+/TLC runs under specs/ and traces/tla/; writes witness JSON."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

VIOLATION_EXIT_CODES = {11, 12, 13}


def atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def infra_fault(msg: str) -> None:
    print(f"[INFRA_FAULT] {msg}", file=sys.stderr)
    sys.exit(3)


def resolve_spec_file(raw: str, repo_root: Path, specs_dir: Path) -> Path:
    raw_path = Path(raw)
    candidates = (
        (raw_path,)
        if raw_path.is_absolute()
        else (repo_root / raw_path, specs_dir / raw_path)
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    infra_fault(f"Spec/config file not found: {raw}")
    raise AssertionError("unreachable")


def resolve_repo_path(raw: str, repo_root: Path) -> Path:
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (repo_root / p).resolve()


def rel_str(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def validate_source_map(
    repo_root: Path, sm_path: Path
) -> tuple[bool, list[str], dict]:
    errors: list[str] = []
    if not sm_path.is_file():
        return False, [f"Missing source_map.json at {rel_str(sm_path, repo_root)}"], {}
    try:
        doc = json.loads(sm_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, [f"Invalid JSON in {sm_path.name}: {exc}"], {}
    if not isinstance(doc, dict):
        return False, [f"{sm_path.name} root must be a JSON object"], {}

    vendor_root = (repo_root / "vendor").resolve()
    anchors = doc.get("anchors")
    if not isinstance(anchors, list) or len(anchors) == 0:
        errors.append(f"{sm_path.name} must contain a non-empty 'anchors' array")
        return False, errors, doc

    for idx, anchor in enumerate(anchors):
        if not isinstance(anchor, dict):
            errors.append(f"source_map anchor #{idx} must be an object")
            continue
        vpath = anchor.get("vendor_path", "")
        lines = anchor.get("lines")
        if (
            not isinstance(vpath, str)
            or not vpath.startswith("vendor/")
            or Path(vpath).is_absolute()
        ):
            errors.append(
                f"anchor #{idx}: vendor_path must be relative under vendor/ ({vpath!r})"
            )
            continue
        full_path = (repo_root / vpath).resolve()
        if not full_path.is_relative_to(vendor_root) or not full_path.is_file():
            errors.append(f"anchor #{idx}: vendor file not found ({vpath})")
            continue
        total_lines = len(
            full_path.read_text(encoding="utf-8", errors="replace").splitlines()
        )
        if (
            not isinstance(lines, list)
            or len(lines) != 2
            or not all(isinstance(x, int) and not isinstance(x, bool) for x in lines)
            or lines[0] < 1
            or lines[0] > lines[1]
            or lines[1] > total_lines
        ):
            errors.append(
                f"anchor #{idx}: invalid line range {lines} for {vpath} (file has {total_lines} lines)"
            )

    allowed_zero = doc.get("allowed_zero_coverage_actions")
    if allowed_zero is not None:
        if not isinstance(allowed_zero, list):
            errors.append("allowed_zero_coverage_actions must be a list when present")
        else:
            for idx, entry in enumerate(allowed_zero):
                if (
                    not isinstance(entry, dict)
                    or not isinstance(entry.get("action"), str)
                    or not entry["action"].strip()
                    or not isinstance(entry.get("reason"), str)
                    or not entry["reason"].strip()
                ):
                    errors.append(
                        f"allowed_zero_coverage_actions[{idx}] must have non-empty 'action' and 'reason'"
                    )

    return len(errors) == 0, errors, doc


def validate_spec_and_cfg(
    spec_path: Path, cfg_path: Path, claim_type: str
) -> list[str]:
    errors: list[str] = []
    if claim_type == "trace_validation":
        return errors

    spec_text = spec_path.read_text(encoding="utf-8", errors="replace")
    cfg_text = cfg_path.read_text(encoding="utf-8", errors="replace")

    if re.search(r"^\s*TypeOK\s*==\s*TRUE\s*$", spec_text, flags=re.MULTILINE):
        errors.append("Forbidden tautological TypeOK == TRUE in specification")
    if not re.search(r"^\s*TypeOK\s*==", spec_text, flags=re.MULTILINE):
        errors.append("Specification must define a non-trivial TypeOK invariant")

    cfg_clean = re.sub(r"\\\*.*", "", cfg_text)
    in_inv = False
    found_typeok = False
    keywords = {
        "SPECIFICATION",
        "INIT",
        "NEXT",
        "CONSTANTS",
        "CONSTANT",
        "INVARIANT",
        "INVARIANTS",
        "PROPERTY",
        "PROPERTIES",
        "CONSTRAINT",
        "CONSTRAINTS",
        "ACTION_CONSTRAINT",
        "ACTION_CONSTRAINTS",
        "SYMMETRY",
        "VIEW",
        "ALIAS",
        "CHECK_DEADLOCK",
        "POSTCONDITION",
    }
    for raw_line in cfg_clean.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_kw = re.match(r"^([A-Z_]+)\b(.*)$", line)
        if m_kw and m_kw.group(1) in keywords:
            in_inv = m_kw.group(1) in {"INVARIANT", "INVARIANTS"}
            if in_inv and re.search(r"\bTypeOK\b", m_kw.group(2)):
                found_typeok = True
        elif in_inv and re.search(r"\bTypeOK\b", line):
            found_typeok = True

    if not found_typeok:
        errors.append("Model .cfg must list TypeOK under INVARIANT")

    return errors


def infer_tlc_exit(log_text: str) -> int | None:
    markers = re.findall(r"===\s*\[TLC[^\]]*exit=(\d+)\]\s*===", log_text)
    if markers:
        return int(markers[-1])
    if "Error: Deadlock reached." in log_text:
        return 11
    if re.search(r"Error:\s+Invariant\s+\S+\s+is violated\.", log_text):
        return 12
    if "Error: Temporal properties were violated." in log_text:
        return 13
    if "Model checking completed. No error has been found." in log_text:
        return 0
    return None


def parse_tlc_log(log_text: str) -> dict:
    info: dict = {
        "states_generated": 0,
        "distinct_states": 0,
        "diameter": None,
        "traces_generated": 0,
        "violated_property": None,
        "action_coverage": {},
        "zero_coverage_actions": [],
        "tlc_exit_code": infer_tlc_exit(log_text),
    }

    m_bfs = re.findall(
        r"(\d+)\s+states generated,\s+(\d+)\s+distinct states found", log_text
    )
    if m_bfs:
        info["states_generated"] = int(m_bfs[-1][0])
        info["distinct_states"] = int(m_bfs[-1][1])

    m_sim_states = re.findall(r"The number of states generated:\s*(\d+)", log_text)
    if m_sim_states:
        info["states_generated"] = int(m_sim_states[-1])
    m_sim_traces = re.findall(
        r"(?:Traces|behaviors)\s+generated:\s*(\d+)", log_text, re.IGNORECASE
    )
    if m_sim_traces:
        info["traces_generated"] = int(m_sim_traces[-1])
    m_sim_alt = re.findall(r"Generated\s+(\d+)\s+traces", log_text, re.IGNORECASE)
    if m_sim_alt and info["traces_generated"] == 0:
        info["traces_generated"] = int(m_sim_alt[-1])

    m_diam = re.findall(
        r"The depth of the complete state graph search is\s+(\d+)", log_text
    )
    if m_diam:
        info["diameter"] = int(m_diam[-1])

    m_inv = re.search(r"Error:\s+Invariant\s+(\S+)\s+is violated\.", log_text)
    if m_inv:
        info["violated_property"] = m_inv.group(1)
    elif "Error: Deadlock reached." in log_text:
        info["violated_property"] = "Deadlock"
    elif "Error: Temporal properties were violated." in log_text:
        info["violated_property"] = "TemporalProperty"

    action_pattern = re.compile(
        r"^<([A-Za-z0-9_]+)\s+line\s+\d+,\s+col\s+\d+\s+to\s+line\s+\d+,\s+col\s+\d+\s+of\s+module\s+[^>]+>:\s*(\d+):(\d+)\s*$",
        re.MULTILINE,
    )
    for m in action_pattern.finditer(log_text):
        act_name = m.group(1)
        distinct_hits = int(m.group(2))
        total_hits = int(m.group(3))
        prev = info["action_coverage"].get(act_name)
        if prev is None:
            info["action_coverage"][act_name] = {
                "distinct": distinct_hits,
                "generated": total_hits,
            }
        else:
            prev["distinct"] = max(prev["distinct"], distinct_hits)
            prev["generated"] = max(prev["generated"], total_hits)

    for act_name, counts in sorted(info["action_coverage"].items()):
        if counts["generated"] == 0:
            info["zero_coverage_actions"].append(act_name)

    return info


def validate_counterexample(ce_path: Path) -> tuple[bool, int]:
    if not ce_path.is_file() or ce_path.stat().st_size == 0:
        return False, 0
    try:
        data = json.loads(ce_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, 0
    if isinstance(data, dict):
        nested = data.get("counterexample")
        if isinstance(nested, dict):
            nested_states = nested.get("state") or nested.get("states") or []
            if isinstance(nested_states, list) and len(nested_states) > 0:
                return True, len(nested_states)
        states = data.get("state") or data.get("states") or []
        if isinstance(states, list) and len(states) > 0:
            return True, len(states)
        return len(data) > 0, len(data)
    if isinstance(data, list) and len(data) > 0:
        return True, len(data)
    return False, 0


def check_freshness(
    inputs: list[Path], artifact_path: Path, repo_root: Path
) -> list[str]:
    artifact_mtime = artifact_path.stat().st_mtime
    stale: list[str] = []
    for src in inputs:
        if src.is_file() and src.stat().st_mtime > artifact_mtime + 1e-6:
            stale.append(
                f"Stale artifact {artifact_path.name}: {rel_str(src, repo_root)} is newer than {artifact_path.name} (re-run make tlc)"
            )
    return stale


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit TLA+/TLC outputs under specs/ and traces/tla/ against anti-slop gates."
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[4]),
        help="Path to Mole repository root",
    )
    parser.add_argument("--spec", required=True, help="Path to .tla file (relative to repo root or specs/)")
    parser.add_argument("--cfg", required=True, help="Path to .cfg file (relative to repo root or specs/)")
    parser.add_argument(
        "--label",
        default="",
        help="Optional check label (defaults to .cfg file stem)",
    )
    parser.add_argument(
        "--mode",
        default="bfs",
        choices=["bfs", "simulate", "trace"],
        help="TLC execution mode",
    )
    parser.add_argument(
        "--claim-type",
        default="",
        choices=["", "refutation", "bounded_check", "trace_validation"],
        help="Claim type (defaults to trace_validation for trace mode, else refutation)",
    )
    parser.add_argument(
        "--output-log",
        default="traces/tla/output.log",
        help="Path to TLC output log (relative to repo root)",
    )
    parser.add_argument(
        "--counterexample",
        default="traces/tla/counterexample.json",
        help="Path to TLC counterexample JSON (relative to repo root)",
    )
    parser.add_argument(
        "--mutation-cfg",
        default="",
        help="Sabotage mutation .cfg for bounded_check non-vacuity",
    )
    parser.add_argument(
        "--mutation-log",
        default="traces/tla/mutation.log",
        help="Path to mutation TLC output log (relative to repo root)",
    )
    parser.add_argument(
        "--source-map",
        default="specs/source_map.json",
        help="Path to source_map.json (relative to repo root)",
    )
    parser.add_argument(
        "--witness-out",
        default="",
        help="Output witness JSON path (default: traces/tla/<label>.witness.json)",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print witness JSON to stdout"
    )
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    specs_dir = repo_root / "specs"

    claim_type = args.claim_type or (
        "trace_validation" if args.mode == "trace" else "refutation"
    )
    spec_path = resolve_spec_file(args.spec, repo_root, specs_dir)
    cfg_path = resolve_spec_file(args.cfg, repo_root, specs_dir)
    label = args.label or cfg_path.stem

    output_log = resolve_repo_path(args.output_log, repo_root)
    ce_path = resolve_repo_path(args.counterexample, repo_root)
    sm_path = resolve_repo_path(args.source_map, repo_root)
    witness_out = (
        resolve_repo_path(args.witness_out, repo_root)
        if args.witness_out
        else (repo_root / "traces" / "tla" / f"{label}.witness.json").resolve()
    )

    if not output_log.is_file():
        infra_fault(f"Missing TLC output log: {output_log}. Run `make tlc` first.")

    mutation_cfg_path: Path | None = None
    mutation_log_path: Path | None = None
    if args.mutation_cfg:
        mutation_cfg_path = resolve_spec_file(args.mutation_cfg, repo_root, specs_dir)
        mutation_log_path = resolve_repo_path(args.mutation_log, repo_root)

    log_text = output_log.read_text(encoding="utf-8", errors="replace")
    parsed = parse_tlc_log(log_text)
    tlc_exit = parsed["tlc_exit_code"]
    source_map_valid, sm_errors, sm_doc = validate_source_map(repo_root, sm_path)
    spec_errors = validate_spec_and_cfg(spec_path, cfg_path, claim_type)
    ce_valid, ce_len = validate_counterexample(ce_path)

    freshness_errors = check_freshness(
        [spec_path, cfg_path], output_log, repo_root
    )

    allowed_zero_map = {
        item["action"]: item["reason"]
        for item in (sm_doc.get("allowed_zero_coverage_actions") or [])
        if isinstance(item, dict) and item.get("action") and item.get("reason")
    }
    unjustified_zero = [
        a for a in parsed["zero_coverage_actions"] if a not in allowed_zero_map
    ]

    mutation_cfg_rel: str | None = None
    mutation_exit: int | None = None
    mutation_passed: bool | None = None
    mutation_errors: list[str] = []
    if mutation_cfg_path is not None:
        mutation_cfg_rel = rel_str(mutation_cfg_path, repo_root)
        if mutation_log_path is None or not mutation_log_path.is_file():
            mutation_passed = False
            mutation_errors.append(
                f"Missing mutation TLC log ({args.mutation_log}); run `make tlc` to execute mutation sabotage check"
            )
        else:
            mutation_errors.extend(
                check_freshness([spec_path, mutation_cfg_path], mutation_log_path, repo_root)
            )
            mut_text = mutation_log_path.read_text(encoding="utf-8", errors="replace")
            mutation_exit = infer_tlc_exit(mut_text)
            mutation_passed = mutation_exit in VIOLATION_EXIT_CODES

    reasons: list[str] = []
    reasons.extend(freshness_errors)
    reasons.extend(sm_errors)
    reasons.extend(spec_errors)
    reasons.extend(mutation_errors)

    if tlc_exit is None:
        reasons.append("Could not determine TLC exit status from output log")
    elif claim_type == "refutation":
        if tlc_exit not in VIOLATION_EXIT_CODES:
            reasons.append(
                f"Expected violation exit code in {sorted(VIOLATION_EXIT_CODES)} for refutation, got {tlc_exit}"
            )
        if not ce_valid:
            reasons.append(
                f"Missing or empty {args.counterexample} for refutation check"
            )
    elif claim_type == "bounded_check":
        if tlc_exit != 0:
            reasons.append(
                f"Expected TLC exit code 0 for bounded_check, got {tlc_exit}"
            )
        if args.mode == "bfs":
            if parsed["distinct_states"] <= 1:
                reasons.append(
                    f"Vacuous BFS check: distinct_states={parsed['distinct_states']} (must be > 1)"
                )
            if unjustified_zero:
                reasons.append(
                    f"Unjustified zero-coverage actions: {', '.join(unjustified_zero)}"
                )
            if mutation_cfg_path is None:
                reasons.append(
                    "bfs bounded_check requires --mutation-cfg non-vacuity check"
                )
            elif not mutation_passed:
                reasons.append(
                    f"Mutation sabotage check failed to trigger violation (exit={mutation_exit})"
                )
        elif args.mode == "simulate":
            if parsed["states_generated"] <= 0:
                reasons.append("Simulation generated 0 states")
            if mutation_cfg_path is not None and not mutation_passed:
                reasons.append(
                    f"Mutation sabotage check failed to trigger violation (exit={mutation_exit})"
                )
    elif claim_type == "trace_validation":
        if tlc_exit != 0:
            reasons.append(f"Trace validation failed with TLC exit code {tlc_exit}")
        if parsed["states_generated"] <= 1:
            reasons.append(
                f"Trace validation explored too few states ({parsed['states_generated']})"
            )

    final_exit = 1 if reasons else 0
    audit_status = "rejected" if reasons else "passed"

    witness = {
        "schema_version": "2.0",
        "label": label,
        "kind": "tlc",
        "status": audit_status,
        "exit_code": final_exit,
        "reason": "; ".join(reasons)
        if reasons
        else "All TLC and anti-slop gates passed",
        "git_sha": git_short_sha(repo_root),
        "audited_at": now_utc_iso(),
        "claim_type": claim_type,
        "tlc_mode": args.mode,
        "params": {
            "spec": rel_str(spec_path, repo_root),
            "cfg": rel_str(cfg_path, repo_root),
            "mutation_cfg": mutation_cfg_rel,
            "output_log": rel_str(output_log, repo_root),
        },
        "tlc_exit_code": tlc_exit,
        "states_generated": parsed["states_generated"],
        "distinct_states": parsed["distinct_states"],
        "diameter": parsed["diameter"],
        "traces_generated": parsed["traces_generated"],
        "action_coverage": parsed["action_coverage"],
        "zero_coverage_actions": parsed["zero_coverage_actions"],
        "unjustified_zero_coverage_actions": unjustified_zero,
        "mutation_cfg": mutation_cfg_rel,
        "mutation_exit_code": mutation_exit,
        "mutation_check_passed": mutation_passed,
        "violated_property": parsed["violated_property"],
        "counterexample_file": rel_str(ce_path, repo_root) if ce_valid else None,
        "counterexample_states": ce_len if ce_valid else 0,
        "source_map_valid": source_map_valid,
    }

    atomic_write_json(witness_out, witness)

    if args.json:
        print(json.dumps(witness, indent=2))
    else:
        tag = "[PASS]" if final_exit == 0 else "[REJECTED]"
        print(f"{tag} {label}: {witness['reason']} (tlc_exit={tlc_exit})")

    sys.exit(final_exit)


if __name__ == "__main__":
    main()
