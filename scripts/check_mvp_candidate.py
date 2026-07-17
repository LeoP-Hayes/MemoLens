#!/usr/bin/env python3
"""Audit the source tree before the first MemoLens MVP commit or tag."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MAX_CANDIDATE_BYTES = 5 * 1024 * 1024
TEXT_SUFFIXES = {
    "",
    ".dockerignore",
    ".example",
    ".gitignore",
    ".json",
    ".jsonl",
    ".md",
    ".pbxproj",
    ".plist",
    ".py",
    ".swift",
    ".toml",
    ".txt",
    ".xcscheme",
    ".yaml",
    ".yml",
}
ALLOWED_BINARY_FILES = {
    "docs/reports/assets/day15-home.png",
}
ALLOWED_BINARY_PREFIXES = ("demo_assets/public/",)
SECRET_PATTERNS = {
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "openai_style_key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    "bearer_token": re.compile(r"\bBearer\s+[A-Za-z0-9._-]{20,}\b", re.IGNORECASE),
}


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def _candidate_paths() -> list[Path]:
    result = _git("ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git ls-files failed")
    return sorted(
        ROOT / item
        for item in result.stdout.split("\0")
        if item and (ROOT / item).is_file()
    )


def _is_ignored(relative_path: str) -> bool:
    return _git("check-ignore", "-q", relative_path).returncode == 0


def _is_allowed_binary(relative_path: str) -> bool:
    return relative_path in ALLOWED_BINARY_FILES or relative_path.startswith(
        ALLOWED_BINARY_PREFIXES
    )


def audit(*, require_git_head: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    candidates = _candidate_paths()
    large_files: list[str] = []
    binary_files: list[str] = []
    secret_findings: list[str] = []
    absolute_paths: list[str] = []

    required_ignored = (
        ".env",
        "pictures/makeLatte/磨咖啡粉.png",
        "eval/reviews/private/2026-07-15-day14-v7-full.jsonl",
        "eval/results/real_core_v1_retry1.jsonl",
        "demo_assets/示例图片1.jpg",
    )
    for relative in required_ignored:
        if not _is_ignored(relative):
            errors.append(f"private or local path is not ignored: {relative}")
    if _is_ignored("eval/results/real_core_v1_day14_v7_full.jsonl"):
        errors.append("sanitized latency checkpoint must remain reproducible")

    for path in candidates:
        relative = path.relative_to(ROOT).as_posix()
        size = path.stat().st_size
        if size > MAX_CANDIDATE_BYTES:
            large_files.append(relative)
        if path.suffix.lower() not in TEXT_SUFFIXES:
            binary_files.append(relative)
            if not _is_allowed_binary(relative):
                errors.append(f"unclassified binary candidate: {relative}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"non-UTF8 text candidate: {relative}")
            continue
        personal_absolute_root = "/" + "Users/" + "joshualiu"
        if personal_absolute_root in text:
            absolute_paths.append(relative)
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                secret_findings.append(f"{relative}:{name}")
        if relative == ".env.example":
            key_lines = [
                line
                for line in text.splitlines()
                if line.startswith("MEMOLENS_MODEL_API_KEY=")
            ]
            if key_lines != ["MEMOLENS_MODEL_API_KEY="]:
                errors.append(
                    ".env.example must contain exactly one empty model API key"
                )

    if large_files:
        errors.extend(f"candidate file exceeds 5 MiB: {path}" for path in large_files)
    if secret_findings:
        errors.extend(f"possible secret: {finding}" for finding in secret_findings)
    if absolute_paths:
        errors.extend(f"personal absolute path: {path}" for path in absolute_paths)

    required_candidates = (
        "README.md",
        "docker-compose.mock.yml",
        "eval/results/day19_core_v1.jsonl",
        "docs/privacy-and-data.md",
        "docs/releases/v0.1.0-mvp-checklist.md",
    )
    relative_candidates = {path.relative_to(ROOT).as_posix() for path in candidates}
    for relative in required_candidates:
        if relative not in relative_candidates:
            errors.append(f"required candidate file missing or ignored: {relative}")

    revision = _git("rev-parse", "--verify", "HEAD")
    has_git_head = revision.returncode == 0
    if require_git_head and not has_git_head:
        errors.append("Git HEAD is required before creating v0.1.0-mvp tag")

    return {
        "status": "passed" if not errors else "failed",
        "candidate_file_count": len(candidates),
        "candidate_bytes": sum(path.stat().st_size for path in candidates),
        "binary_candidate_count": len(binary_files),
        "large_candidate_files": large_files,
        "possible_secret_findings": secret_findings,
        "personal_absolute_path_findings": absolute_paths,
        "private_boundaries_checked": len(required_ignored),
        "git_head": revision.stdout.strip() if has_git_head else None,
        "tag_gate": "ready"
        if has_git_head and not errors
        else "initial_commit_review_pending",
        "errors": errors,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-git-head", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = audit(require_git_head=args.require_git_head)
    except (OSError, RuntimeError) as exc:
        print(f"mvp_source_audit=failed error={exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
