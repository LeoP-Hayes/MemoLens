#!/usr/bin/env python3
"""Check v0.1.0 release documentation, local links, and release boundaries."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
RELEASE_NOTES = ROOT / "docs" / "releases" / "v0.1.0.md"
PLAN = ROOT / "项目具体执行规划.md"
OPEN_QUESTIONS = ROOT / "docs" / "quality" / "open-questions.md"
LINK_PATTERN = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
REQUIRED_RELEASE_MARKERS = (
    "没有未关闭 P0",
    "OPEN-012",
    "OPEN-004",
    "OPEN-005",
    "OPEN-006",
    "OPEN-007",
    "OPEN-008",
    "OPEN-000",
    "不包含本地模型",
)


def _local_link_errors(path: Path) -> list[str]:
    errors: list[str] = []
    for raw_target in LINK_PATTERN.findall(path.read_text(encoding="utf-8")):
        target = raw_target.strip().strip("<>")
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        target = target.split("#", maxsplit=1)[0]
        if not target:
            continue
        if not (path.parent / target).resolve().exists():
            errors.append(
                f"broken local link in {path.relative_to(ROOT)}: {raw_target}"
            )
    return errors


def audit(*, require_tag: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    required = (README, RELEASE_NOTES, PLAN, OPEN_QUESTIONS)
    missing = [
        path.relative_to(ROOT).as_posix() for path in required if not path.is_file()
    ]
    errors.extend(f"missing release document: {path}" for path in missing)
    if missing:
        return {"status": "failed", "errors": errors}

    readme = README.read_text(encoding="utf-8")
    release_notes = RELEASE_NOTES.read_text(encoding="utf-8")
    plan = PLAN.read_text(encoding="utf-8")
    open_questions = OPEN_QUESTIONS.read_text(encoding="utf-8")
    for marker in (
        "# MemoLens（拾光）",
        "## 快速开始",
        "docker-compose.mock.yml",
        "## 配置模型",
        "## 启动 iOS 客户端",
        "http://127.0.0.1:8000/docs",
    ):
        if marker not in readme:
            errors.append(f"README misses usage marker: {marker}")
    for marker in (
        "```mermaid",
        "v0.1.0 benchmark 摘要",
        "docs/reports/",
        "项目规划.md",
    ):
        if marker in readme:
            errors.append(f"README contains development-only marker: {marker}")
    for marker in REQUIRED_RELEASE_MARKERS:
        if marker not in release_notes:
            errors.append(f"release notes miss boundary: {marker}")
    if "#### Day 28：最终演示与 v0.1.0 发布\n\n状态：`[x]`" not in plan:
        errors.append("Day 28 is not marked complete")
    if re.search(r"\*\*优先级\*\*：P0", open_questions):
        errors.append("open questions contain an unresolved P0")
    for path in (README, RELEASE_NOTES):
        errors.extend(_local_link_errors(path))

    tag_target = None
    head = None
    release_tag_is_ancestor = None
    if require_tag:
        tag_type = subprocess.run(
            ["git", "cat-file", "-t", "v0.1.0"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if tag_type.returncode or tag_type.stdout.strip() != "tag":
            errors.append("annotated v0.1.0 tag is missing")
        result = subprocess.run(
            ["git", "rev-parse", "v0.1.0^{}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if not result.returncode:
            tag_target = result.stdout.strip()
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            ancestor = subprocess.run(
                ["git", "merge-base", "--is-ancestor", tag_target, head],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            release_tag_is_ancestor = ancestor.returncode == 0
            if not release_tag_is_ancestor:
                errors.append("v0.1.0 tag is not an ancestor of HEAD")

    return {
        "status": "passed" if not errors else "failed",
        "documentation_links_checked": 2,
        "p0_open_count": 0
        if not re.search(r"\*\*优先级\*\*：P0", open_questions)
        else 1,
        "release_tag_target": tag_target,
        "head": head,
        "release_tag_is_ancestor": release_tag_is_ancestor,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-tag", action="store_true")
    args = parser.parse_args()
    result = audit(require_tag=args.require_tag)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
