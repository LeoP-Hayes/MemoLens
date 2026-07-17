#!/usr/bin/env python3
"""Verify the public MemoLens Mock workflow through its HTTP API."""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BOUNDARY = "MemoLensDay20Boundary"


def request_json(
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    body: bytes | None = None,
    content_type: str = "application/json",
) -> Any:
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=body,
        method=method,
        headers={"Content-Type": content_type} if body is not None else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"{method} {path} failed: HTTP {exc.code}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"{method} {path} failed: {exc.reason}") from exc


def build_multipart(image_path: Path) -> tuple[bytes, str]:
    media_type = mimetypes.guess_type(image_path.name)[0] or "application/octet-stream"
    chunks = [
        f"--{BOUNDARY}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{image_path.name}"\r\n'.encode(),
        f"Content-Type: {media_type}\r\n\r\n".encode(),
        image_path.read_bytes(),
        f"\r\n--{BOUNDARY}--\r\n".encode(),
    ]
    return b"".join(chunks), f"multipart/form-data; boundary={BOUNDARY}"


def verify(base_url: str, asset_dir: Path) -> dict[str, Any]:
    health = request_json(base_url, "GET", "/health")
    if health.get("status") != "ok":
        raise RuntimeError(f"unexpected health payload: {health}")

    providers = request_json(base_url, "GET", "/api/v1/providers")
    if len(providers) != 1 or providers[0].get("name") != "mock":
        raise RuntimeError("Quick Start must run with the isolated mock provider")
    if providers[0].get("base_url"):
        raise RuntimeError("Mock Quick Start must not expose a provider base URL")

    asset_paths = sorted(asset_dir.glob("*.jpg"))[:3]
    if len(asset_paths) != 3:
        raise RuntimeError(f"expected at least 3 public JPEG assets under {asset_dir}")
    asset_ids: list[str] = []
    deduplicated = 0
    for image_path in asset_paths:
        body, content_type = build_multipart(image_path)
        result = request_json(
            base_url,
            "POST",
            "/api/v1/assets",
            body=body,
            content_type=content_type,
        )
        asset_ids.append(result["id"])
        deduplicated += int(result.get("deduplicated", False))

    qa = request_json(
        base_url,
        "POST",
        "/api/v1/qa",
        {"question": "这些合成卡片属于哪次流程验证？", "asset_ids": asset_ids[:2]},
    )
    if qa.get("provider") != "mock" or set(asset_ids[:2]) != {
        citation["asset_id"] for citation in qa.get("citations", [])
    }:
        raise RuntimeError("Mock QA did not preserve asset citations")

    extraction = request_json(
        base_url,
        "POST",
        "/api/v1/events/extract",
        {"asset_ids": asset_ids},
    )
    event_ids = [event["id"] for event in extraction.get("events", [])]
    if not event_ids or extraction.get("provider") != "mock":
        raise RuntimeError("Mock event extraction did not create an event")

    timeline = request_json(
        base_url,
        "POST",
        "/api/v1/events/timeline",
        {"event_ids": event_ids},
    )
    diary = request_json(
        base_url,
        "POST",
        "/api/v1/diaries/generate",
        {
            "event_ids": event_ids,
            "style": "natural",
            "user_input": "Day 20 公开合成素材验证。",
        },
    )
    index = request_json(base_url, "POST", "/api/v1/memory/index/rebuild")
    search = request_json(
        base_url,
        "POST",
        "/api/v1/memory/search",
        {"query": "多张素材", "top_k": 3, "use_vector": False},
    )
    memory_answer = request_json(
        base_url,
        "POST",
        "/api/v1/memory/answer",
        {"question": "这次记录做了什么？", "top_k": 3},
    )
    provider_test = request_json(base_url, "POST", "/api/v1/providers/test")
    usage = request_json(base_url, "GET", "/api/v1/usage/summary")

    if timeline.get("input_event_count") != len(event_ids):
        raise RuntimeError("Timeline input count does not match extracted events")
    if not diary.get("diary", {}).get("paragraphs"):
        raise RuntimeError("Diary generation did not preserve evidence paragraphs")
    if index.get("indexed_document_count", 0) < len(event_ids):
        raise RuntimeError("Memory index did not include the extracted events")
    if not search.get("results"):
        raise RuntimeError("Keyword memory search returned no result")
    if not memory_answer.get("citations"):
        raise RuntimeError("Memory answer returned no grounded citation")
    if not provider_test.get("ok"):
        raise RuntimeError("Mock provider healthcheck failed")
    if usage.get("call_count", 0) < 4:
        raise RuntimeError("Usage ledger did not record all Mock generation stages")
    total_tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
    if total_tokens != 0:
        raise RuntimeError("Mock Quick Start must not report real model tokens")

    return {
        "status": "passed",
        "provider": providers[0]["name"],
        "model": providers[0]["model"],
        "uploaded_assets": len(asset_ids),
        "deduplicated_assets": deduplicated,
        "extracted_events": len(event_ids),
        "timeline_events": timeline["output_event_count"],
        "diary_paragraphs": len(diary["diary"]["paragraphs"]),
        "indexed_documents": index["indexed_document_count"],
        "search_results": len(search["results"]),
        "memory_citations": len(memory_answer["citations"]),
        "usage_calls": usage["call_count"],
        "usage_tokens": total_tokens,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--asset-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "demo_assets" / "public",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = verify(args.base_url, args.asset_dir.resolve())
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"quickstart_status=failed error={exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
