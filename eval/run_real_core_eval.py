#!/usr/bin/env python3
"""Run the owner-approved Day 14 private evaluation against a live MemoLens API.

The result JSONL deliberately stores only status, counts, IDs and timing. It never
stores source images, prompts, model answers, OCR text, or provider credentials.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "eval" / "fixtures" / "real_core_v1.jsonl"
MANIFEST_PATH = ROOT / "eval" / "fixtures" / "assets_manifest_v1.jsonl"
PRIVATE_REVIEW_ROOT = ROOT / "eval" / "reviews" / "private"
ASSET_ROOT = ROOT / "pictures"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def resolve_manifest_asset_path(relative_path: str) -> Path:
    """Prevent an edited manifest from uploading arbitrary local files."""
    resolved_path = (ROOT / relative_path).resolve()
    try:
        resolved_path.relative_to(ASSET_ROOT.resolve())
    except ValueError as exc:
        raise ValueError("manifest assets must stay under pictures/") from exc
    return resolved_path


def load_plan() -> tuple[list[dict[str, Any]], dict[str, Path]]:
    plan = load_jsonl(PLAN_PATH)
    manifest = {
        item["asset_id"]: resolve_manifest_asset_path(item["path"])
        for item in load_jsonl(MANIFEST_PATH)
    }
    if len(plan) != 25 or len({item["id"] for item in plan}) != 25:
        raise ValueError("real_core_v1 must contain 25 uniquely identified cases")
    referenced = {asset_id for item in plan for asset_id in item.get("asset_ids", [])}
    missing = referenced - manifest.keys()
    if missing or any(not manifest[item].is_file() for item in referenced):
        raise ValueError(f"invalid asset references: {sorted(missing)}")
    declared_aliases: set[str] = set()
    for item in plan:
        if item["operation"] != "extract":
            continue
        if primary_alias := item.get("event_alias"):
            declared_aliases.add(primary_alias)
        aliases_by_asset = item.get("event_aliases_by_asset", {})
        if not isinstance(aliases_by_asset, dict):
            raise ValueError(f"invalid event_aliases_by_asset for {item['id']}")
        if not set(aliases_by_asset.values()).issubset(set(item.get("asset_ids", []))):
            raise ValueError(
                f"event alias references a non-input asset for {item['id']}"
            )
        declared_aliases.update(aliases_by_asset)
    referenced_aliases = {
        alias for item in plan for alias in required_event_aliases(item)
    }
    expected_aliases = {
        alias
        for item in plan
        if (alias := (item.get("expected") or {}).get("event_alias"))
    }
    unknown_aliases = (referenced_aliases | expected_aliases) - declared_aliases
    if unknown_aliases:
        raise ValueError(f"invalid event aliases: {sorted(unknown_aliases)}")
    return plan, manifest


def select_plan_cases(
    plan: list[dict[str, Any]], case_ids: list[str] | None
) -> list[dict[str, Any]]:
    """Select requested fixtures while preserving the committed plan order."""
    if not case_ids:
        return plan
    requested = set(case_ids)
    known = {item["id"] for item in plan}
    unknown = requested - known
    if unknown:
        raise ValueError(f"unknown fixture IDs: {sorted(unknown)}")
    return [item for item in plan if item["id"] in requested]


def required_event_aliases(case: dict[str, Any]) -> list[str]:
    """Return explicit upstream Event dependencies without inventing fallbacks."""
    aliases = list(case.get("requires_event_aliases", []))
    operation = case["operation"]
    if operation == "timeline":
        aliases.extend(case.get("event_aliases", []))
    elif operation == "diary":
        aliases.append(case["event_alias"])
    return list(dict.fromkeys(aliases))


def evaluate_semantic_assertions(
    case: dict[str, Any],
    body: dict[str, Any],
    event_aliases: dict[str, str],
) -> dict[str, bool]:
    """Evaluate fixture-declared semantics separately from the HTTP contract."""
    expected = case.get("expected") or {}
    assertions: dict[str, bool] = {}
    results = (
        body.get("results", []) if isinstance(body.get("results", []), list) else []
    )
    citations = (
        body.get("citations", []) if isinstance(body.get("citations", []), list) else []
    )

    if "min_result_count" in expected:
        assertions["min_result_count"] = len(results) >= expected["min_result_count"]
    if "max_citation_count" in expected:
        assertions["max_citation_count"] = (
            len(citations) <= expected["max_citation_count"]
        )
    if "insufficient_evidence" in expected:
        assertions["insufficient_evidence"] = (
            body.get("insufficient_evidence") is expected["insufficient_evidence"]
        )

    expected_alias = expected.get("event_alias")
    if expected_alias:
        expected_event_id = event_aliases.get(expected_alias)
        if case["operation"] == "search":
            returned_event_ids = {
                result.get("event", {}).get("id")
                for result in results
                if isinstance(result, dict) and isinstance(result.get("event"), dict)
            }
        elif case["operation"] == "answer":
            returned_event_ids = {
                citation.get("event_id")
                for citation in citations
                if isinstance(citation, dict)
            }
        else:
            returned_event_ids = set()
        assertions["expected_event_present"] = (
            expected_event_id is not None and expected_event_id in returned_event_ids
        )
    return assertions


def success_status(assertions: dict[str, bool]) -> str:
    if assertions and not all(assertions.values()):
        return "contract_passed_semantic_assertion_failed_manual_review_required"
    return "contract_passed_manual_review_required"


def bind_extracted_event_aliases(
    case: dict[str, Any],
    body: dict[str, Any],
    uploaded_assets: dict[str, str],
    event_aliases: dict[str, str],
) -> None:
    """Bind multi-Event outputs by cited source asset, never by semantic guessing."""
    events = body.get("events", [])
    if not isinstance(events, list) or not events:
        return
    if primary_alias := case.get("event_alias"):
        event_aliases[primary_alias] = events[0]["id"]
    for alias, fixture_asset_id in case.get("event_aliases_by_asset", {}).items():
        uploaded_asset_id = uploaded_assets[fixture_asset_id]
        matches = [
            event
            for event in events
            if uploaded_asset_id in event.get("source_ids", [])
        ]
        if len(matches) == 1:
            event_aliases[alias] = matches[0]["id"]


def validate_private_review_path(path: Path) -> Path:
    """Keep potentially sensitive model responses in the Git-ignored private folder."""
    resolved_path = path.resolve()
    private_root = PRIVATE_REVIEW_ROOT.resolve()
    if resolved_path.suffix != ".jsonl":
        raise ValueError("private review output must use a .jsonl suffix")
    try:
        resolved_path.relative_to(private_root)
    except ValueError as exc:
        raise ValueError(
            f"private review output must be under {PRIVATE_REVIEW_ROOT.relative_to(ROOT)}"
        ) from exc
    if resolved_path.exists():
        raise ValueError(
            "private review output already exists; choose a new audit filename"
        )
    return resolved_path


def private_review_record(
    case: dict[str, Any],
    *,
    status: str,
    detail: dict[str, Any],
    response: dict[str, Any] | None,
) -> dict[str, Any]:
    """Create a local-only review row without image bytes, prompts, or credentials."""
    record: dict[str, Any] = {
        "record_type": "private_review",
        "fixture_id": case["id"],
        "operation": case["operation"],
        "review_focus": case["review_focus"],
        "status": status,
        "detail": detail,
        "manual_review": {
            "review_status": "pending",
            "grounding_verdict": "pending",
            "citation_verdict": "pending",
            "claim_reviews": [],
            "reviewer_notes": "",
        },
    }
    if response is not None:
        record["response"] = response
    return record


def write_jsonl_atomically(path: Path, records: list[dict[str, Any]]) -> None:
    """Persist resumable evaluation progress without leaving a partial JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.write_text(
        "\n".join(
            json.dumps(item, ensure_ascii=False, sort_keys=True) for item in records
        )
        + "\n"
    )
    temporary_path.replace(path)


def write_private_review(
    path: Path, records: list[dict[str, Any]], *, complete: bool
) -> None:
    header = {
        "record_type": "private_review_meta",
        "notice": "private local review only; never commit or publish this file",
        "case_count": len(records),
        "complete": complete,
        "response_storage": "successful API response bodies only; no images, prompts, or credentials",
    }
    write_jsonl_atomically(path, [header, *records])


def write_checkpoint(
    *,
    public_output: Path,
    public_records: list[dict[str, Any]],
    private_review_path: Path | None,
    private_review_records: list[dict[str, Any]],
) -> None:
    write_jsonl_atomically(
        public_output,
        [
            *public_records,
            {
                "record_type": "progress",
                "completed_case_count": len(public_records),
                "status": "incomplete_run_checkpoint",
            },
        ],
    )
    if private_review_path:
        write_private_review(
            private_review_path, private_review_records, complete=False
        )


def safe_detail(operation: str, body: dict[str, Any]) -> dict[str, Any]:
    detail: dict[str, Any] = {"operation": operation}
    if operation == "extract":
        detail.update(
            event_count=len(body.get("events", [])),
            insufficient_evidence=body.get("insufficient_evidence"),
            extraction_strategy=body.get("extraction_strategy"),
            source_counts=[
                len(event.get("source_ids", [])) for event in body.get("events", [])
            ],
        )
    elif operation == "timeline":
        detail.update(
            input_event_count=body.get("input_event_count"),
            output_event_count=body.get("output_event_count"),
            merge_count=body.get("merge_count"),
        )
    elif operation == "diary":
        diary = body.get("diary", {})
        detail.update(
            style=diary.get("style"), paragraph_count=len(diary.get("paragraphs", []))
        )
    elif operation == "search":
        detail.update(
            result_count=len(body.get("results", [])),
            vector_backend=body.get("vector_backend"),
        )
    elif operation == "answer":
        detail.update(
            insufficient_evidence=body.get("insufficient_evidence"),
            citation_count=len(body.get("citations", [])),
        )
    elif operation == "qa":
        detail.update(citation_count=len(body.get("citations", [])))
    return detail


def post_with_one_retry(
    client: httpx.Client,
    endpoint: str,
    payload: dict[str, Any],
    retry_backoff_seconds: float,
) -> httpx.Response:
    response = client.post(endpoint, json=payload)
    if response_is_retryable(response) and retry_backoff_seconds > 0:
        time.sleep(retry_backoff_seconds)
        response = client.post(endpoint, json=payload)
    return response


def response_is_retryable(response: httpx.Response) -> bool:
    if response.status_code in {429, 503}:
        return True
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("retryable") is True


def safe_error_detail(operation: str, response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = {}
    return {
        "operation": operation,
        "status_code": response.status_code,
        "error_code": body.get("code"),
        "retryable": body.get("retryable"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "eval" / "results" / "real_core_v1.jsonl"
    )
    parser.add_argument(
        "--execute", action="store_true", help="send approved images to the live API"
    )
    parser.add_argument(
        "--case-id",
        action="append",
        dest="case_ids",
        help="run only one named fixture; repeat to select multiple fixtures",
    )
    parser.add_argument(
        "--private-review-output",
        type=Path,
        help=(
            "write local-only model responses and pending manual-review fields under "
            "eval/reviews/private/"
        ),
    )
    parser.add_argument("--model-call-delay-seconds", type=float, default=0.0)
    parser.add_argument("--retry-backoff-seconds", type=float, default=0.0)
    args = parser.parse_args()
    plan, manifest = load_plan()
    plan = select_plan_cases(plan, args.case_ids)
    private_review_path = (
        validate_private_review_path(args.private_review_output)
        if args.private_review_output
        else None
    )
    if private_review_path and not args.execute:
        raise ValueError("--private-review-output requires --execute")
    if not args.execute:
        print(
            f"plan valid: {len(plan)} private real-provider cases; pass --execute to run"
        )
        return 0

    records: list[dict[str, Any]] = []
    private_review_records: list[dict[str, Any]] = []
    assets: dict[str, str] = {}
    event_aliases: dict[str, str] = {}
    indexed = False
    with httpx.Client(base_url=args.base_url, timeout=240) as client:
        provider = client.get("/api/v1/providers").raise_for_status().json()[0]
        required_assets = {
            asset for item in plan for asset in item.get("asset_ids", [])
        }
        for asset_id in sorted(required_assets):
            path = manifest[asset_id]
            mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            with path.open("rb") as image_file:
                response = client.post(
                    "/api/v1/assets", files={"file": (path.name, image_file, mime_type)}
                )
            response.raise_for_status()
            assets[asset_id] = response.json()["id"]

        for case in plan:
            started = time.perf_counter()
            operation = case["operation"]
            required_aliases = required_event_aliases(case)
            missing_aliases = [
                alias for alias in required_aliases if alias not in event_aliases
            ]
            if missing_aliases:
                detail = {
                    "operation": operation,
                    "missing_event_aliases": len(missing_aliases),
                }
                record = {
                    "record_type": "case",
                    "fixture_id": case["id"],
                    "review_focus": case["review_focus"],
                    "status": "skipped_upstream_failure",
                    "latency_ms": 0.0,
                    "detail": detail,
                }
                records.append(record)
                if private_review_path:
                    private_review_records.append(
                        private_review_record(
                            case,
                            status=record["status"],
                            detail=detail,
                            response=None,
                        )
                    )
                write_checkpoint(
                    public_output=args.output,
                    public_records=records,
                    private_review_path=private_review_path,
                    private_review_records=private_review_records,
                )
                print(
                    json.dumps(
                        {
                            "fixture_id": case["id"],
                            "status": record["status"],
                            "latency_ms": record["latency_ms"],
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                    flush=True,
                )
                continue
            body: dict[str, Any] | None = None
            try:
                if operation == "qa":
                    response = post_with_one_retry(
                        client,
                        "/api/v1/qa",
                        {
                            "question": case["question"],
                            "asset_ids": [assets[item] for item in case["asset_ids"]],
                        },
                        args.retry_backoff_seconds,
                    )
                elif operation == "extract":
                    response = post_with_one_retry(
                        client,
                        "/api/v1/events/extract",
                        {"asset_ids": [assets[item] for item in case["asset_ids"]]},
                        args.retry_backoff_seconds,
                    )
                elif operation == "timeline":
                    response = client.post(
                        "/api/v1/events/timeline",
                        json={
                            "event_ids": [
                                event_aliases[item] for item in case["event_aliases"]
                            ]
                        },
                    )
                elif operation == "diary":
                    response = post_with_one_retry(
                        client,
                        "/api/v1/diaries/generate",
                        {
                            "event_ids": [event_aliases[case["event_alias"]]],
                            "style": case["style"],
                        },
                        args.retry_backoff_seconds,
                    )
                elif operation in {"search", "answer"}:
                    if not indexed:
                        client.post("/api/v1/memory/index/rebuild").raise_for_status()
                        indexed = True
                    endpoint = (
                        "/api/v1/memory/search"
                        if operation == "search"
                        else "/api/v1/memory/answer"
                    )
                    payload = (
                        {"query": case["query"]}
                        if operation == "search"
                        else {"question": case["question"]}
                    )
                    response = post_with_one_retry(
                        client, endpoint, payload, args.retry_backoff_seconds
                    )
                else:  # pragma: no cover
                    raise ValueError(f"unsupported operation {operation}")
                body = response.json()
                response.raise_for_status()
                if operation == "extract":
                    bind_extracted_event_aliases(case, body, assets, event_aliases)
                detail = safe_detail(operation, body)
                assertions = evaluate_semantic_assertions(case, body, event_aliases)
                if assertions:
                    detail["semantic_assertions"] = assertions
                status = success_status(assertions)
            except httpx.HTTPStatusError as exc:
                status = "failed"
                detail = safe_error_detail(operation, exc.response)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                status = "failed"
                detail = {"operation": operation, "error_type": type(exc).__name__}
            records.append(
                {
                    "record_type": "case",
                    "fixture_id": case["id"],
                    "review_focus": case["review_focus"],
                    "status": status,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                    "detail": detail,
                }
            )
            if private_review_path:
                private_review_records.append(
                    private_review_record(
                        case,
                        status=status,
                        detail=detail,
                        response=body if status.startswith("contract_passed") else None,
                    )
                )
            write_checkpoint(
                public_output=args.output,
                public_records=records,
                private_review_path=private_review_path,
                private_review_records=private_review_records,
            )
            print(
                json.dumps(
                    {
                        "fixture_id": case["id"],
                        "status": status,
                        "latency_ms": records[-1]["latency_ms"],
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                flush=True,
            )
            if operation in {"qa", "extract", "diary", "answer"}:
                time.sleep(args.model_call_delay_seconds)
    summary = {
        "record_type": "summary",
        "provider": provider["name"],
        "model": provider["model"],
        "case_count": len(records),
        "contract_passed": sum(
            item["status"].startswith("contract_passed") for item in records
        ),
        "failed": sum(item["status"] == "failed" for item in records),
        "skipped_upstream_failure": sum(
            item["status"] == "skipped_upstream_failure" for item in records
        ),
        "manual_review_required": sum(
            item["status"].startswith("contract_passed") for item in records
        ),
        "semantic_assertion_applicable": sum(
            bool(item["detail"].get("semantic_assertions")) for item in records
        ),
        "semantic_assertion_passed": sum(
            bool(item["detail"].get("semantic_assertions"))
            and all(item["detail"]["semantic_assertions"].values())
            for item in records
        ),
        "semantic_assertion_failed": sum(
            bool(item["detail"].get("semantic_assertions"))
            and not all(item["detail"]["semantic_assertions"].values())
            for item in records
        ),
        "status": "private_results_require_grounding_review",
    }
    write_jsonl_atomically(args.output, [*records, summary])
    if private_review_path:
        write_private_review(private_review_path, private_review_records, complete=True)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
