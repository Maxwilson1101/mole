#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Deterministic memory/ wikilink, relative-link, and index linter (CLI + Stop hook)."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

WIKILINK_RE = re.compile(r"\[\[([^\[\]]+)\]\]")
MDLINK_RE = re.compile(r"(?<!\!)\[[^\]]+\]\(([^)]+)\)")


def strip_code(text: str) -> str:
    no_fenced = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    return re.sub(r"`[^`\n]+`", "", no_fenced)


def resolve_wikilink(memory_dir: Path, raw_target: str) -> tuple[Path | None, str | None]:
    target = raw_target.split("|", 1)[0].split("#", 1)[0].strip()
    if not target:
        return None, "empty wikilink target"
    if target.startswith(("runs/", "memory/")):
        return (
            None,
            f"obsolete prefix in [[{raw_target}]]; anchor wikilinks directly under memory/ (e.g., [[index]], [[protocol/<slug>]], [[engineering/<slug>]])",
        )
    if target in {"index", "index.md"}:
        return memory_dir / "index.md", None
    if target.startswith(("protocol/", "engineering/")):
        rel = target if target.endswith(".md") else f"{target}.md"
        return memory_dir / rel, None
    return (
        None,
        f"wikilink [[{raw_target}]] must use [[index]], [[protocol/<slug>]], or [[engineering/<slug>]]",
    )


def check_md_link(md_file: Path, raw_link: str) -> str | None:
    link = raw_link.strip()
    if not link or link.startswith(
        ("http://", "https://", "mailto:", "#", "file://", "conversation://")
    ):
        return None
    path_part, _, frag = link.partition("#")
    if not path_part:
        return None
    resolved = (md_file.parent / path_part).resolve()
    if not resolved.exists():
        return f"broken Markdown link ({raw_link}) -> {resolved}"
    if frag and resolved.is_file():
        m_lines = re.match(r"^L(\d+)(?:-L(\d+))?$", frag)
        if m_lines:
            start = int(m_lines.group(1))
            end = int(m_lines.group(2) or start)
            total = len(resolved.read_text(encoding="utf-8", errors="replace").splitlines())
            if start < 1 or start > end or end > total:
                return f"invalid line anchor ({raw_link}): file has {total} lines"
    return None


def lint_memory(repo_root: Path) -> list[str]:
    memory_dir = repo_root / "memory"
    errors: list[str] = []

    if not memory_dir.is_dir():
        return ["Missing memory/ directory"]

    index_path = memory_dir / "index.md"
    if not index_path.is_file():
        errors.append("Missing memory/index.md")
        return errors

    md_files = sorted(memory_dir.rglob("*.md"))
    for md_file in md_files:
        rel = md_file.relative_to(repo_root)
        cleaned = strip_code(md_file.read_text(encoding="utf-8"))

        for match in WIKILINK_RE.finditer(cleaned):
            raw = match.group(1)
            resolved, err = resolve_wikilink(memory_dir, raw)
            if err is not None:
                errors.append(f"{rel}: {err}")
            elif resolved is None or not resolved.is_file():
                errors.append(f"{rel}: unresolved wikilink [[{raw}]] -> {resolved}")

        for match in MDLINK_RE.finditer(cleaned):
            err = check_md_link(md_file, match.group(1))
            if err is not None:
                errors.append(f"{rel}: {err}")

    index_cleaned = strip_code(index_path.read_text(encoding="utf-8"))
    indexed_targets: set[Path] = set()
    for match in WIKILINK_RE.finditer(index_cleaned):
        resolved, err = resolve_wikilink(memory_dir, match.group(1))
        if err is None and resolved is not None:
            indexed_targets.add(resolved.resolve())

    for sub in ("protocol", "engineering"):
        sub_dir = memory_dir / sub
        if not sub_dir.is_dir():
            continue
        for note in sorted(sub_dir.glob("*.md")):
            if note.resolve() not in indexed_targets:
                rel_note = note.relative_to(memory_dir).with_suffix("")
                errors.append(
                    f"memory/index.md: unindexed memory note [[{rel_note.as_posix()}]]"
                )

    return errors


def has_memory_changes(repo_root: Path) -> bool:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "status", "--porcelain", "--", "memory"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and bool(res.stdout.strip())


def run_stop_hook(repo_root: Path) -> int:
    raw = sys.stdin.read().strip()
    if raw:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            print("{}")
            return 0
        if payload.get("continuationActive"):
            print("{}")
            return 0
        reason = payload.get("terminationReason", "")
        if reason and reason != "NO_TOOL_CALL":
            print("{}")
            return 0

    if not has_memory_changes(repo_root):
        print("{}")
        return 0

    errors = lint_memory(repo_root)
    if not errors:
        print("{}")
        return 0

    bullets = "\n".join(f"- {e}" for e in errors)
    print(
        json.dumps(
            {
                "decision": "continue",
                "reason": f"memory/ lint failed; resolve these issues before stopping:\n{bullets}",
            }
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lint memory/ wikilinks, relative links, and index coverage."
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Path to repository root",
    )
    parser.add_argument(
        "--hook",
        action="store_true",
        help="Run in Antigravity Stop hook JSON stdin/stdout mode",
    )
    args = parser.parse_args()
    repo_root = Path(args.repo_root).resolve()

    if args.hook:
        return run_stop_hook(repo_root)

    errors = lint_memory(repo_root)
    if errors:
        for err in errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        print(f"[FAIL] memory lint found {len(errors)} error(s).", file=sys.stderr)
        return 1

    print("[PASS] memory/ wikilinks, relative links, and index coverage are valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
