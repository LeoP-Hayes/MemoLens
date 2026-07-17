#!/usr/bin/env python3
"""Verify that the frozen public core_v2 contract is stable across two isolated runs."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from run_core_eval import CORE_V2_FIXTURE_PATH, evaluate, load_fixtures


def stable_snapshot(
    records: list[dict[str, Any]], summary: dict[str, Any]
) -> dict[str, Any]:
    """Exclude host-dependent timing while retaining all contract outcomes and usage."""
    normalized_records = []
    for record in records:
        normalized_usage = {
            key: value
            for key, value in record["usage"].items()
            if key != "average_latency_ms"
        }
        normalized_records.append(
            {
                **{
                    key: value
                    for key, value in record.items()
                    if key not in {"latency_ms", "usage"}
                },
                "usage": normalized_usage,
            }
        )
    normalized_summary = {
        key: value for key, value in summary.items() if key != "latency_ms"
    }
    return {"records": normalized_records, "summary": normalized_summary}


def snapshot_sha256(snapshot: dict[str, Any]) -> str:
    encoded = json.dumps(
        snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def main() -> int:
    fixtures = load_fixtures(CORE_V2_FIXTURE_PATH)
    first_records, first_summary = evaluate(fixtures)
    second_records, second_summary = evaluate(fixtures)
    first = stable_snapshot(first_records, first_summary)
    second = stable_snapshot(second_records, second_summary)
    if first != second:
        raise SystemExit(
            "core_v2 reproducibility check failed: non-latency contract output changed"
        )
    print(
        json.dumps(
            {
                "fixture_count": len(fixtures),
                "privacy": "synthetic_public_only",
                "stable_snapshot_sha256": snapshot_sha256(first),
                "status": "passed",
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
