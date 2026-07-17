#!/usr/bin/env python3
"""Run MemoLens Day 14's deterministic Mock baseline without network access."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.domain import EventCreate  # noqa: E402
from app.main import create_app  # noqa: E402

FIXTURE_PATH = ROOT / "eval" / "fixtures" / "core_v1.jsonl"
CORE_V2_FIXTURE_PATH = ROOT / "eval" / "fixtures" / "core_v2.jsonl"
CORE_V2_FREEZE_PATH = ROOT / "eval" / "fixtures" / "core_v2.freeze.json"
AUTOMATED_RUNNERS = {
    "qa",
    "event_extract",
    "event_invalid_count",
    "event_duplicate_asset",
    "timeline",
    "diary",
    "diary_rewrite",
    "memory_search",
    "memory_answer",
}
CORE_V2_ERROR_CATEGORIES = {
    "missed_detection",
    "misidentification",
    "unsupported_inference",
    "incorrect_citation",
    "temporal_error",
    "refusal_failure",
}
CORE_V2_TRACK_COUNTS = {
    "synthetic_multievent_diary": 15,
    "synthetic_ocr_screenshot_contract": 15,
    "synthetic_visual_qa_contract": 10,
    "synthetic_grounding_refusal_contract": 10,
}
SYNTHETIC_MEDIA_GENERATOR_VERSION = "core_v2_public_cards_v1"
CORE_V2_ASSET_PROFILES = {
    "synthetic_multievent_diary": "diary_scene_card",
    "synthetic_ocr_screenshot_contract": "ocr_text_card",
    "synthetic_visual_qa_contract": "vqa_scene_card",
    "synthetic_grounding_refusal_contract": "grounding_boundary_card",
}


def fixture_schema(path: Path) -> dict[str, Any]:
    if path.resolve() == CORE_V2_FIXTURE_PATH.resolve():
        return {
            "version": "memolens_core_eval_v2",
            "minimum_count": 40,
            "maximum_count": 60,
            "requires_error_categories": True,
            "requires_freeze_manifest": True,
        }
    return {
        "version": "memolens_core_eval_v1",
        "minimum_count": 20,
        "maximum_count": 30,
        "requires_error_categories": False,
        "requires_freeze_manifest": False,
    }


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_core_v2_freeze(fixtures: list[dict[str, Any]], fixture_path: Path) -> None:
    """Keep public fixture labels versioned instead of silently changing scores."""
    if fixture_path.resolve() != CORE_V2_FIXTURE_PATH.resolve():
        return
    manifest = json.loads(CORE_V2_FREEZE_PATH.read_text(encoding="utf-8"))
    if manifest.get("fixture_schema_version") != "memolens_core_eval_v2":
        raise ValueError("core_v2 freeze manifest has an unsupported schema version")
    if manifest.get("fixture_count") != len(fixtures):
        raise ValueError("core_v2 freeze manifest fixture count does not match")
    if manifest.get("fixture_sha256") != file_sha256(fixture_path):
        raise ValueError("core_v2 fixture differs from its frozen SHA-256")
    if manifest.get("privacy") != "synthetic_public_only":
        raise ValueError("core_v2 freeze manifest must declare synthetic_public_only")


def load_fixtures(path: Path) -> list[dict[str, Any]]:
    required = {
        "id",
        "track",
        "runner",
        "args",
        "expected",
        "metrics",
        "privacy",
        "source",
    }
    fixtures = [
        json.loads(line) for line in path.read_text().splitlines() if line.strip()
    ]
    schema = fixture_schema(path)
    if not schema["minimum_count"] <= len(fixtures) <= schema["maximum_count"]:
        raise ValueError(
            f"{schema['version']} fixture count must stay between "
            f"{schema['minimum_count']} and {schema['maximum_count']}"
        )
    if len({item["id"] for item in fixtures}) != len(fixtures):
        raise ValueError("fixture IDs must be unique")
    for fixture in fixtures:
        missing = required - fixture.keys()
        if missing:
            raise ValueError(
                f"{fixture.get('id', '<unknown>')} misses {sorted(missing)}"
            )
        if fixture["runner"] not in AUTOMATED_RUNNERS | {"manual_review"}:
            raise ValueError(f"{fixture['id']} has an unsupported runner")
        if schema["requires_error_categories"]:
            categories = fixture.get("error_categories")
            if not isinstance(categories, list) or not categories:
                raise ValueError(f"{fixture['id']} must declare error_categories")
            if not set(categories).issubset(CORE_V2_ERROR_CATEGORIES):
                raise ValueError(f"{fixture['id']} has an unknown error category")
            if (
                fixture.get("privacy") != "synthetic"
                or fixture.get("source") != "generated"
            ):
                raise ValueError(f"{fixture['id']} must use generated synthetic inputs")
            if (
                not isinstance(fixture.get("scenario"), str)
                or not fixture["scenario"].strip()
            ):
                raise ValueError(f"{fixture['id']} must declare a scenario")
            if fixture["runner"] == "manual_review":
                raise ValueError(
                    "core_v2 must not include private manual-review fixtures"
                )
    if schema["requires_freeze_manifest"]:
        track_counts = Counter(fixture["track"] for fixture in fixtures)
        if dict(track_counts) != CORE_V2_TRACK_COUNTS:
            raise ValueError(
                "core_v2 track counts differ from the frozen Day 22-23 scope"
            )
        declared_categories = {
            category for fixture in fixtures for category in fixture["error_categories"]
        }
        if declared_categories != CORE_V2_ERROR_CATEGORIES:
            raise ValueError("core_v2 must cover every frozen error category")
        validate_core_v2_freeze(fixtures, path)
    return fixtures


def fixture_asset_profile(fixture: dict[str, Any]) -> str:
    return CORE_V2_ASSET_PROFILES.get(fixture["track"], "legacy_color_card")


def image_bytes(index: int, profile: str = "legacy_color_card") -> bytes:
    buffer = io.BytesIO()
    if profile == "legacy_color_card":
        Image.new("RGB", (160, 90), color=(20 + index * 19, 80, 150)).save(
            buffer, "JPEG"
        )
        return buffer.getvalue()

    palettes = {
        "diary_scene_card": ((34, 78, 120), (229, 243, 255), "DIARY SCENE"),
        "ocr_text_card": ((246, 246, 242), (26, 36, 48), "OCR TEXT CARD"),
        "vqa_scene_card": ((88, 49, 130), (247, 239, 255), "VQA SCENE CARD"),
        "grounding_boundary_card": (
            (126, 67, 20),
            (255, 244, 229),
            "GROUNDING BOUNDARY",
        ),
    }
    try:
        background, foreground, label = palettes[profile]
    except KeyError as exc:
        raise ValueError(f"unknown synthetic asset profile: {profile}") from exc
    image = Image.new("RGB", (640, 360), color=background)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((36, 36, 604, 324), radius=18, fill=foreground)
    draw.rectangle((64, 80, 576, 92), fill=background)
    draw.text((64, 116), "MemoLens public synthetic fixture", fill=background)
    draw.text((64, 156), label, fill=background)
    draw.text((64, 206), f"CASE {index + 1:02d} | NO PRIVATE DATA", fill=background)
    draw.text((64, 256), SYNTHETIC_MEDIA_GENERATOR_VERSION, fill=background)
    image.save(buffer, "JPEG", quality=90, optimize=False, progressive=False)
    return buffer.getvalue()


def upload_assets(
    client: TestClient, count: int, *, profile: str = "legacy_color_card"
) -> list[str]:
    ids = []
    for index in range(count):
        response = client.post(
            "/api/v1/assets",
            files={
                "file": (
                    f"synthetic-{profile}-{index}.jpg",
                    image_bytes(index, profile),
                    "image/jpeg",
                )
            },
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


def seed_asset(client: TestClient, asset_id: str, captured_at: str | None) -> None:
    client.app.state.database.insert_asset(
        {
            "id": asset_id,
            "sha256": f"sha-{asset_id}",
            "original_name": f"{asset_id}.jpg",
            "media_type": "image/jpeg",
            "original_path": f"/tmp/{asset_id}.jpg",
            "processed_path": f"/tmp/{asset_id}-processed.jpg",
            "width": 100,
            "height": 100,
            "captured_at": captured_at,
            "size_bytes": 100,
            "processing_status": "processed",
            "failure_code": None,
            "created_at": "2026-07-12T08:00:00+00:00",
        }
    )


def seed_event(
    client: TestClient,
    asset_id: str,
    *,
    event_id: str,
    activity: str = "练习手冲咖啡",
    start_time: datetime | None = None,
    place_text: str | None = None,
) -> str:
    event = EventCreate(
        start_time=start_time,
        source_ids=[asset_id],
        place_text=place_text,
        activity=activity,
        visible_facts=["杯中可见咖啡"],
        uncertain_claims=[],
        tags=["咖啡"],
        confidence=0.9,
    ).model_dump(mode="json")
    event["id"] = event_id
    return client.app.state.database.insert_event(event)


def run_case(fixture: dict[str, Any], client: TestClient) -> dict[str, Any]:
    runner, args, expected = fixture["runner"], fixture["args"], fixture["expected"]
    asset_profile = fixture_asset_profile(fixture)
    detail_extra: dict[str, Any] = {}
    if runner == "manual_review":
        return {"status": "manual_review_required", "detail": args["focus"]}
    if runner == "qa":
        asset_ids = upload_assets(client, args["asset_count"], profile=asset_profile)
        repeat = args.get("repeat", 1)
        responses = [
            client.post(
                "/api/v1/qa",
                json={"question": "素材中有什么？", "asset_ids": asset_ids},
            )
            for _ in range(repeat)
        ]
        response = responses[-1]
        body = response.json()
        passed = all(
            item.status_code == expected["status_code"] for item in responses
        ) and {item["asset_id"] for item in body["citations"]} == set(asset_ids)
        detail_extra = {
            "request_count": repeat,
            "final_cached": body["cached"],
        }
    elif runner == "event_extract":
        asset_ids = upload_assets(client, args["asset_count"], profile=asset_profile)
        response = client.post("/api/v1/events/extract", json={"asset_ids": asset_ids})
        body = response.json()
        passed = response.status_code == expected["status_code"] and all(
            set(event["source_ids"]).issubset(asset_ids)
            and not (set(event["visible_facts"]) & set(event["uncertain_claims"]))
            for event in body["events"]
        )
    elif runner == "event_invalid_count":
        response = client.post(
            "/api/v1/events/extract",
            json={
                "asset_ids": upload_assets(
                    client, args["asset_count"], profile=asset_profile
                )
            },
        )
        body, passed = response.json(), response.status_code == expected["status_code"]
    elif runner == "event_duplicate_asset":
        asset_ids = upload_assets(client, 3, profile=asset_profile)
        response = client.post(
            "/api/v1/events/extract",
            json={"asset_ids": [asset_ids[0], asset_ids[1], asset_ids[0]]},
        )
        body, passed = response.json(), response.status_code == expected["status_code"]
    elif runner == "timeline":
        mode = args["mode"]
        asset_id = f"asset_{fixture['id'].lower()}"
        captured_at = "2026-07-12T09:00:00+00:00" if mode == "asset_exif" else None
        seed_asset(client, asset_id, captured_at)
        base = datetime(2026, 7, 12, 9, tzinfo=UTC)
        first = seed_event(
            client,
            asset_id,
            event_id=f"evt_{fixture['id'].lower()}_1",
            start_time=base if mode == "event_time" else None,
            place_text="厨房" if mode == "place_conflict" else None,
        )
        event_ids = [first]
        if mode in {"merge", "place_conflict"}:
            event_ids.append(
                seed_event(
                    client,
                    asset_id,
                    event_id=f"evt_{fixture['id'].lower()}_2",
                    start_time=base + timedelta(minutes=5),
                    place_text="客厅" if mode == "place_conflict" else None,
                )
            )
        response = client.post("/api/v1/events/timeline", json={"event_ids": event_ids})
        body = response.json()
        if "time_status" in expected:
            passed = (
                response.status_code == 200
                and body["events"][0]["time_status"] == expected["time_status"]
            )
        else:
            passed = (
                response.status_code == 200
                and body["output_event_count"] == expected["output_event_count"]
            )
    elif runner in {"diary", "diary_rewrite"}:
        event_count = args.get("event_count", 1)
        event_ids = []
        source_ids = upload_assets(client, event_count, profile=asset_profile)
        for index, asset_id in enumerate(source_ids):
            event_ids.append(
                seed_event(
                    client,
                    asset_id,
                    event_id=f"evt_{fixture['id'].lower()}_{index}",
                    activity=f"合成日记场景 {index + 1}",
                )
            )
        initial = client.post(
            "/api/v1/diaries/generate",
            json={"event_ids": event_ids, "style": "natural"},
        )
        if runner == "diary":
            response = client.post(
                "/api/v1/diaries/generate",
                json={
                    "event_ids": event_ids,
                    "style": args["style"],
                    "user_input": args.get("user_input"),
                },
            )
        else:
            response = client.post(
                f"/api/v1/diaries/{initial.json()['diary']['id']}/rewrite",
                json={"style": "english"},
            )
        body = response.json()
        paragraphs = body["diary"]["paragraphs"]
        covered_sources = {
            source_id
            for paragraph in paragraphs
            for source_id in paragraph["source_ids"]
        }
        passed = (
            response.status_code == 200
            and body["diary"]["style"] == expected["style"]
            and len(paragraphs) == event_count
            and covered_sources == set(source_ids)
        )
    elif runner in {"memory_search", "memory_answer"}:
        asset_id = f"asset_{fixture['id'].lower()}"
        if args.get("seed_event", True):
            seed_asset(client, asset_id, "2026-07-12T09:00:00+00:00")
            seed_event(
                client,
                asset_id,
                event_id=f"evt_{fixture['id'].lower()}",
                start_time=datetime(2026, 7, 12, 9, tzinfo=UTC),
            )
        if runner == "memory_search":
            payload = {
                "query": args["query"],
                **{key: value for key, value in args.items() if key != "query"},
            }
            response = client.post("/api/v1/memory/search", json=payload)
            body = response.json()
            passed = (
                response.status_code == 200
                and len(body["results"]) == expected["result_count"]
            )
        else:
            response = client.post(
                "/api/v1/memory/answer", json={"question": args["question"]}
            )
            body = response.json()
            passed = (
                response.status_code == 200
                and body["insufficient_evidence"] is expected["insufficient_evidence"]
            )
            if not expected["insufficient_evidence"]:
                passed = passed and body["citations"][0]["source_ids"] == [asset_id]
    else:  # pragma: no cover - fixture validation prevents this
        raise ValueError(f"unsupported runner: {runner}")
    return {
        "status": "passed" if passed else "failed",
        "detail": {
            "runner": runner,
            "status_code": response.status_code,
            "assertions_passed": passed,
            **detail_extra,
        },
    }


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, round((len(ordered) - 1) * fraction))] if ordered else 0.0


def evaluate(
    fixtures: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    records, latencies = [], []
    for fixture in fixtures:
        with tempfile.TemporaryDirectory(prefix="memolens-eval-") as tmp:
            temp = Path(tmp)
            settings = Settings(
                data_dir=temp / "data",
                database_path=temp / "eval.db",
                provider="mock",
                model_id="mock-eval-v1",
            )
            with TestClient(create_app(settings)) as client:
                started = datetime.now(UTC)
                outcome = run_case(fixture, client)
                latency_ms = (datetime.now(UTC) - started).total_seconds() * 1000
                usage = client.app.state.database.usage_summary()
        record = {
            "record_type": "case",
            "fixture_id": fixture["id"],
            "track": fixture["track"],
            "metrics": fixture["metrics"],
            "error_categories": fixture.get("error_categories", []),
            "synthetic_asset_profile": fixture_asset_profile(fixture),
            "latency_ms": round(latency_ms, 3),
            "usage": usage,
            **outcome,
        }
        records.append(record)
        if outcome["status"] == "passed":
            latencies.append(latency_ms)
    automated = [item for item in records if item["status"] != "manual_review_required"]
    usage_totals = {
        key: sum(item["usage"][key] for item in automated)
        for key in (
            "call_count",
            "cache_hits",
            "input_tokens",
            "output_tokens",
            "estimated_cost_usd",
        )
    }
    usage_totals["cache_hit_rate"] = (
        round(usage_totals["cache_hits"] / usage_totals["call_count"], 4)
        if usage_totals["call_count"]
        else 0.0
    )

    def rate(metric: str) -> float | None:
        tagged = [item for item in automated if metric in item["metrics"]]
        return (
            round(sum(item["status"] == "passed" for item in tagged) / len(tagged), 4)
            if tagged
            else None
        )

    category_coverage = {
        category: sum(category in item["error_categories"] for item in records)
        for category in sorted(
            {category for item in records for category in item["error_categories"]}
        )
    }
    category_failures = {
        category: [
            item["fixture_id"]
            for item in records
            if category in item["error_categories"] and item["status"] == "failed"
        ]
        for category in category_coverage
    }
    summary = {
        "record_type": "summary",
        "fixture_count": len(records),
        "automated_case_count": len(automated),
        "passed": sum(item["status"] == "passed" for item in records),
        "failed": sum(item["status"] == "failed" for item in records),
        "manual_review_required": sum(
            item["status"] == "manual_review_required" for item in records
        ),
        "schema_pass_rate": rate("schema"),
        "citation_correctness_rate": rate("citation"),
        "refusal_correctness_rate": rate("refusal"),
        "manual_grounding_rate": None,
        "manual_claim_support_rate": None,
        "latency_ms": {
            "p50": round(median(latencies), 3),
            "p95": round(percentile(latencies, 0.95), 3),
        },
        "model_usage": usage_totals,
        "error_category_coverage": category_coverage,
        "failed_fixture_ids_by_error_category": category_failures,
        "status": "incomplete_manual_review",
    }
    return records, summary


def write_jsonl_atomically(path: Path, records: list[dict[str, Any]]) -> None:
    """Publish a complete baseline or leave the previous result untouched."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.write_text(
        "\n".join(
            json.dumps(item, ensure_ascii=False, sort_keys=True) for item in records
        )
        + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path, default=FIXTURE_PATH)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "eval" / "results" / "core_v1_mock.jsonl"
    )
    parser.add_argument("--check-fixtures", action="store_true")
    args = parser.parse_args()
    fixtures = load_fixtures(args.fixtures)
    if args.check_fixtures:
        print(f"fixture contract valid: {len(fixtures)} cases")
        return 0
    records, summary = evaluate(fixtures)
    header = {
        "record_type": "run",
        "fixture_schema_version": fixture_schema(args.fixtures)["version"],
        "fixture_sha256": file_sha256(args.fixtures),
        "provider": "mock",
        "model": "mock-eval-v1",
        "network": "disabled",
        "fixture_count": len(fixtures),
        "generation_parameters": {
            "sampling": "not_applicable_deterministic_mock",
            "temperature": None,
            "top_p": None,
            "seed": None,
        },
        "prompt_versions": {
            "visual_qa": "visual_qa_v4",
            "event_extraction": "event_extraction_v7",
            "diary": ["diary_natural_v2", "diary_minimal_v2", "diary_english_v2"],
            "memory_answer": "memory_answer_v2",
        },
    }
    if args.fixtures.resolve() == CORE_V2_FIXTURE_PATH.resolve():
        header["fixture_freeze_manifest"] = CORE_V2_FREEZE_PATH.relative_to(
            ROOT
        ).as_posix()
        header["fixture_freeze_sha256"] = file_sha256(CORE_V2_FREEZE_PATH)
        header["synthetic_media_generator_version"] = SYNTHETIC_MEDIA_GENERATOR_VERSION
    write_jsonl_atomically(args.output, [header, *records, summary])
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
