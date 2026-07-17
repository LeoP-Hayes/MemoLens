#!/usr/bin/env python3
"""Exercise cache and stable error paths on top of the public Mock workflow."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from verify_quickstart import BOUNDARY, request_json, verify


def request_error(
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    body: bytes | None = None,
    content_type: str = "application/json",
) -> tuple[int, dict[str, Any]]:
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=body,
        method=method,
        headers={"Content-Type": content_type} if body is not None else {},
    )
    try:
        urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"{method} {path} failed before HTTP response: {exc.reason}"
        ) from exc
    raise RuntimeError(f"{method} {path} unexpectedly succeeded")


def assert_error(
    result: tuple[int, dict[str, Any]],
    *,
    status: int,
    code: str,
    retryable: bool,
) -> None:
    actual_status, body = result
    if (
        actual_status != status
        or body.get("code") != code
        or body.get("retryable") is not retryable
    ):
        raise RuntimeError(
            f"unexpected error contract: status={actual_status} body={body}; "
            f"expected status={status} code={code} retryable={retryable}"
        )


def verify_candidate(base_url: str, asset_dir: Path) -> dict[str, Any]:
    first = verify(base_url, asset_dir)
    second = verify(base_url, asset_dir)
    if first["deduplicated_assets"] != 0 or second["deduplicated_assets"] != 3:
        raise RuntimeError(
            "Asset SHA-256 deduplication did not behave deterministically"
        )

    usage = request_json(base_url, "GET", "/api/v1/usage/summary")
    if usage.get("call_count") != 8 or usage.get("cache_hits") != 1:
        raise RuntimeError(
            f"unexpected cache/usage ledger after repeated flow: {usage}"
        )

    assert_error(
        request_error(base_url, "GET", "/api/v1/assets/asset_missing"),
        status=404,
        code="asset_not_found",
        retryable=False,
    )
    assert_error(
        request_error(
            base_url,
            "POST",
            "/api/v1/events/extract",
            {"asset_ids": ["asset_one", "asset_two"]},
        ),
        status=422,
        code="invalid_request",
        retryable=False,
    )
    assert_error(
        request_error(
            base_url,
            "POST",
            "/api/v1/qa",
            {"question": "missing asset", "asset_ids": ["asset_missing"]},
        ),
        status=404,
        code="asset_not_found",
        retryable=False,
    )
    invalid_upload = (
        f"--{BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="file"; filename="invalid.txt"\r\n'
        "Content-Type: text/plain\r\n\r\n"
        "not-an-image\r\n"
        f"--{BOUNDARY}--\r\n"
    ).encode()
    assert_error(
        request_error(
            base_url,
            "POST",
            "/api/v1/assets",
            body=invalid_upload,
            content_type=f"multipart/form-data; boundary={BOUNDARY}",
        ),
        status=415,
        code="unsupported_media_type",
        retryable=False,
    )
    return {
        "status": "passed",
        "flows": 2,
        "asset_deduplications": second["deduplicated_assets"],
        "cache_hits": usage["cache_hits"],
        "usage_calls": usage["call_count"],
        "usage_tokens": usage["input_tokens"] + usage["output_tokens"],
        "stable_error_contracts": 4,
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
        result = verify_candidate(args.base_url, args.asset_dir.resolve())
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"mvp_candidate_status=failed error={exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
