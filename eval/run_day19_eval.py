#!/usr/bin/env python3
"""Build the reproducible Day 19 evaluation artifact without reading private media."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVAL_ROOT = ROOT / "eval"
if str(EVAL_ROOT) not in sys.path:
    sys.path.insert(0, str(EVAL_ROOT))

from run_core_eval import (  # noqa: E402
    FIXTURE_PATH,
    evaluate,
    load_fixtures,
    percentile,
    write_jsonl_atomically,
)

MANUAL_REVIEW_PATH = EVAL_ROOT / "results" / "manual_review_day14_v7_full.jsonl"
REAL_CHECKPOINT_PATH = EVAL_ROOT / "results" / "real_core_v1_day14_v7_full.jsonl"
DEFAULT_OUTPUT = EVAL_ROOT / "results" / "day19_core_v1.jsonl"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_paths() -> list[Path]:
    paths = list((ROOT / "backend" / "app").rglob("*.py"))
    paths.extend(
        [
            ROOT / "backend" / "pyproject.toml",
            EVAL_ROOT / "run_core_eval.py",
            EVAL_ROOT / "run_day19_eval.py",
            FIXTURE_PATH,
        ]
    )
    return sorted(set(paths))


def source_fingerprint(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def git_revision() -> dict[str, str | None]:
    process = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    if process.returncode == 0:
        return {"git_commit": process.stdout.strip(), "git_state": "head_available"}
    return {"git_commit": None, "git_state": "no_history_source_fingerprint_used"}


def load_manual_quality(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    rows = load_jsonl(path)
    if len(rows) != 2:
        raise ValueError(
            "sanitized manual review must contain one header and one summary"
        )
    header, summary = rows
    if header.get("privacy") != "sanitized_aggregate_only":
        raise ValueError("manual review input must be a sanitized aggregate")
    scope = summary.get("review_scope", {})
    if (
        summary.get("status") != "complete_manual_review_baseline"
        or scope.get("complete") is not True
        or scope.get("expected_case_count") != 25
    ):
        raise ValueError("manual review input is not a complete 25-case baseline")
    return header, summary


def historical_real_latency(path: Path) -> dict[str, Any]:
    rows = load_jsonl(path)
    cases = [item for item in rows if item.get("record_type") == "case"]
    latencies = [float(item["latency_ms"]) for item in cases]
    if len(latencies) != 25:
        raise ValueError("historical real checkpoint must contain 25 case latencies")
    return {
        "scope": "historical_main_batch_before_isolated_retries",
        "case_count": len(latencies),
        "p50": round(median(latencies), 3),
        "p95": round(percentile(latencies, 0.95), 3),
        "source": path.relative_to(ROOT).as_posix(),
        "source_sha256": file_sha256(path),
    }


def build_records(
    fixture_path: Path = FIXTURE_PATH,
    manual_review_path: Path = MANUAL_REVIEW_PATH,
    real_checkpoint_path: Path = REAL_CHECKPOINT_PATH,
) -> list[dict[str, Any]]:
    fixtures = load_fixtures(fixture_path)
    case_records, core_summary = evaluate(fixtures)
    manual_header, manual_summary = load_manual_quality(manual_review_path)
    tracked_sources = source_paths()
    revision = git_revision()
    run = {
        "record_type": "run",
        "evaluation_schema_version": "memolens_day19_eval_v1",
        "fixture_count": len(fixtures),
        "fixture_path": fixture_path.relative_to(ROOT).as_posix(),
        "fixture_sha256": file_sha256(fixture_path),
        "provider": "mock",
        "model": "mock-eval-v1",
        "network": "disabled",
        "privacy": "synthetic_plus_sanitized_aggregate_only",
        **revision,
        "source_fingerprint_sha256": source_fingerprint(tracked_sources),
        "source_file_count": len(tracked_sources),
        "prompt_versions": {
            "visual_qa": "visual_qa_v4",
            "event_extraction": "event_extraction_v7",
            "diary": [
                "diary_natural_v2",
                "diary_minimal_v2",
                "diary_english_v2",
            ],
            "memory_answer": "memory_answer_v2",
        },
        "generation_parameters": {
            "sampling": "not_applicable_deterministic_mock",
            "temperature": None,
            "top_p": None,
            "seed": None,
        },
    }
    quality = {
        "record_type": "quality_baseline",
        "scope": "separate_25_case_real_provider_v7_sanitized_manual_review",
        "provider": manual_header["provider"],
        "model": manual_header["model"],
        "source": manual_review_path.relative_to(ROOT).as_posix(),
        "source_sha256": file_sha256(manual_review_path),
        "case_grounding": manual_summary["case_grounding"],
        "claim_support": manual_summary["claim_support"],
        "citation": manual_summary["citation"],
        "evaluation_outcomes": manual_summary["evaluation_outcomes"],
        "review_scope": manual_summary["review_scope"],
        "status": manual_summary["status"],
        "relationship_to_mock_cases": (
            "separate real-provider fixture; aggregate metrics are not joined "
            "case-by-case with synthetic Mock records"
        ),
    }
    failure_modes = [
        {
            "record_type": "failure_mode",
            "id": "QUALITY-VQA-OVER-SPECIFIC",
            "status": "partially_supported",
            "scope": "real_provider_v7_public_sanitized_findings",
            "description": (
                "VQA can describe content, age, clothing, or small-package purpose "
                "more specifically than the visible evidence supports."
            ),
            "guardrail": "keep unsupported-claim rate separate from partial-support rate",
            "tracking": "OPEN-004",
        },
        {
            "record_type": "failure_mode",
            "id": "QUALITY-EVENT-SEQUENCE-UNDERRECALL",
            "status": "partially_supported",
            "scope": "real_provider_v7_public_sanitized_findings",
            "description": (
                "Strict sequence evidence prevents false ordering, but EVT-001 remains "
                "sequence-unknown when a useful local transition is not recalled."
            ),
            "guardrail": "do not lower the sequence-edge evidence threshold",
            "tracking": "OPEN-005",
        },
    ]
    claim_support = manual_summary["claim_support"]
    final_summary = {
        "record_type": "summary",
        "fixture_count": len(fixtures),
        "automated_case_count": core_summary["automated_case_count"],
        "automated_passed": core_summary["passed"],
        "automated_failed": core_summary["failed"],
        "manual_review_placeholders": core_summary["manual_review_required"],
        "schema_pass_rate": core_summary["schema_pass_rate"],
        "citation_correctness_rate": core_summary["citation_correctness_rate"],
        "refusal_correctness_rate": core_summary["refusal_correctness_rate"],
        "real_provider_case_fully_supported_rate": manual_summary["case_grounding"][
            "fully_supported_rate"
        ],
        "real_provider_claim_fully_supported_rate": claim_support[
            "fully_supported_rate"
        ],
        "unsubstantiated_assertion_rate": claim_support["unsupported_rate"],
        "partially_supported_claim_rate": round(
            claim_support["counts"]["partially_supported"]
            / claim_support["applicable_count"],
            4,
        ),
        "real_provider_citation_correctness_rate": manual_summary["citation"][
            "correctness_rate"
        ],
        "latency_ms": {
            "current_deterministic_mock": core_summary["latency_ms"],
            "real_provider": historical_real_latency(real_checkpoint_path),
        },
        "model_usage": core_summary["model_usage"],
        "real_provider_token_boundary": (
            "not present in sanitized historical artifact; Mock token totals are "
            "recorded as zero and must not be used as real-provider cost evidence"
        ),
        "automated_failure_case_ids": [
            item["fixture_id"] for item in case_records if item["status"] == "failed"
        ],
        "quality_failure_mode_count": len(failure_modes),
        "partially_supported_real_case_count": manual_summary["case_grounding"][
            "counts"
        ]["partially_supported"],
        "unsupported_real_case_count": manual_summary["case_grounding"]["counts"][
            "unsupported"
        ],
        "status": "complete_reproducible_baseline_with_explicit_scope_boundaries",
    }
    return [run, *case_records, quality, *failure_modes, final_summary]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path, default=FIXTURE_PATH)
    parser.add_argument("--manual-review", type=Path, default=MANUAL_REVIEW_PATH)
    parser.add_argument("--real-checkpoint", type=Path, default=REAL_CHECKPOINT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check-contract", action="store_true")
    args = parser.parse_args()
    records = build_records(args.fixtures, args.manual_review, args.real_checkpoint)
    if args.check_contract:
        print(
            json.dumps(
                {
                    "record_count": len(records),
                    "status": records[-1]["status"],
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    write_jsonl_atomically(args.output, records)
    print(json.dumps(records[-1], ensure_ascii=False, sort_keys=True))
    return 1 if records[-1]["automated_failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
