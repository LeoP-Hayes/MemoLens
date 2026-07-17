#!/usr/bin/env python3
"""Aggregate private manual reviews into a public, de-identified metric summary."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_REVIEW_ROOT = ROOT / "eval" / "reviews" / "private"
DEFAULT_OUTPUT = ROOT / "eval" / "results" / "manual_review_v1.jsonl"

GROUNDING_VERDICTS = {
    "supported",
    "partially_supported",
    "unsupported",
    "not_applicable",
}
CITATION_VERDICTS = {"correct", "incorrect", "not_applicable"}
CLAIM_VERDICTS = GROUNDING_VERDICTS
EVALUATION_STATUSES = {
    "contract_passed",
    "contract_failed",
    "skipped_upstream_failure",
}


def validate_private_source_path(path: Path) -> Path:
    """Allow the CLI to read review sources only from the Git-ignored private root."""
    resolved_path = path.resolve()
    try:
        resolved_path.relative_to(PRIVATE_REVIEW_ROOT.resolve())
    except ValueError as exc:
        raise ValueError(
            f"manual review source must be under {PRIVATE_REVIEW_ROOT.relative_to(ROOT)}"
        ) from exc
    if resolved_path.suffix != ".jsonl":
        raise ValueError("manual review source must use a .jsonl suffix")
    if not resolved_path.is_file():
        raise ValueError(f"manual review source does not exist: {resolved_path.name}")
    return resolved_path


def load_jsonl_strict(path: Path) -> list[dict[str, Any]]:
    """Load one JSON object per non-empty line and report the exact invalid line."""
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{path.name}:{line_number} is not a complete JSON object on one line"
            ) from exc
        if not isinstance(record, dict):
            raise ValueError(f"{path.name}:{line_number} must contain a JSON object")
        records.append(record)
    if not records:
        raise ValueError(f"{path.name} is empty")
    return records


def _require_enum(
    value: Any,
    allowed: set[str],
    *,
    field: str,
    fixture_id: str,
) -> str:
    if value not in allowed:
        raise ValueError(
            f"{fixture_id} has invalid {field}: {value!r}; expected one of {sorted(allowed)}"
        )
    return str(value)


def validate_review_source(
    records: list[dict[str, Any]], *, source_name: str
) -> list[dict[str, Any]]:
    """Validate a merged review file without exposing its response or reviewer text."""
    header, *reviews = records
    if header.get("record_type") != "manual_grounding_review_meta":
        raise ValueError(
            f"{source_name} must start with a manual_grounding_review_meta record"
        )
    if header.get("complete") is not True:
        raise ValueError(f"{source_name} is an incomplete manual review checkpoint")
    if header.get("case_count") != len(reviews):
        raise ValueError(
            f"{source_name} case_count does not match its {len(reviews)} review records"
        )
    source_runs = header.get("source_runs")
    if not isinstance(source_runs, list) or not source_runs:
        raise ValueError(f"{source_name} must declare at least one source run")

    seen: set[str] = set()
    for review in reviews:
        if "response" in review:
            raise ValueError(
                f"{source_name} merged review records must not contain private response bodies"
            )
        fixture_id = review.get("fixture_id")
        if not isinstance(fixture_id, str) or not fixture_id:
            raise ValueError(f"{source_name} contains a review without fixture_id")
        if fixture_id in seen:
            raise ValueError(
                f"{source_name} contains duplicate fixture_id {fixture_id}"
            )
        seen.add(fixture_id)

        evaluation_status = review.get("evaluation_status")
        if evaluation_status is not None:
            _require_enum(
                evaluation_status,
                EVALUATION_STATUSES,
                field="evaluation_status",
                fixture_id=fixture_id,
            )

        manual = review.get("manual_review")
        if not isinstance(manual, dict):
            raise ValueError(f"{fixture_id} is missing manual_review")
        if manual.get("review_status") != "reviewed":
            raise ValueError(f"{fixture_id} is not fully reviewed")
        _require_enum(
            manual.get("grounding_verdict"),
            GROUNDING_VERDICTS,
            field="grounding_verdict",
            fixture_id=fixture_id,
        )
        _require_enum(
            manual.get("citation_verdict"),
            CITATION_VERDICTS,
            field="citation_verdict",
            fixture_id=fixture_id,
        )
        claims = manual.get("claim_reviews")
        if not isinstance(claims, list):
            raise ValueError(f"{fixture_id} claim_reviews must be a list")
        for claim_index, claim in enumerate(claims, start=1):
            if not isinstance(claim, dict):
                raise ValueError(f"{fixture_id} claim {claim_index} must be an object")
            _require_enum(
                claim.get("verdict"),
                CLAIM_VERDICTS,
                field=f"claim_reviews[{claim_index}].verdict",
                fixture_id=fixture_id,
            )
    return reviews


def sanitized_source_metadata(records: list[dict[str, Any]]) -> dict[str, str]:
    """Expose only non-sensitive provider/model provenance from a review header."""
    header = records[0]
    metadata: dict[str, str] = {}
    for key in ("provider", "model"):
        value = header.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not value.strip() or len(value) > 100:
            raise ValueError(f"manual review header has invalid {key}")
        metadata[key] = value.strip()
    return metadata


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def aggregate_reviews(
    review_groups: list[list[dict[str, Any]]],
    *,
    expected_case_count: int | None = None,
) -> dict[str, Any]:
    """Return aggregate counts and rates only; never copy private strings or IDs."""
    reviews = [review for group in review_groups for review in group]
    fixture_ids = [str(review["fixture_id"]) for review in reviews]
    if len(fixture_ids) != len(set(fixture_ids)):
        raise ValueError("manual review sources contain duplicate fixture IDs")

    grounding = Counter()
    citations = Counter()
    claims = Counter()
    evaluation_outcomes = Counter()
    for review in reviews:
        manual = review["manual_review"]
        grounding[manual["grounding_verdict"]] += 1
        citations[manual["citation_verdict"]] += 1
        claims.update(claim["verdict"] for claim in manual["claim_reviews"])
        evaluation_outcomes[review.get("evaluation_status", "unspecified")] += 1

    if expected_case_count is not None:
        if expected_case_count <= 0:
            raise ValueError("expected_case_count must be positive")
        if len(reviews) > expected_case_count:
            raise ValueError("reviewed case count exceeds expected_case_count")

    grounding_applicable = sum(
        grounding[key] for key in ("supported", "partially_supported", "unsupported")
    )
    citation_applicable = citations["correct"] + citations["incorrect"]
    claim_applicable = sum(
        claims[key] for key in ("supported", "partially_supported", "unsupported")
    )
    scope_complete = (
        expected_case_count is not None and len(reviews) == expected_case_count
    )
    has_contract_failures = bool(
        evaluation_outcomes["contract_failed"]
        or evaluation_outcomes["skipped_upstream_failure"]
    )
    if scope_complete and has_contract_failures:
        status = "complete_case_accounting_with_contract_failures"
    elif scope_complete:
        status = "complete_manual_review_baseline"
    else:
        status = "partial_manual_review_baseline"

    return {
        "record_type": "manual_review_summary",
        "reviewed_case_count": len(reviews),
        "reviewed_claim_count": sum(claims.values()),
        "review_scope": {
            "expected_case_count": expected_case_count,
            "coverage_rate": _rate(len(reviews), expected_case_count or 0),
            "complete": scope_complete,
        },
        "evaluation_outcomes": {
            key: evaluation_outcomes[key]
            for key in sorted(EVALUATION_STATUSES | {"unspecified"})
        },
        "case_grounding": {
            "counts": {key: grounding[key] for key in sorted(GROUNDING_VERDICTS)},
            "applicable_count": grounding_applicable,
            "fully_supported_rate": _rate(grounding["supported"], grounding_applicable),
            "at_least_partially_supported_rate": _rate(
                grounding["supported"] + grounding["partially_supported"],
                grounding_applicable,
            ),
            "unsupported_rate": _rate(grounding["unsupported"], grounding_applicable),
        },
        "citation": {
            "counts": {key: citations[key] for key in sorted(CITATION_VERDICTS)},
            "applicable_count": citation_applicable,
            "correctness_rate": _rate(citations["correct"], citation_applicable),
        },
        "claim_support": {
            "counts": {key: claims[key] for key in sorted(CLAIM_VERDICTS)},
            "applicable_count": claim_applicable,
            "fully_supported_rate": _rate(claims["supported"], claim_applicable),
            "at_least_partially_supported_rate": _rate(
                claims["supported"] + claims["partially_supported"],
                claim_applicable,
            ),
            "unsupported_rate": _rate(claims["unsupported"], claim_applicable),
        },
        "status": status,
    }


def write_public_summary(
    path: Path,
    summary: dict[str, Any],
    *,
    source_file_count: int,
    run_metadata: dict[str, str] | None = None,
) -> None:
    """Write a deterministic public artifact containing no per-case private content."""
    header = {
        "record_type": "manual_review_run",
        "aggregation_schema_version": "memolens_manual_review_v1",
        "privacy": "sanitized_aggregate_only",
        "source_file_count": source_file_count,
    }
    header.update(run_metadata or {})
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.write_text(
        "\n".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True)
            for record in (header, summary)
        )
        + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "sources",
        nargs="+",
        type=Path,
        help="merged reviewed JSONL files under eval/reviews/private/",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--expected-case-count",
        type=int,
        help="expected fixture count for explicit review coverage accounting",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="validate sources without writing a public summary",
    )
    args = parser.parse_args()

    try:
        review_groups = []
        source_metadata = []
        for source in args.sources:
            private_source = validate_private_source_path(source)
            records = load_jsonl_strict(private_source)
            source_metadata.append(sanitized_source_metadata(records))
            review_groups.append(
                validate_review_source(records, source_name=private_source.name)
            )
        if len({tuple(sorted(item.items())) for item in source_metadata}) > 1:
            raise ValueError(
                "manual review sources have inconsistent provider/model metadata"
            )
        run_metadata = source_metadata[0]
        summary = aggregate_reviews(
            review_groups,
            expected_case_count=args.expected_case_count,
        )
    except ValueError as exc:
        parser.error(str(exc))
    if args.check_only:
        print(
            json.dumps(
                {
                    "status": "valid",
                    "source_file_count": len(args.sources),
                    "reviewed_case_count": summary["reviewed_case_count"],
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    write_public_summary(
        args.output,
        summary,
        source_file_count=len(args.sources),
        run_metadata=run_metadata,
    )
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
