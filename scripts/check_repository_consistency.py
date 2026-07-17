#!/usr/bin/env python3
"""Audit tracked documentation, API navigation, and public settings consistency."""

from __future__ import annotations

import ast
import json
import re
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
DOCS_INDEX = ROOT / "docs" / "README.md"
CODEBASE_GUIDE = ROOT / "docs" / "development" / "codebase-guide.md"
PLAN = ROOT / "项目具体执行规划.md"
LINK_PATTERN = re.compile(r"!?(?:\[[^\]]*\])\(([^)]+)\)")
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
NAVIGATED_DIRECTORIES = {
    "architecture",
    "development",
    "features",
    "governance",
    "interview",
    "quality",
    "releases",
    "reports",
}
REQUIRED_ENV_KEYS = {
    "MEMOLENS_ENVIRONMENT",
    "MEMOLENS_PROVIDER",
    "MEMOLENS_MODEL_ID",
    "MEMOLENS_MODEL_BASE_URL",
    "MEMOLENS_MODEL_API_KEY",
    "MEMOLENS_MODEL_TIMEOUT_SECONDS",
    "MEMOLENS_MODEL_MAX_OUTPUT_TOKENS",
    "MEMOLENS_MODEL_INPUT_COST_PER_MILLION_USD",
    "MEMOLENS_MODEL_OUTPUT_COST_PER_MILLION_USD",
    "MEMOLENS_PROMPT_VERSION",
    "MEMOLENS_EVENT_EXTRACTION_PROMPT_VERSION",
    "MEMOLENS_SEARCH_EMBEDDING_DIMENSIONS",
    "MEMOLENS_SEARCH_VECTOR_BACKEND",
    "MEMOLENS_SEARCH_RRF_K",
    "MEMOLENS_APP_TIMEZONE",
    "MEMOLENS_MAX_UPLOAD_BYTES",
    "MEMOLENS_MAX_IMAGE_PIXELS",
    "MEMOLENS_IMAGE_MAX_EDGE",
}


def _candidate_markdown_files() -> list[Path]:
    result = subprocess.run(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "*.md",
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        return sorted(ROOT.rglob("*.md"))
    return sorted(ROOT / path.decode() for path in result.stdout.split(b"\0") if path)


def _local_link_errors(path: Path) -> list[str]:
    errors: list[str] = []
    content = path.read_text(encoding="utf-8")
    for raw_target in LINK_PATTERN.findall(content):
        target = raw_target.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        target = unquote(target.split("#", maxsplit=1)[0])
        if not target:
            continue
        resolved = (path.parent / target).resolve()
        try:
            resolved.relative_to(ROOT)
        except ValueError:
            errors.append(
                f"local link escapes repository in {path.relative_to(ROOT)}: {raw_target}"
            )
            continue
        if not resolved.exists():
            errors.append(
                f"broken local link in {path.relative_to(ROOT)}: {raw_target}"
            )
    return errors


def _api_routes() -> list[str]:
    tree = ast.parse((ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8"))
    routes: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr not in HTTP_METHODS or not node.args:
            continue
        if not isinstance(node.func.value, ast.Name) or node.func.value.id != "app":
            continue
        path = node.args[0]
        if isinstance(path, ast.Constant) and isinstance(path.value, str):
            routes.add(f"{node.func.attr.upper()} {path.value}")
    return sorted(routes)


def _env_values() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", maxsplit=1)
        values[key] = value
    return values


def audit() -> dict[str, Any]:
    errors: list[str] = []
    markdown_files = _candidate_markdown_files()
    for path in markdown_files:
        errors.extend(_local_link_errors(path))

    docs_index = DOCS_INDEX.read_text(encoding="utf-8") if DOCS_INDEX.is_file() else ""
    documented_files: list[str] = []
    for path in markdown_files:
        try:
            relative = path.relative_to(ROOT / "docs")
        except ValueError:
            continue
        if len(relative.parts) != 2 or relative.parts[0] not in NAVIGATED_DIRECTORIES:
            continue
        relative_text = relative.as_posix()
        documented_files.append(relative_text)
        if f"]({relative_text})" not in docs_index:
            errors.append(f"docs/README.md misses tracked document: {relative_text}")

    guide = (
        CODEBASE_GUIDE.read_text(encoding="utf-8") if CODEBASE_GUIDE.is_file() else ""
    )
    routes = _api_routes()
    missing_routes = [route for route in routes if f"`{route}`" not in guide]
    errors.extend(
        f"codebase guide misses API route: {route}" for route in missing_routes
    )

    env_values = _env_values()
    missing_env_keys = sorted(REQUIRED_ENV_KEYS - env_values.keys())
    errors.extend(
        f".env.example misses public setting: {key}" for key in missing_env_keys
    )
    if env_values.get("MEMOLENS_MODEL_API_KEY"):
        errors.append(".env.example must keep MEMOLENS_MODEL_API_KEY empty")

    plan = PLAN.read_text(encoding="utf-8") if PLAN.is_file() else ""
    if "| 第 4 周 | 评测、复核与开源发布 | `[x]` |" not in plan:
        errors.append("project plan does not mark Week 4 complete")
    for marker in ("v0.1.0", "post-release", "不新增产品功能"):
        if marker not in guide:
            errors.append(f"codebase guide misses maintenance boundary: {marker}")

    return {
        "status": "passed" if not errors else "failed",
        "candidate_markdown_count": len(markdown_files),
        "navigated_document_count": len(documented_files),
        "api_route_count": len(routes),
        "documented_api_route_count": len(routes) - len(missing_routes),
        "required_env_key_count": len(REQUIRED_ENV_KEYS),
        "missing_env_keys": missing_env_keys,
        "errors": errors,
    }


def main() -> int:
    result = audit()
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
