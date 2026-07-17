#!/usr/bin/env python3
"""Observe frozen core_v2 Mock regressions without making deployment claims."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "eval"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from run_core_eval import (  # noqa: E402
    CORE_V2_FIXTURE_PATH,
    CORE_V2_FREEZE_PATH,
    evaluate,
    file_sha256,
    load_fixtures,
)
from verify_core_v2_reproducibility import (  # noqa: E402
    snapshot_sha256,
    stable_snapshot,
)


OBSERVATION_SCHEMA_VERSION = "memolens_day25_mock_observation_v1"


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, round((len(ordered) - 1) * fraction))]


def git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, text=True
    ).strip()


def observe_once(fixtures: list[dict[str, Any]], run_index: int) -> dict[str, Any]:
    started = time.perf_counter()
    records, summary = evaluate(fixtures)
    wall_clock_ms = round((time.perf_counter() - started) * 1000, 3)
    snapshot = stable_snapshot(records, summary)
    return {
        "record_type": "observation",
        "run_index": run_index,
        "stable_snapshot_sha256": snapshot_sha256(snapshot),
        "wall_clock_ms": wall_clock_ms,
        "fixture_count": summary["fixture_count"],
        "automated_case_count": summary["automated_case_count"],
        "passed": summary["passed"],
        "failed": summary["failed"],
        "manual_review_required": summary["manual_review_required"],
        "isolated_case_contract_latency_ms": summary["latency_ms"],
        "model_usage": summary["model_usage"],
        "failed_fixture_ids_by_error_category": summary[
            "failed_fixture_ids_by_error_category"
        ],
    }


def summarize_observations(observations: list[dict[str, Any]]) -> dict[str, Any]:
    hashes = {item["stable_snapshot_sha256"] for item in observations}
    wall_clock = [item["wall_clock_ms"] for item in observations]
    run_p50 = [
        item["isolated_case_contract_latency_ms"]["p50"] for item in observations
    ]
    run_p95 = [
        item["isolated_case_contract_latency_ms"]["p95"] for item in observations
    ]
    failure_categories = {
        category
        for item in observations
        for category, fixture_ids in item[
            "failed_fixture_ids_by_error_category"
        ].items()
        if fixture_ids
    }
    all_contracts_passed = all(item["failed"] == 0 for item in observations)
    stable = len(hashes) == 1
    return {
        "record_type": "summary",
        "run_count": len(observations),
        "fixture_count": observations[0]["fixture_count"] if observations else 0,
        "stable_snapshot_sha256": next(iter(hashes)) if stable and hashes else None,
        "stable_snapshot_match": stable,
        "all_contracts_passed": all_contracts_passed,
        "failure_error_categories": sorted(failure_categories),
        "wall_clock_ms": {
            "p50": round(median(wall_clock), 3) if wall_clock else None,
            "p95": round(percentile(wall_clock, 0.95) or 0, 3) if wall_clock else None,
        },
        "isolated_case_contract_latency_ms": {
            "median_run_p50": round(median(run_p50), 3) if run_p50 else None,
            "max_run_p95": round(max(run_p95), 3) if run_p95 else None,
        },
        "cache_hits_per_run": [
            item["model_usage"]["cache_hits"] for item in observations
        ],
        "scope": "host_dependent_process_local_mock_observation_not_capacity_measurement",
        "status": "passed" if stable and all_contracts_passed else "failed",
    }


def write_jsonl_atomically(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(
        "\n".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True) for record in records
        )
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "eval" / "results" / "day25_core_v2_mock_observation.jsonl",
    )
    args = parser.parse_args()
    if args.runs < 2:
        raise ValueError("Day 25 requires at least two isolated observations")
    if args.output.exists():
        raise ValueError(f"refusing to overwrite existing result: {args.output}")
    fixtures = load_fixtures(CORE_V2_FIXTURE_PATH)
    header = {
        "record_type": "run",
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "fixture_schema_version": "memolens_core_eval_v2",
        "fixture_count": len(fixtures),
        "fixture_sha256": file_sha256(CORE_V2_FIXTURE_PATH),
        "fixture_freeze_sha256": file_sha256(CORE_V2_FREEZE_PATH),
        "git_head": git_head(),
        "provider": "mock",
        "model": "mock-eval-v1",
        "network": "disabled",
        "privacy": "synthetic_public_only",
        "local_model_or_service": "not_used",
        "observation_runs": args.runs,
        "scope": "host_dependent_process_local_mock_observation_not_capacity_measurement",
    }
    observations = [observe_once(fixtures, index) for index in range(1, args.runs + 1)]
    summary = summarize_observations(observations)
    write_jsonl_atomically(args.output, [header, *observations, summary])
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if summary["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
