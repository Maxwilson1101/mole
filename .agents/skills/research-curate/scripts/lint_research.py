#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Deterministic linter for Mole's two-layer research/{runs,memory} layout."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

VALID_KINDS = {"docker_testbed", "tlc", "lean4", "foundry"}
REQUIRED_FRONTMATTER_KEYS = {"id", "kind", "date", "tags"}
FORBIDDEN_FRONTMATTER_KEYS = {"status", "signal"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WIKILINK_RE = re.compile(r"\[\[([^\[\]]+)\]\]")
MDLINK_RE = re.compile(r"(?<!\!)\[[^\]]+\]\(([^)]+)\)")


def strip_code(text: str) -> str:
    """Remove fenced code blocks and inline code spans before scanning links."""
    no_fenced = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    return re.sub(r"`[^`\n]+`", "", no_fenced)


def parse_frontmatter(path: Path) -> tuple[dict[str, object] | None, list[str]]:
    """Parse minimal YAML frontmatter (flat keys + inline/block list for tags)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None, [f"{path}: missing leading YAML frontmatter ('---')"]

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, [f"{path}: unterminated YAML frontmatter"]

    data: dict[str, object] = {}
    errors: list[str] = []
    fm_lines = lines[1:end_idx]
    i = 0
    while i < len(fm_lines):
        raw = fm_lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in raw:
            errors.append(f"{path}: malformed frontmatter line {i + 2}: {raw!r}")
            i += 1
            continue
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val == "":
            items: list[str] = []
            j = i + 1
            while j < len(fm_lines) and re.match(r"^\s*-\s+", fm_lines[j]):
                items.append(re.sub(r"^\s*-\s+", "", fm_lines[j]).strip().strip("\"'"))
                j += 1
            data[key] = items
            i = j
            continue
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            items = (
                [x.strip().strip("\"'") for x in inner.split(",") if x.strip()]
                if inner
                else []
            )
            data[key] = items
        else:
            data[key] = val.strip("\"'")
        i += 1

    return data, errors


def resolve_wikilink(
    research_dir: Path, raw_target: str
) -> tuple[Path | None, str | None]:
    """Resolve path-anchored [[wikilinks]] relative to research/."""
    target = raw_target.split("|", 1)[0].split("#", 1)[0].strip()
    if not target:
        return None, "empty wikilink target"

    if target.startswith("runs/"):
        rest = target[len("runs/") :]
        if rest in {"index", "index.md"}:
            return research_dir / "runs" / "index.md", None
        if rest.count("/") == 1 and rest.endswith(("/README", "/README.md")):
            run_id = rest.split("/", 1)[0]
            return research_dir / "runs" / run_id / "README.md", None
        if "/" not in rest:
            return research_dir / "runs" / rest / "README.md", None
        return (
            None,
            f"unsupported runs wikilink format '{target}' (use [[runs/<run_id>]])",
        )

    if target.startswith("memory/"):
        rest = target[len("memory/") :]
        if not rest:
            return None, f"incomplete memory wikilink '{target}'"
        candidate = (
            research_dir / "memory" / (rest if rest.endswith(".md") else f"{rest}.md")
        )
        return candidate, None

    return None, (
        f"wikilink '[[{raw_target}]]' must be path-anchored with 'runs/' or 'memory/'"
    )


def lint_research(repo_root: Path) -> list[str]:
    errors: list[str] = []
    research_dir = repo_root / "research"
    runs_dir = research_dir / "runs"
    memory_dir = research_dir / "memory"

    if (research_dir / "draft").exists():
        errors.append(
            "Legacy directory research/draft/ should not exist under the two-layer layout"
        )

    runs_index = runs_dir / "index.md"
    memory_index = memory_dir / "index.md"
    if not runs_index.is_file():
        errors.append("Missing required research/runs/index.md")
    if not memory_index.is_file():
        errors.append("Missing required research/memory/index.md")

    # 1. Validate every run directory
    run_dirs = (
        sorted(
            p for p in runs_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
        )
        if runs_dir.is_dir()
        else []
    )

    runs_index_links: set[str] = set()
    if runs_index.is_file():
        for m in WIKILINK_RE.finditer(
            strip_code(runs_index.read_text(encoding="utf-8"))
        ):
            t = m.group(1).split("|", 1)[0].split("#", 1)[0].strip()
            if t.startswith("runs/"):
                run_name = t[len("runs/") :].split("/", 1)[0]
                runs_index_links.add(run_name)

    for run_dir in run_dirs:
        run_id = run_dir.name
        if (run_dir / "meta.json").exists():
            errors.append(
                f"{run_dir.relative_to(repo_root)}: legacy meta.json must be removed"
            )
        if (run_dir / "summary.md").exists():
            errors.append(
                f"{run_dir.relative_to(repo_root)}: legacy summary.md must be renamed to README.md"
            )
        if (run_dir / "work").exists():
            errors.append(
                f"{run_dir.relative_to(repo_root)}: ephemeral work/ directory must not live inside run dir"
            )

        makefile_path = run_dir / "Makefile"
        if makefile_path.is_file() and shutil.which("make"):
            mk_res = subprocess.run(
                ["make", "-n", "-C", str(run_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            if mk_res.returncode != 0:
                detail = (mk_res.stderr or mk_res.stdout).strip().splitlines()[:2]
                errors.append(
                    f"{makefile_path.relative_to(repo_root)}: make -n failed ({'; '.join(detail)})"
                )

        artifacts_dir = run_dir / "artifacts"
        if not artifacts_dir.is_dir():
            errors.append(
                f"{run_dir.relative_to(repo_root)}: missing artifacts/ directory"
            )

        readme_path = run_dir / "README.md"
        if not readme_path.is_file():
            errors.append(f"{run_dir.relative_to(repo_root)}: missing README.md")
        else:
            fm, fm_errors = parse_frontmatter(readme_path)
            errors.extend(fm_errors)
            if fm is not None:
                keys = set(fm.keys())
                missing = sorted(REQUIRED_FRONTMATTER_KEYS - keys)
                if missing:
                    errors.append(
                        f"{readme_path.relative_to(repo_root)}: missing frontmatter keys {missing}"
                    )
                forbidden = sorted(FORBIDDEN_FRONTMATTER_KEYS & keys)
                if forbidden:
                    errors.append(
                        f"{readme_path.relative_to(repo_root)}: forbidden self-rating keys {forbidden}"
                    )
                if fm.get("id") != run_id:
                    errors.append(
                        f"{readme_path.relative_to(repo_root)}: frontmatter id {fm.get('id')!r} != dir '{run_id}'"
                    )
                kind = fm.get("kind")
                if kind not in VALID_KINDS:
                    errors.append(
                        f"{readme_path.relative_to(repo_root)}: invalid kind {kind!r} (expected one of {sorted(VALID_KINDS)})"
                    )
                date_val = str(fm.get("date", ""))
                if not DATE_RE.match(date_val):
                    errors.append(
                        f"{readme_path.relative_to(repo_root)}: invalid date {date_val!r} (expected YYYY-MM-DD)"
                    )
                tags = fm.get("tags")
                if not isinstance(tags, list) or len(tags) == 0:
                    errors.append(
                        f"{readme_path.relative_to(repo_root)}: frontmatter 'tags' must be a non-empty list"
                    )
                if (
                    kind == "docker_testbed"
                    and not (artifacts_dir / "runtime.json").is_file()
                ):
                    errors.append(
                        f"{run_dir.relative_to(repo_root)}: docker_testbed run missing artifacts/runtime.json"
                    )
                if (
                    kind in {"tlc", "lean4", "foundry"}
                    and not (artifacts_dir / "witness.json").is_file()
                ):
                    errors.append(
                        f"{run_dir.relative_to(repo_root)}: {kind} run missing artifacts/witness.json"
                    )

        if run_id not in runs_index_links:
            errors.append(
                f"Unindexed run '{run_id}': add [[runs/{run_id}]] to research/runs/index.md"
            )

    # 2. Validate memory/index.md covers all topic notes under protocol/ and engineering/
    memory_index_links: set[str] = set()
    if memory_index.is_file():
        for m in WIKILINK_RE.finditer(
            strip_code(memory_index.read_text(encoding="utf-8"))
        ):
            t = m.group(1).split("|", 1)[0].split("#", 1)[0].strip()
            if t.startswith("memory/"):
                memory_index_links.add(t.removesuffix(".md"))

    for subdir_name in ("protocol", "engineering"):
        subdir = memory_dir / subdir_name
        if not subdir.is_dir():
            continue
        for note in sorted(subdir.glob("*.md")):
            slug = f"memory/{subdir_name}/{note.stem}"
            if slug not in memory_index_links:
                errors.append(
                    f"Unindexed memory note '{note.relative_to(repo_root)}': add [[{slug}]] to research/memory/index.md"
                )

    # 3. Validate all wikilinks and relative markdown links in research/**/*.md
    for md_file in sorted(research_dir.rglob("*.md")):
        cleaned = strip_code(md_file.read_text(encoding="utf-8"))
        rel_md = md_file.relative_to(repo_root)

        for m in WIKILINK_RE.finditer(cleaned):
            raw_target = m.group(1).strip()
            resolved, err = resolve_wikilink(research_dir, raw_target)
            if err:
                errors.append(f"{rel_md}: {err}")
            elif resolved is not None and not resolved.is_file():
                errors.append(
                    f"{rel_md}: broken wikilink '[[{raw_target}]]' (expected {resolved.relative_to(repo_root)})"
                )

        for m in MDLINK_RE.finditer(cleaned):
            href = m.group(1).strip()
            if not href or href.startswith(("#", "http://", "https://", "mailto:")):
                continue
            path_part = href.split("#", 1)[0]
            if not path_part:
                continue
            target = (md_file.parent / path_part).resolve()
            # Allow gitignored logs/ directory pointer even when logs are cleaned locally
            if path_part.rstrip("/").endswith("artifacts/logs"):
                continue
            if not target.exists():
                errors.append(f"{rel_md}: broken markdown link '{href}'")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate Mole research/ structure and wikilinks."
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[4]),
        help="Path to Mole repository root",
    )
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    errors = lint_research(repo_root)
    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        print(
            f"[REJECTED] research lint failed with {len(errors)} error(s).",
            file=sys.stderr,
        )
        return 1

    print(
        "[PASS] research/ layout, frontmatter, index coverage, and wikilinks are clean."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
