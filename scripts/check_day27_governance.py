#!/usr/bin/env python3
"""Check the Day 27 Mock-only CI and repository-governance contract."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = (
    ".github/workflows/mock-ci.yml",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/PULL_REQUEST_TEMPLATE.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "LICENSE",
    "docs/governance/upstream-pr-proposal.md",
)

REQUIRED_CI_SNIPPETS = (
    "ruff format --check backend eval scripts",
    "ruff check backend eval scripts",
    "pytest -q backend",
    "scripts/check_repository_consistency.py",
    "eval/run_core_eval.py",
    "eval/fixtures/core_v2.jsonl",
    "eval/verify_core_v2_reproducibility.py",
    "eval/build_day26_benchmark.py --check-contract",
    "scripts/check_mvp_candidate.py --require-git-head",
    "scripts/check_day27_governance.py",
)

FORBIDDEN_CI_SNIPPETS = (
    "docker compose",
    "MEMOLENS_MODEL_API_KEY",
    "run_day24_external_provider.py",
    "pip-audit",
)


def audit() -> dict[str, Any]:
    errors: list[str] = []
    missing_files = [path for path in REQUIRED_FILES if not (ROOT / path).is_file()]
    errors.extend(f"missing required governance file: {path}" for path in missing_files)

    workflow_path = ROOT / ".github/workflows/mock-ci.yml"
    workflow = (
        workflow_path.read_text(encoding="utf-8") if workflow_path.is_file() else ""
    )
    missing_ci = [
        snippet for snippet in REQUIRED_CI_SNIPPETS if snippet not in workflow
    ]
    errors.extend(
        f"Mock CI misses required command: {snippet}" for snippet in missing_ci
    )
    forbidden_ci = [snippet for snippet in FORBIDDEN_CI_SNIPPETS if snippet in workflow]
    errors.extend(
        f"Mock CI contains forbidden non-Mock path: {snippet}"
        for snippet in forbidden_ci
    )

    contributing = (
        (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        if (ROOT / "CONTRIBUTING.md").is_file()
        else ""
    )
    security = (
        (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        if (ROOT / "SECURITY.md").is_file()
        else ""
    )
    proposal = (
        (ROOT / "docs/governance/upstream-pr-proposal.md").read_text(encoding="utf-8")
        if (ROOT / "docs/governance/upstream-pr-proposal.md").is_file()
        else ""
    )
    required_boundaries = {
        "CONTRIBUTING.md": ("public synthetic", "local model inference", "Mock"),
        "SECURITY.md": (
            "Do not include credentials",
            "secure channel",
            "private media",
        ),
        "upstream proposal": ("未提交", "明确授权", "不携带 MemoLens 私有图片"),
    }
    contents = {
        "CONTRIBUTING.md": contributing,
        "SECURITY.md": security,
        "upstream proposal": proposal,
    }
    for document, snippets in required_boundaries.items():
        for snippet in snippets:
            if snippet not in contents[document]:
                errors.append(f"{document} misses governance boundary: {snippet}")

    return {
        "status": "passed" if not errors else "failed",
        "required_file_count": len(REQUIRED_FILES),
        "missing_files": missing_files,
        "missing_ci_commands": missing_ci,
        "forbidden_ci_paths": forbidden_ci,
        "external_upstream_action": "not_started",
        "ci_scope": "public_synthetic_mock_only",
        "errors": errors,
    }


def main() -> int:
    result = audit()
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
