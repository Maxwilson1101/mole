#!/usr/bin/env python3
"""Audit TLA+/TLC runs against anti-slop gates and write uniform run artifacts."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

VIOLATION_EXIT_CODES = {11, 12, 13}


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def atomic_write_json(path: Path, payload: dict) -> None:
    atomic_write_text(path, json.dumps(payload, indent=2) + "\n")


def sanitize_project_name(run_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", run_id.lower()).strip("-")
    if not cleaned:
        return "mole-tlc-run"
    if cleaned.startswith("tlc-"):
        return f"mole-{cleaned}"
    return f"mole-tlc-{cleaned}"


def validate_source_map(repo_root: Path, run_dir: Path) -> tuple[bool, list[str], dict]:
    sm_path = run_dir / "artifacts" / "source_map.json"
    errors: list[str] = []
    if not sm_path.exists():
        return False, ["Missing artifacts/source_map.json"], {}
    try:
        doc = json.loads(sm_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, [f"Invalid JSON in source_map.json: {exc}"], {}

    anchors = doc.get("anchors")
    if not isinstance(anchors, list) or len(anchors) == 0:
        errors.append("source_map.json must contain a non-empty 'anchors' array")
        return False, errors, doc

    for idx, anchor in enumerate(anchors):
        if not isinstance(anchor, dict):
            errors.append(f"source_map.json anchor #{idx} must be an object")
            continue
        vpath = anchor.get("vendor_path", "")
        lines = anchor.get("lines")
        if not isinstance(vpath, str) or not vpath.startswith("vendor/"):
            errors.append(f"Anchor #{idx} vendor_path must start with 'vendor/': {vpath!r}")
            continue
        full = repo_root / vpath
        if not full.is_file():
            errors.append(f"Anchor #{idx} vendor file not found: {vpath}")
            continue
        if (
            not isinstance(lines, list)
            or len(lines) != 2
            or not all(isinstance(n, int) for n in lines)
        ):
            errors.append(f"Anchor #{idx} lines must be [start, end] integers")
            continue
        start, end = lines
        total_lines = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
        if start < 1 or end < start or end > total_lines:
            errors.append(
                f"Anchor #{idx} lines [{start}, {end}] out of range for {vpath} (1..{total_lines})"
            )

    allowed_zero = doc.get("allowed_zero_coverage_actions", [])
    if allowed_zero is not None:
        if not isinstance(allowed_zero, list):
            errors.append("allowed_zero_coverage_actions must be a list when present")
        else:
            for idx, item in enumerate(allowed_zero):
                if (
                    not isinstance(item, dict)
                    or not item.get("action")
                    or not item.get("reason")
                ):
                    errors.append(
                        f"allowed_zero_coverage_actions[{idx}] requires non-empty 'action' and 'reason'"
                    )

    return len(errors) == 0, errors, doc


def validate_spec_and_cfg(spec_path: Path, cfg_path: Path, claim_type: str) -> list[str]:
    errors: list[str] = []
    if claim_type == "trace_validation":
        return errors

    spec_text = spec_path.read_text(encoding="utf-8", errors="replace")
    cfg_text = cfg_path.read_text(encoding="utf-8", errors="replace")

    if re.search(r"^\s*TypeOK\s*==\s*TRUE\s*$", spec_text, flags=re.MULTILINE):
        errors.append("Forbidden tautological TypeOK == TRUE in specification")

    if not re.search(r"^\s*TypeOK\s*==", spec_text, flags=re.MULTILINE):
        errors.append("Specification must define a non-trivial TypeOK invariant")

    # Strip TLA+ line comments (\*) from cfg before inspecting INVARIANT entries.
    cfg_clean = re.sub(r"\\\*.*", "", cfg_text)
    in_inv = False
    found_typeok = False
    for raw_line in cfg_clean.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_kw = re.match(r"^([A-Z_]+)\b(.*)$", line)
        if m_kw and m_kw.group(1) in {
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
        }:
            kw = m_kw.group(1)
            rest = m_kw.group(2).strip()
            in_inv = kw in {"INVARIANT", "INVARIANTS"}
            if in_inv and re.search(r"\bTypeOK\b", rest):
                found_typeok = True
        elif in_inv and re.search(r"\bTypeOK\b", line):
            found_typeok = True

    if not found_typeok:
        errors.append("Model .cfg must list TypeOK under INVARIANT")

    return errors


def parse_tlc_log(log_text: str) -> dict:
    info: dict = {
        "states_generated": 0,
        "distinct_states": 0,
        "diameter": None,
        "traces_generated": 0,
        "violated_property": None,
        "action_coverage": {},
        "zero_coverage_actions": [],
    }

    # BFS summary line: "N states generated, M distinct states found, K states left on queue."
    m_bfs = re.findall(
        r"(\d+)\s+states generated,\s+(\d+)\s+distinct states found", log_text
    )
    if m_bfs:
        info["states_generated"] = int(m_bfs[-1][0])
        info["distinct_states"] = int(m_bfs[-1][1])

    # Simulation summary line: "The number of states generated: N" / "Traces generated: T"
    m_sim_states = re.findall(r"The number of states generated:\s*(\d+)", log_text)
    if m_sim_states:
        info["states_generated"] = int(m_sim_states[-1])
    m_sim_traces = re.findall(r"(?:Traces|behaviors)\s+generated:\s*(\d+)", log_text, re.IGNORECASE)
    if m_sim_traces:
        info["traces_generated"] = int(m_sim_traces[-1])
    m_sim_alt = re.findall(r"Generated\s+(\d+)\s+traces", log_text, re.IGNORECASE)
    if m_sim_alt and info["traces_generated"] == 0:
        info["traces_generated"] = int(m_sim_alt[-1])

    m_diam = re.findall(r"The depth of the complete state graph search is\s+(\d+)", log_text)
    if m_diam:
        info["diameter"] = int(m_diam[-1])

    m_inv = re.search(r"Error:\s+Invariant\s+(\S+)\s+is violated\.", log_text)
    if m_inv:
        info["violated_property"] = m_inv.group(1)
    elif "Error: Deadlock reached." in log_text:
        info["violated_property"] = "Deadlock"
    elif "Error: Temporal properties were violated." in log_text:
        info["violated_property"] = "TemporalProperty"

    # Parse top-level action coverage lines emitted by TLC -coverage 1.
    # Variable lines have a single count ("<var line ...>: N") and must be ignored.
    # Action lines always report two counts ("distinct:generated"), with optional
    # parenthesized location suffix before '>':
    #   <Init line 53, col 1 to line 53, col 4 of module Foo>: 1:1
    #   <CosmosDeliver line 108, ... of module Foo (110 5 113 74)>: 12:12
    #   <HorizonIdle line 129, ... of module Foo>: 0:10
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
    except Exception:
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


def build_summary(
    run_id: str,
    run_dir: Path,
    status: str,
    reasons: list[str],
    claim_type: str,
    tlc_mode: str,
    spec_rel: str,
    cfg_rel: str,
    tlc_exit: int,
    parsed: dict,
    mutation_cfg_rel: str | None,
    mutation_exit: int | None,
    mutation_passed: bool | None,
    ce_valid: bool,
    ce_len: int,
    upstream_runs: list[str],
    duration_sec: int,
) -> str:
    lines = [
        f"# Run Summary: {run_id}",
        "",
        f"- Status: {status.upper()} (`claim_type={claim_type}`, `tlc_mode={tlc_mode}`, `tlc_exit_code={tlc_exit}`)",
        f"- Tool Kind: `tlc` (`formal/tla/tla2tools.jar` + `formal/tla/CommunityModules-deps.jar`)",
        f"- Duration: {duration_sec}s",
    ]
    if upstream_runs:
        refs = ", ".join(f"[{r}](../{r}/summary.md)" for r in upstream_runs)
        lines.append(f"- Upstream Anchors: {refs}")
    if parsed["violated_property"]:
        lines.append(f"- Violated Property: `{parsed['violated_property']}`")
    lines.append(
        f"- State Metrics: generated={parsed['states_generated']}, distinct={parsed['distinct_states']}, diameter={parsed['diameter']}"
    )
    if tlc_mode == "simulate":
        lines.append(f"- Simulation Traces: {parsed['traces_generated']}")
    if parsed["action_coverage"]:
        cov_str = ", ".join(
            f"{k}={v['generated']}:{v['distinct']}"
            for k, v in sorted(parsed["action_coverage"].items())
        )
        lines.append(f"- Action Coverage: {cov_str}")
    if parsed["zero_coverage_actions"]:
        lines.append(
            f"- Zero-Coverage Actions: {', '.join(parsed['zero_coverage_actions'])}"
        )
    if mutation_cfg_rel is not None:
        lines.append(
            f"- Mutation Check: `{mutation_cfg_rel}` exit={mutation_exit} (`mutation_check_passed={mutation_passed}`)"
        )
    if ce_valid:
        lines.append(
            f"- Counterexample: [counterexample.json](./artifacts/counterexample.json) ({ce_len} states)"
        )
    if reasons:
        lines.append(f"- Audit Notes: {'; '.join(reasons)}")
    lines.extend(
        [
            "- Entrypoint: [run.sh](./run.sh)",
            f"- Specification: [{Path(spec_rel).name}](./{spec_rel})",
            f"- Configuration: [{Path(cfg_rel).name}](./{cfg_rel})",
            "- Source Map: [source_map.json](./artifacts/source_map.json)",
            "- Witness Summary: [witness.json](./artifacts/witness.json)",
            "- Raw Output: [output.log](./artifacts/output.log)",
        ]
    )
    if (run_dir / "artifacts" / "trace_validation.log").is_file():
        lines.append(
            "- Trace Validation Log: [trace_validation.log](./artifacts/trace_validation.log)"
        )
    if (run_dir / "artifacts" / "simulation.log").is_file():
        lines.append(
            "- Deep Simulation Log: [simulation.log](./artifacts/simulation.log)"
        )
    artifacts_dir = run_dir / "artifacts"
    skip_extra = {
        "output.log",
        "trace_validation.log",
        "simulation.log",
        "witness.json",
        "source_map.json",
        "counterexample.json",
    }
    if artifacts_dir.is_dir():
        for extra in sorted(artifacts_dir.iterdir()):
            if extra.is_file() and extra.name not in skip_extra and extra.suffix in {".log", ".json"}:
                lines.append(f"- Companion Artifact: [{extra.name}](./artifacts/{extra.name})")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit TLA+/TLC verification run.")
    parser.add_argument("--repo-root", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--cfg", required=True)
    parser.add_argument("--mode", required=True, choices=["bfs", "simulate", "trace"])
    parser.add_argument(
        "--claim-type",
        required=True,
        choices=["refutation", "bounded_check", "trace_validation"],
    )
    parser.add_argument("--sany-exit", type=int, required=True)
    parser.add_argument("--tlc-exit", type=int, required=True)
    parser.add_argument("--mutation-cfg", default="")
    parser.add_argument("--mutation-exit", type=int, default=-1)
    parser.add_argument("--trace-json", default="")
    parser.add_argument("--upstream-run", action="append", default=[])
    parser.add_argument("--draft-ref", default="")
    parser.add_argument("--started-at", required=True)
    parser.add_argument("--finished-at", required=True)
    parser.add_argument("--duration-sec", type=int, required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--workers", default="auto")
    parser.add_argument("--sim-num", type=int, default=1000)
    parser.add_argument("--sim-depth", type=int, default=30)
    parser.add_argument("--no-deadlock-check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    run_dir = Path(args.run_dir).resolve()
    spec_path = Path(args.spec).resolve()
    cfg_path = Path(args.cfg).resolve()
    output_log = run_dir / "artifacts" / "output.log"
    ce_path = run_dir / "artifacts" / "counterexample.json"

    log_text = output_log.read_text(encoding="utf-8", errors="replace") if output_log.exists() else ""
    parsed = parse_tlc_log(log_text)

    source_map_valid, sm_errors, sm_doc = validate_source_map(repo_root, run_dir)
    spec_errors = validate_spec_and_cfg(spec_path, cfg_path, args.claim_type)
    ce_valid, ce_len = validate_counterexample(ce_path)

    allowed_zero_map = {
        item["action"]: item["reason"]
        for item in sm_doc.get("allowed_zero_coverage_actions", [])
        if isinstance(item, dict) and item.get("action") and item.get("reason")
    }
    unjustified_zero = [
        a for a in parsed["zero_coverage_actions"] if a not in allowed_zero_map
    ]

    mutation_cfg_rel: str | None = None
    mutation_exit: int | None = None
    mutation_passed: bool | None = None
    if args.mutation_cfg:
        mutation_cfg_rel = str(Path(args.mutation_cfg).resolve().relative_to(run_dir))
        mutation_exit = args.mutation_exit
        mutation_passed = args.mutation_exit in VIOLATION_EXIT_CODES

    reasons: list[str] = []
    reasons.extend(sm_errors)
    reasons.extend(spec_errors)

    if args.sany_exit != 0:
        reasons.append(f"SANY failed with exit code {args.sany_exit}")

    if args.claim_type == "refutation":
        if args.tlc_exit not in VIOLATION_EXIT_CODES:
            reasons.append(
                f"Expected violation exit code in {sorted(VIOLATION_EXIT_CODES)} for refutation, got {args.tlc_exit}"
            )
        if not ce_valid:
            reasons.append("Missing or empty artifacts/counterexample.json for refutation run")
    elif args.claim_type == "bounded_check":
        if args.tlc_exit != 0:
            reasons.append(f"Expected TLC exit code 0 for bounded_check, got {args.tlc_exit}")
        if args.mode == "bfs":
            if parsed["distinct_states"] <= 1:
                reasons.append(
                    f"Vacuous BFS check: distinct_states={parsed['distinct_states']} (must be > 1)"
                )
            if unjustified_zero:
                reasons.append(
                    f"Unjustified zero-coverage actions: {', '.join(unjustified_zero)}"
                )
            if not args.mutation_cfg:
                reasons.append("bfs bounded_check requires --mutation-cfg non-vacuity check")
            elif not mutation_passed:
                reasons.append(
                    f"Mutation sabotage check failed to trigger violation (exit={args.mutation_exit})"
                )
        elif args.mode == "simulate":
            if parsed["states_generated"] <= 0:
                reasons.append("Simulation generated 0 states")
            if args.mutation_cfg and not mutation_passed:
                reasons.append(
                    f"Mutation sabotage check failed to trigger violation (exit={args.mutation_exit})"
                )
    elif args.claim_type == "trace_validation":
        if args.tlc_exit != 0:
            reasons.append(
                f"Trace validation failed with TLC exit code {args.tlc_exit}"
            )
        if parsed["states_generated"] <= 1:
            reasons.append(
                f"Trace validation explored too few states ({parsed['states_generated']})"
            )

    if args.sany_exit != 0:
        audit_status = "infra_fault"
        final_exit = 3
    elif reasons:
        audit_status = "rejected"
        final_exit = 1
    else:
        audit_status = "passed"
        final_exit = 0

    upstream_runs = list(dict.fromkeys(args.upstream_run + sm_doc.get("upstream_run_refs", [])))
    spec_rel = str(spec_path.relative_to(run_dir))
    cfg_rel = str(cfg_path.relative_to(run_dir))

    witness = {
        "schema_version": "1.0",
        "status": audit_status,
        "reason": "; ".join(reasons) if reasons else "All TLC and anti-slop gates passed",
        "claim_type": args.claim_type,
        "tlc_mode": args.mode,
        "sany_exit_code": args.sany_exit,
        "tlc_exit_code": args.tlc_exit,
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
        "counterexample_file": "artifacts/counterexample.json" if ce_valid else None,
        "counterexample_states": ce_len if ce_valid else 0,
        "source_map_valid": source_map_valid,
    }

    meta = {
        "schema_version": "1.0",
        "run_id": args.run_id,
        "tool_kind": "tlc",
        "draft_ref": args.draft_ref or None,
        "project_name": sanitize_project_name(args.run_id),
        "git_sha": args.git_sha,
        "upstream_run_refs": upstream_runs,
        "params": {
            "claim_type": args.claim_type,
            "tlc_mode": args.mode,
            "spec": spec_rel,
            "cfg": cfg_rel,
            "mutation_cfg": mutation_cfg_rel,
            "trace_json": args.trace_json or None,
            "workers": args.workers,
            "sim_num": args.sim_num if args.mode == "simulate" else None,
            "sim_depth": args.sim_depth if args.mode == "simulate" else None,
            "check_deadlock": not args.no_deadlock_check,
        },
        "started_at": args.started_at,
        "finished_at": args.finished_at,
        "duration_sec": args.duration_sec,
        "status": audit_status,
        "exit_code": final_exit,
    }

    summary = build_summary(
        run_id=args.run_id,
        run_dir=run_dir,
        status=audit_status,
        reasons=reasons,
        claim_type=args.claim_type,
        tlc_mode=args.mode,
        spec_rel=spec_rel,
        cfg_rel=cfg_rel,
        tlc_exit=args.tlc_exit,
        parsed=parsed,
        mutation_cfg_rel=mutation_cfg_rel,
        mutation_exit=mutation_exit,
        mutation_passed=mutation_passed,
        ce_valid=ce_valid,
        ce_len=ce_len,
        upstream_runs=upstream_runs,
        duration_sec=args.duration_sec,
    )

    atomic_write_json(run_dir / "artifacts" / "witness.json", witness)
    atomic_write_json(run_dir / "meta.json", meta)
    atomic_write_text(run_dir / "summary.md", summary)

    if args.json:
        print(json.dumps(witness, indent=2))
    else:
        tag = "[PASS]" if final_exit == 0 else ("[INFRA_FAULT]" if final_exit == 3 else "[REJECTED]")
        print(f"{tag} {args.run_id}: {witness['reason']} (tlc_exit={args.tlc_exit})")

    sys.exit(final_exit)


if __name__ == "__main__":
    main()
