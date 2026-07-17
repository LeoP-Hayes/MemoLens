#!/usr/bin/env python3
"""Audit the Day 20 public demo boundary without reading unknown media pixels."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT / "demo_assets" / "public"
EXPECTED_DOCS = (
    ROOT / "README.md",
    ROOT / "docs" / "architecture" / "system-architecture.md",
    ROOT / "docs" / "privacy-and-data.md",
    ROOT / "docs" / "demo" / "recording-script.md",
)


def _is_ignored(path: Path) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", str(path.relative_to(ROOT))],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    return result.returncode == 0


def audit() -> list[str]:
    errors: list[str] = []
    manifest_path = PUBLIC_DIR / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"invalid public manifest: {exc}"]

    assets = manifest.get("assets", [])
    if len(assets) != 8:
        errors.append(f"manifest must contain 8 generated assets, got {len(assets)}")
    declared_files = {item.get("filename") for item in assets}
    actual_files = {path.name for path in PUBLIC_DIR.glob("*.jpg")}
    if declared_files != actual_files:
        errors.append("manifest filenames do not match public JPEG files")

    for item in assets:
        path = PUBLIC_DIR / str(item.get("filename"))
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item.get("sha256"):
            errors.append(f"sha256 mismatch: {path.name}")
        if (
            item.get("synthetic") is not True
            or item.get("contains_private_data") is not False
        ):
            errors.append(f"privacy declaration mismatch: {path.name}")
        with Image.open(path) as image:
            if image.format != "JPEG" or image.size != (1280, 800):
                errors.append(f"unexpected image contract: {path.name}")
            exif = image.getexif()
            if not exif.get(36867):
                errors.append(f"missing DateTimeOriginal: {path.name}")
            if exif.get_ifd(34853):
                errors.append(f"GPS metadata must be empty: {path.name}")

    if _is_ignored(PUBLIC_DIR / "01-arrival.jpg"):
        errors.append("generated public assets must not be ignored")
    unknown_root_assets = [
        path
        for path in (ROOT / "demo_assets").iterdir()
        if path.is_file() and path.name != "README.md"
    ]
    for path in unknown_root_assets:
        if not _is_ignored(path):
            errors.append(f"unclassified root demo asset must be ignored: {path.name}")
    if not _is_ignored(ROOT / ".env"):
        errors.append(".env must be ignored")

    overlay = (ROOT / "docker-compose.mock.yml").read_text(encoding="utf-8")
    required_overlay_lines = (
        "PIP_INDEX_URL: ${MEMOLENS_QUICKSTART_PIP_INDEX_URL:-https://pypi.org/simple}",
        "MEMOLENS_PROVIDER: mock",
        "MEMOLENS_MODEL_ID: mock-minicpm-v",
        "MEMOLENS_MODEL_BASE_URL: http://127.0.0.1:1/v1",
        'MEMOLENS_MODEL_API_KEY: ""',
    )
    for line in required_overlay_lines:
        if line not in overlay:
            errors.append(f"mock compose overlay missing: {line}")
    for path in EXPECTED_DOCS:
        if not path.is_file():
            errors.append(f"required Day 20 document missing: {path.relative_to(ROOT)}")
    return errors


def main() -> int:
    errors = audit()
    if errors:
        for error in errors:
            print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("day20_public_release=passed assets=8 unknown_media_pixels_read=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
