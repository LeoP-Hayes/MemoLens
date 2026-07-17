#!/usr/bin/env python3
"""Record a small public-synthetic external-Provider baseline for Day 24.

The runner never reads ``pictures/`` or a private review.  It renders its input
cards in memory, uses an isolated temporary database, and only writes safe
contract/usage metadata.  Model answers, request bodies, image bytes, API keys,
and Provider URLs are deliberately excluded from the JSONL result.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any
from urllib.parse import urlparse

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


PUBLIC_SYNTHETIC_GENERATOR_VERSION = "day24_public_provider_cards_v1"
LOCAL_PROVIDER_HOSTS = {
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
    "host.docker.internal",
}


@dataclass(frozen=True)
class AssetSpec:
    width: int
    height: int
    label: str
    index: int


@dataclass(frozen=True)
class ProbeCase:
    case_id: str
    assets: tuple[AssetSpec, ...]
    repeat_cached_request: bool = False


CASES = (
    ProbeCase("D24-001-single-small", (AssetSpec(320, 180, "SINGLE SMALL", 1),)),
    ProbeCase(
        "D24-002-single-standard",
        (AssetSpec(640, 360, "SINGLE STANDARD", 2),),
        repeat_cached_request=True,
    ),
    ProbeCase(
        "D24-003-multi-standard",
        (
            AssetSpec(640, 360, "MULTI FIRST", 3),
            AssetSpec(640, 360, "MULTI SECOND", 4),
        ),
    ),
)


def is_external_base_url(base_url: str) -> bool:
    """Reject loopback and Docker bridge endpoints from this no-local-deploy run."""
    parsed = urlparse(base_url)
    hostname = (parsed.hostname or "").lower().rstrip(".")
    return (
        parsed.scheme in {"http", "https"}
        and bool(hostname)
        and hostname not in LOCAL_PROVIDER_HOSTS
    )


def validate_external_settings(settings: Settings) -> None:
    if settings.provider == "mock":
        raise ValueError("Day 24 requires a configured external Provider, not Mock")
    if not is_external_base_url(settings.model_base_url):
        raise ValueError("Day 24 rejects local or loopback Provider endpoints")
    if not settings.model_api_key:
        raise ValueError("Day 24 requires a configured Provider credential")


def render_public_card(spec: AssetSpec) -> bytes:
    """Create a disclosure-labelled synthetic JPEG without reading any user media."""
    image = Image.new("RGB", (spec.width, spec.height), color=(31, 70, 118))
    draw = ImageDraw.Draw(image)
    inset = max(12, min(spec.width, spec.height) // 10)
    draw.rounded_rectangle(
        (inset, inset, spec.width - inset, spec.height - inset),
        radius=max(8, inset),
        fill=(235, 246, 255),
    )
    text_color = (31, 70, 118)
    lines = (
        "MemoLens public synthetic fixture",
        spec.label,
        f"CASE {spec.index:02d} | NO PRIVATE DATA",
        PUBLIC_SYNTHETIC_GENERATOR_VERSION,
    )
    y = inset * 2
    step = max(18, (spec.height - y - inset) // len(lines))
    for line in lines:
        draw.text((inset * 2, y), line, fill=text_color)
        y += step
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90, optimize=False, progressive=False)
    return buffer.getvalue()


def upload_public_assets(client: TestClient, specs: tuple[AssetSpec, ...]) -> list[str]:
    asset_ids: list[str] = []
    for spec in specs:
        response = client.post(
            "/api/v1/assets",
            files={
                "file": (
                    f"day24-public-{spec.index}.jpg",
                    render_public_card(spec),
                    "image/jpeg",
                )
            },
        )
        response.raise_for_status()
        asset_ids.append(response.json()["id"])
    return asset_ids


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    return ordered[max(0, round((len(ordered) - 1) * fraction))]


def safe_error_detail(response: Any) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = {}
    return {
        "status_code": response.status_code,
        "error_code": body.get("code") if isinstance(body, dict) else None,
        "retryable": body.get("retryable") if isinstance(body, dict) else None,
    }


def safe_qa_detail(response: Any, asset_ids: list[str]) -> tuple[bool, dict[str, Any]]:
    body = response.json()
    citations = body.get("citations", []) if isinstance(body, dict) else []
    citation_ids = {
        item.get("asset_id")
        for item in citations
        if isinstance(item, dict) and isinstance(item.get("asset_id"), str)
    }
    citation_contract = bool(citation_ids) and citation_ids.issubset(set(asset_ids))
    return (
        response.status_code == 200 and citation_contract,
        {
            "status_code": response.status_code,
            "citation_count": len(citation_ids),
            "citation_contract": citation_contract,
            "cached": body.get("cached") is True,
            "provider_latency_ms": round(float(body.get("latency_ms", 0.0)), 3),
        },
    )


def run_case(client: TestClient, case: ProbeCase) -> list[dict[str, Any]]:
    asset_ids = upload_public_assets(client, case.assets)
    payload = {
        "question": "请仅描述图片中可见的文字和图形；没有证据时明确说明不确定。",
        "asset_ids": asset_ids,
    }
    records: list[dict[str, Any]] = []
    for attempt in range(2 if case.repeat_cached_request else 1):
        started = time.perf_counter()
        response = client.post("/api/v1/qa", json=payload)
        endpoint_latency_ms = round((time.perf_counter() - started) * 1000, 3)
        record_id = case.case_id if attempt == 0 else f"{case.case_id}-cache"
        if response.status_code == 200:
            passed, detail = safe_qa_detail(response, asset_ids)
            if attempt == 1:
                passed = passed and detail["cached"]
                detail["cache_contract"] = detail["cached"]
            status = "passed" if passed else "failed"
        else:
            status = "failed"
            detail = safe_error_detail(response)
        records.append(
            {
                "record_type": "case",
                "fixture_id": record_id,
                "asset_count": len(asset_ids),
                "image_sizes": [f"{spec.width}x{spec.height}" for spec in case.assets],
                "attempt": "cached_repeat" if attempt else "cold",
                "endpoint_latency_ms": endpoint_latency_ms,
                "status": status,
                "detail": detail,
            }
        )
    return records


def make_isolated_settings(settings: Settings, temp: Path) -> Settings:
    return Settings(
        **settings.model_dump(exclude={"data_dir", "database_path"}),
        data_dir=temp / "data",
        database_path=temp / "day24.db",
    )


def build_run_header(settings: Settings) -> dict[str, Any]:
    return {
        "record_type": "run",
        "scope": "day24_external_provider_public_synthetic_contract_baseline",
        "provider": settings.provider,
        "model": settings.model_id,
        "network": "external_provider_only",
        "local_model_or_service": "not_used",
        "privacy": "synthetic_public_only",
        "synthetic_media_generator_version": PUBLIC_SYNTHETIC_GENERATOR_VERSION,
        "api_key_configured": True,
        "base_url_is_external": True,
        "configured_cost_per_million_usd": {
            "input": settings.model_input_cost_per_million_usd,
            "output": settings.model_output_cost_per_million_usd,
        },
        "prompt_version": settings.prompt_version,
    }


def run_baseline(
    settings: Settings,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    validate_external_settings(settings)
    header = build_run_header(settings)
    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="memolens-day24-") as tmp:
        isolated_settings = make_isolated_settings(settings, Path(tmp))
        with TestClient(create_app(isolated_settings)) as client:
            health = client.post("/api/v1/providers/test")
            if health.status_code != 200:
                records.append(
                    {
                        "record_type": "provider_healthcheck",
                        "status": "failed",
                        "detail": safe_error_detail(health),
                    }
                )
            else:
                records.append(
                    {
                        "record_type": "provider_healthcheck",
                        "status": "passed",
                        "detail": {"status_code": health.status_code},
                    }
                )
                for case in CASES:
                    records.extend(run_case(client, case))
            usage = client.app.state.database.usage_summary()
    cold_latencies = [
        record["detail"]["provider_latency_ms"]
        for record in records
        if record.get("record_type") == "case"
        and record.get("attempt") == "cold"
        and record["status"] == "passed"
        and "provider_latency_ms" in record["detail"]
    ]
    failed = [record for record in records if record["status"] == "failed"]
    summary = {
        "record_type": "summary",
        "provider": settings.provider,
        "model": settings.model_id,
        "healthcheck_passed": records[0]["status"] == "passed",
        "case_count": sum(record.get("record_type") == "case" for record in records),
        "contract_passed": sum(record.get("status") == "passed" for record in records),
        "failed": len(failed),
        "failure_codes": sorted(
            {
                record.get("detail", {}).get("error_code")
                for record in failed
                if record.get("detail", {}).get("error_code")
            }
        ),
        "cold_provider_latency_ms": {
            "p50": round(median(cold_latencies), 3) if cold_latencies else None,
            "p95": round(percentile(cold_latencies, 0.95), 3)
            if cold_latencies
            else None,
        },
        "model_usage": usage,
        "semantic_quality": "not_evaluated_public_cards_are_contract_probes",
        "status": (
            "completed_external_provider_contract_baseline"
            if not failed
            else "completed_with_provider_failures"
        ),
    }
    return header, records, summary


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
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "eval" / "results" / "day24_external_provider.jsonl",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="send only generated public synthetic cards to the configured external Provider",
    )
    args = parser.parse_args()
    settings = Settings()
    validate_external_settings(settings)
    if not args.execute:
        print(
            json.dumps(
                {
                    "status": "preflight_passed",
                    "provider": settings.provider,
                    "model": settings.model_id,
                    "privacy": "synthetic_public_only",
                    "local_model_or_service": "not_used",
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    if args.output.exists():
        raise ValueError(f"refusing to overwrite existing result: {args.output}")
    header, records, summary = run_baseline(settings)
    write_jsonl_atomically(args.output, [header, *records, summary])
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
