#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Run SANY + TLC, audit against anti-slop gates, and write uniform run artifacts."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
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
    except (OSError, json.JSONDecodeError) as exc:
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
            errors.append(
                f"Anchor #{idx} vendor_path must start with 'vendor/': {vpath!r}"
            )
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
        total_lines = len(
            full.read_text(encoding="utf-8", errors="replace").splitlines()
        )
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


def build_summary_scaffold(
    run_id: str,
    started_at: str,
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
) -> str:
    run_date = started_at[:10] if len(started_at) >= 10 else "1970-01-01"
    lines = [
        "---",
        f"id: {run_id}",
        "kind: tlc",
        f"date: {run_date}",
        f"tags: [tlc, {claim_type}, {tlc_mode}]",
        "---",
        "",
        f"# {run_id}",
        "",
        "## Claim & Context",
        "",
        f"TODO: Describe the protocol claim tested by `{Path(spec_rel).name}` (`{Path(cfg_rel).name}`) and link related notes with `[[runs/...]]` or `[[memory/...]]`.",
        "",
        "## Outcome & Key Metrics",
        "",
        f"- **TLC Result**: `claim_type={claim_type}`, `tlc_mode={tlc_mode}`, `tlc_exit_code={tlc_exit}`.",
        f"- **State Space**: generated={parsed['states_generated']}, distinct={parsed['distinct_states']}, diameter={parsed['diameter']}.",
    ]
    if parsed["violated_property"]:
        lines.append(f"- **Violated Property**: `{parsed['violated_property']}`.")
    if mutation_cfg_rel is not None:
        lines.append(
            f"- **Mutation Check**: `{mutation_cfg_rel}` exit={mutation_exit} (`mutation_check_passed={mutation_passed}`)."
        )
    lines.extend(
        [
            "",
            "## Deep-Dive Map",
            "",
            "| Need | File |",
            "| --- | --- |",
            "| Re-run model check | [run.sh](./run.sh) |",
            f"| Inspect TLA+ spec | [{Path(spec_rel).name}](./{spec_rel}) |",
            f"| Inspect TLC config | [{Path(cfg_rel).name}](./{cfg_rel}) |",
            "| Audit vendor source anchors | [source_map.json](./artifacts/source_map.json) |",
            "| Inspect machine witness & coverage | [witness.json](./artifacts/witness.json) |",
            "| Inspect raw SANY/TLC log | [output.log](./artifacts/output.log) |",
        ]
    )
    if ce_valid:
        lines.append(
            f"| Inspect {ce_len}-state counterexample | [counterexample.json](./artifacts/counterexample.json) |"
        )
    return "\n".join(lines) + "\n"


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


def resolve_input_file(
    raw: str, spec_dir: Path, run_dir: Path, repo_root: Path
) -> Path:
    for candidate in (Path(raw), spec_dir / raw, run_dir / raw, repo_root / raw):
        if candidate.is_file():
            return candidate.resolve()
    infra_fault(f"Input file not found: {raw}")
    raise AssertionError("unreachable")


def stage_into_spec_dir(src: Path, spec_dir: Path) -> Path:
    dst = (spec_dir / src.name).resolve()
    if src != dst:
        shutil.copy2(src, dst)
    return dst


def clean_ttrace_files(spec_dir: Path) -> None:
    for pattern in ("*_TTrace_*.tla", "*_TTrace_*.bin"):
        for f in spec_dir.glob(pattern):
            f.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run SANY + TLC and audit TLA+ verification artifacts."
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[4]),
        help="Path to Mole repository root",
    )
    parser.add_argument("--run-id", required=True, help="Unique run identifier")
    parser.add_argument("--run-dir", default="", help="Override run directory path")
    parser.add_argument("--spec", required=True, help="Path to .tla specification file")
    parser.add_argument("--cfg", required=True, help="Path to .cfg model configuration")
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
        "--mutation-cfg",
        default="",
        help="Sabotage mutation .cfg for non-vacuity check",
    )
    parser.add_argument(
        "--trace-json",
        default="",
        help="Docker trace.json path (exported as TRACE_PATH)",
    )
    parser.add_argument(
        "--workers", default="auto", help="TLC worker threads (default: auto)"
    )
    parser.add_argument(
        "--sim-num", type=int, default=1000, help="Simulation trace count"
    )
    parser.add_argument(
        "--sim-depth", type=int, default=30, help="Simulation max depth"
    )
    parser.add_argument(
        "--no-deadlock-check", action="store_true", help="Pass -deadlock to TLC"
    )
    parser.add_argument(
        "--json", action="store_true", help="Print witness JSON to stdout"
    )
    args = parser.parse_args()

    claim_type = args.claim_type or (
        "trace_validation" if args.mode == "trace" else "refutation"
    )

    if shutil.which("java") is None:
        infra_fault("Required command not found: java")

    repo_root = Path(args.repo_root).resolve()
    tla_dir = repo_root / "formal" / "tla"
    tla2tools_jar = tla_dir / "tla2tools.jar"
    community_jar = tla_dir / "CommunityModules-deps.jar"
    if not (
        tla2tools_jar.is_file()
        and tla2tools_jar.stat().st_size > 0
        and community_jar.is_file()
        and community_jar.stat().st_size > 0
    ):
        infra_fault(
            f"Missing TLA+ JARs in {tla_dir}. Run: bash scripts/setup.sh --only tla"
        )

    run_dir = (
        Path(args.run_dir).resolve()
        if args.run_dir
        else (repo_root / "research" / "runs" / args.run_id).resolve()
    )
    spec_dir = run_dir / "artifacts" / "spec"
    work_dir = run_dir / "work"
    meta_dir = work_dir / "tlc-meta"
    output_log = run_dir / "artifacts" / "output.log"
    ce_path = run_dir / "artifacts" / "counterexample.json"

    spec_dir.mkdir(parents=True, exist_ok=True)
    if meta_dir.exists():
        shutil.rmtree(meta_dir)
    meta_dir.mkdir(parents=True, exist_ok=True)
    ce_path.unlink(missing_ok=True)

    spec_path = stage_into_spec_dir(
        resolve_input_file(args.spec, spec_dir, run_dir, repo_root), spec_dir
    )
    cfg_path = stage_into_spec_dir(
        resolve_input_file(args.cfg, spec_dir, run_dir, repo_root), spec_dir
    )
    mutation_cfg_path: Path | None = None
    if args.mutation_cfg:
        mutation_cfg_path = stage_into_spec_dir(
            resolve_input_file(args.mutation_cfg, spec_dir, run_dir, repo_root),
            spec_dir,
        )
    trace_json_abs = (
        str(resolve_input_file(args.trace_json, spec_dir, run_dir, repo_root))
        if args.trace_json
        else ""
    )

    tla_cp = f"{tla2tools_jar}:{community_jar}"
    started_at = now_utc_iso()
    start_monotonic = time.monotonic()
    git_sha = git_short_sha(repo_root)

    # 1. Run SANY syntax and semantic check
    log_chunks = [f"=== [SANY] {spec_path.name} ===\n"]
    sany_res = subprocess.run(
        ["java", "-XX:+UseParallelGC", "-cp", tla_cp, "tla2sany.SANY", spec_path.name],
        cwd=spec_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    sany_out = sany_res.stdout + sany_res.stderr
    log_chunks.append(sany_out)
    sany_exit = sany_res.returncode
    if sany_exit == 0 and re.search(
        r"(?m)^\*\*\* Errors:|Parsing or semantic analysis failed", sany_out
    ):
        sany_exit = 150

    tlc_exit = 150
    mutation_exit_code = -1

    if sany_exit != 0:
        output_log.write_text("".join(log_chunks), encoding="utf-8")
        print(
            f"[INFRA_FAULT] SANY failed with exit code {sany_exit}. See {output_log}",
            file=sys.stderr,
        )
    else:
        # 2. Run TLC in requested mode
        tlc_args = [
            "-workers",
            str(args.workers),
            "-metadir",
            str(meta_dir),
            "-config",
            cfg_path.name,
            "-dumpTrace",
            "json",
            str(ce_path),
        ]
        if args.no_deadlock_check:
            tlc_args.append("-deadlock")
        if args.mode in ("bfs", "trace"):
            tlc_args.extend(["-coverage", "1"])
        elif args.mode == "simulate":
            tlc_args.extend(
                [
                    "-simulate",
                    f"num={args.sim_num}",
                    "-depth",
                    str(args.sim_depth),
                    "-coverage",
                    "1",
                ]
            )

        log_chunks.append(
            f"\n=== [TLC mode={args.mode}] {spec_path.name} ({cfg_path.name}) ===\n"
        )
        tlc_env = os.environ.copy()
        if trace_json_abs:
            tlc_env["TRACE_PATH"] = trace_json_abs

        tlc_res = subprocess.run(
            [
                "java",
                "-XX:+UseParallelGC",
                "-cp",
                tla_cp,
                "tlc2.TLC",
                *tlc_args,
                spec_path.name,
            ],
            cwd=spec_dir,
            env=tlc_env,
            capture_output=True,
            text=True,
            check=False,
        )
        tlc_exit = tlc_res.returncode
        log_chunks.append(tlc_res.stdout + tlc_res.stderr)
        output_log.write_text("".join(log_chunks), encoding="utf-8")
        clean_ttrace_files(spec_dir)

        # 3. Optional sabotage mutation check
        if mutation_cfg_path is not None:
            mut_meta = work_dir / "tlc-meta-mutation"
            mut_ce = work_dir / "mutation-counterexample.json"
            mut_log = work_dir / "mutation.log"
            if mut_meta.exists():
                shutil.rmtree(mut_meta)
            mut_meta.mkdir(parents=True, exist_ok=True)
            mut_ce.unlink(missing_ok=True)

            mut_args = [
                "-workers",
                str(args.workers),
                "-metadir",
                str(mut_meta),
                "-config",
                mutation_cfg_path.name,
                "-dumpTrace",
                "json",
                str(mut_ce),
            ]
            if args.no_deadlock_check:
                mut_args.append("-deadlock")
            mut_res = subprocess.run(
                [
                    "java",
                    "-XX:+UseParallelGC",
                    "-cp",
                    tla_cp,
                    "tlc2.TLC",
                    *mut_args,
                    spec_path.name,
                ],
                cwd=spec_dir,
                capture_output=True,
                text=True,
                check=False,
            )
            mutation_exit_code = mut_res.returncode
            mut_log.write_text(mut_res.stdout + mut_res.stderr, encoding="utf-8")
            clean_ttrace_files(spec_dir)

    finished_at = now_utc_iso()
    duration_sec = int(time.monotonic() - start_monotonic)

    # 4. Run anti-slop auditor and emit artifacts/witness.json
    log_text = (
        output_log.read_text(encoding="utf-8", errors="replace")
        if output_log.exists()
        else ""
    )
    parsed = parse_tlc_log(log_text)

    source_map_valid, sm_errors, sm_doc = validate_source_map(repo_root, run_dir)
    spec_errors = validate_spec_and_cfg(spec_path, cfg_path, claim_type)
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
    if mutation_cfg_path is not None:
        mutation_cfg_rel = str(mutation_cfg_path.relative_to(run_dir))
        mutation_exit = mutation_exit_code
        mutation_passed = mutation_exit_code in VIOLATION_EXIT_CODES

    reasons: list[str] = []
    reasons.extend(sm_errors)
    reasons.extend(spec_errors)

    if sany_exit != 0:
        reasons.append(f"SANY failed with exit code {sany_exit}")

    if claim_type == "refutation":
        if tlc_exit not in VIOLATION_EXIT_CODES:
            reasons.append(
                f"Expected violation exit code in {sorted(VIOLATION_EXIT_CODES)} for refutation, got {tlc_exit}"
            )
        if not ce_valid:
            reasons.append(
                "Missing or empty artifacts/counterexample.json for refutation run"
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
                    f"Mutation sabotage check failed to trigger violation (exit={mutation_exit_code})"
                )
        elif args.mode == "simulate":
            if parsed["states_generated"] <= 0:
                reasons.append("Simulation generated 0 states")
            if mutation_cfg_path is not None and not mutation_passed:
                reasons.append(
                    f"Mutation sabotage check failed to trigger violation (exit={mutation_exit_code})"
                )
    elif claim_type == "trace_validation":
        if tlc_exit != 0:
            reasons.append(f"Trace validation failed with TLC exit code {tlc_exit}")
        if parsed["states_generated"] <= 1:
            reasons.append(
                f"Trace validation explored too few states ({parsed['states_generated']})"
            )

    if sany_exit != 0:
        audit_status = "infra_fault"
        final_exit = 3
    elif reasons:
        audit_status = "rejected"
        final_exit = 1
    else:
        audit_status = "passed"
        final_exit = 0

    spec_rel = str(spec_path.relative_to(run_dir))
    cfg_rel = str(cfg_path.relative_to(run_dir))

    witness = {
        "schema_version": "1.0",
        "run_id": args.run_id,
        "kind": "tlc",
        "status": audit_status,
        "exit_code": final_exit,
        "reason": "; ".join(reasons)
        if reasons
        else "All TLC and anti-slop gates passed",
        "git_sha": git_sha,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_sec": duration_sec,
        "claim_type": claim_type,
        "tlc_mode": args.mode,
        "params": {
            "spec": spec_rel,
            "cfg": cfg_rel,
            "mutation_cfg": mutation_cfg_rel,
            "trace_json": trace_json_abs or None,
            "workers": args.workers,
            "sim_num": args.sim_num if args.mode == "simulate" else None,
            "sim_depth": args.sim_depth if args.mode == "simulate" else None,
            "check_deadlock": not args.no_deadlock_check,
        },
        "sany_exit_code": sany_exit,
        "tlc_exit_code": tlc_exit,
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

    atomic_write_json(run_dir / "artifacts" / "witness.json", witness)

    summary_path = run_dir / "summary.md"
    if not summary_path.exists():
        scaffold = build_summary_scaffold(
            run_id=args.run_id,
            started_at=started_at,
            claim_type=claim_type,
            tlc_mode=args.mode,
            spec_rel=spec_rel,
            cfg_rel=cfg_rel,
            tlc_exit=tlc_exit,
            parsed=parsed,
            mutation_cfg_rel=mutation_cfg_rel,
            mutation_exit=mutation_exit,
            mutation_passed=mutation_passed,
            ce_valid=ce_valid,
            ce_len=ce_len,
        )
        atomic_write_text(summary_path, scaffold)

    if args.json:
        print(json.dumps(witness, indent=2))
    else:
        tag = (
            "[PASS]"
            if final_exit == 0
            else ("[INFRA_FAULT]" if final_exit == 3 else "[REJECTED]")
        )
        print(f"{tag} {args.run_id}: {witness['reason']} (tlc_exit={tlc_exit})")

    sys.exit(final_exit)


if __name__ == "__main__":
    main()
