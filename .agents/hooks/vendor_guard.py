#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Antigravity PreToolUse hook blocking writes or edits inside read-only vendor/."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def resolve_target(raw_path: str, cwd: Path) -> Path:
    p = Path(raw_path)
    return (p if p.is_absolute() else cwd / p).resolve()


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    vendor_root = (repo_root / "vendor").resolve()

    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"decision": "allow"}))
        return 0

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        print(json.dumps({"decision": "allow"}))
        return 0

    cwd = Path(payload.get("cwd") or repo_root).resolve()
    tool_call = payload.get("toolCall") or {}
    args = tool_call.get("args") or {}
    target_raw = args.get("Path") or args.get("path") or ""

    if isinstance(target_raw, str) and target_raw.strip():
        target = resolve_target(target_raw.strip(), cwd)
        if target == vendor_root or target.is_relative_to(vendor_root):
            print(
                json.dumps(
                    {
                        "decision": "deny",
                        "reason": (
                            f"Blocked modification of read-only pinned baseline under vendor/: {target_raw}. "
                            "Treat vendor/ submodules as strictly read-only."
                        ),
                    }
                )
            )
            return 0

    print(json.dumps({"decision": "allow"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
