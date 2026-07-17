import io

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.providers.base import GenerationResult
from app.providers.openai_compatible import (
    InvalidModelCitationError,
    InvalidModelResponseError,
    ProviderModelUnavailableError,
)
from app.schemas import Citation, VisualAnswer


class FailingProvider:
    provider_name = "failing_provider"
    model_id = "failing-model"

    def __init__(self, error):
        self.error = error

    async def answer(self, question, assets):
        raise self.error

    async def healthcheck(self):
        raise self.error


class UsageProvider:
    provider_name = "usage_provider"
    model_id = "usage-model"

    async def answer(self, question, assets):
        return GenerationResult(
            answer=VisualAnswer(
                answer="usage answer",
                confidence="high",
                citations=[Citation(asset_id=assets[0][0], evidence="visible evidence")],
            ),
            input_tokens=1000,
            output_tokens=500,
        )

    async def healthcheck(self):
        return None


def provider_http_error(status_code):
    request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
    response = httpx.Response(status_code, request=request)
    return httpx.HTTPStatusError("provider secret response", request=request, response=response)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_upload_resizes_and_deduplicates(client, jpeg_bytes):
    first = client.post("/api/v1/assets", files={"file": ("large.jpg", jpeg_bytes, "image/jpeg")})
    second = client.post("/api/v1/assets", files={"file": ("copy.jpg", jpeg_bytes, "image/jpeg")})
    assert first.status_code == 201
    assert first.json()["width"] == 1280
    assert first.json()["deduplicated"] is False
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["deduplicated"] is True


def test_rejects_damaged_image(client):
    response = client.post(
        "/api/v1/assets", files={"file": ("fake.jpg", b"not an image", "image/jpeg")}
    )
    assert response.status_code == 415
    assert response.json() == {
        "code": "unsupported_media_type",
        "message": "图片格式不受支持或文件已损坏",
        "retryable": False,
    }


def test_upload_limits_have_stable_error_envelopes(client):
    empty = client.post("/api/v1/assets", files={"file": ("empty.jpg", b"", "image/jpeg")})
    assert empty.status_code == 400
    assert empty.json()["code"] == "empty_upload"

    client.app.state.settings.max_upload_bytes = 3
    too_large = client.post("/api/v1/assets", files={"file": ("large.jpg", b"1234", "image/jpeg")})
    assert too_large.status_code == 413
    assert too_large.json()["code"] == "file_too_large"


def test_rejects_image_pixel_bomb_before_decode(client):
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), color=(1, 2, 3)).save(buffer, "PNG")
    client.app.state.settings.max_image_pixels = 100

    response = client.post(
        "/api/v1/assets",
        files={"file": ("large-pixels.png", buffer.getvalue(), "image/png")},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "image_too_large"


def test_upload_normalizes_windows_filename(client):
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), color=(1, 2, 3)).save(buffer, "JPEG")

    response = client.post(
        "/api/v1/assets",
        files={"file": (r"C:\\private\\photo.jpg", buffer.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 201
    assert response.json()["original_name"] == "photo.jpg"


def test_upload_removes_control_characters_from_filename(client):
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), color=(1, 2, 3)).save(buffer, "JPEG")

    response = client.post(
        "/api/v1/assets",
        files={"file": ("unsafe\r\nname.jpg", buffer.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 201
    assert response.json()["original_name"] == "unsafename.jpg"


def test_upload_assigns_configured_timezone_to_exif_time(client):
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[36867] = "2026:07:15 09:10:11"
    Image.new("RGB", (20, 20), color=(1, 2, 3)).save(buffer, "JPEG", exif=exif)

    response = client.post(
        "/api/v1/assets",
        files={"file": ("exif.jpg", buffer.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 201
    assert response.json()["captured_at"] == "2026-07-15T09:10:11+08:00"


def test_upload_reads_standard_nested_exif_datetime_original(client):
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif.get_ifd(34665)[36867] = "2026:07:15 10:20:30"
    Image.new("RGB", (20, 20), color=(3, 2, 1)).save(buffer, "JPEG", exif=exif)

    response = client.post(
        "/api/v1/assets",
        files={"file": ("nested-exif.jpg", buffer.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 201
    assert response.json()["captured_at"] == "2026-07-15T10:20:30+08:00"


def test_upload_processing_failure_removes_partial_files(client, monkeypatch):
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), color=(1, 2, 3)).save(buffer, "JPEG")

    def fail_save(*args, **kwargs):
        raise OSError("simulated processing failure")

    monkeypatch.setattr(Image.Image, "save", fail_save)
    response = client.post(
        "/api/v1/assets",
        files={"file": ("processing.jpg", buffer.getvalue(), "image/jpeg")},
    )

    asset_root = client.app.state.settings.data_dir / "assets"
    assert response.status_code == 500
    assert response.json() == {
        "code": "asset_processing_failed",
        "message": "图片处理失败，请稍后重试",
        "retryable": True,
    }
    assert not list(asset_root.rglob("*.*"))


def test_concurrent_duplicate_upload_returns_existing_asset_and_cleans_loser_files(
    client, jpeg_bytes, monkeypatch
):
    first = client.post("/api/v1/assets", files={"file": ("first.jpg", jpeg_bytes, "image/jpeg")})
    assert first.status_code == 201
    asset_root = client.app.state.settings.data_dir / "assets"
    files_before = sorted(path.name for path in asset_root.rglob("*.*"))

    monkeypatch.setattr(client.app.state.database, "get_asset_by_hash", lambda _: None)
    duplicate = client.post(
        "/api/v1/assets", files={"file": ("racing-copy.jpg", jpeg_bytes, "image/jpeg")}
    )

    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == first.json()["id"]
    assert duplicate.json()["deduplicated"] is True
    assert sorted(path.name for path in asset_root.rglob("*.*")) == files_before


def test_request_validation_uses_client_error_contract(client):
    response = client.post("/api/v1/qa", json={"question": "", "asset_ids": []})

    assert response.status_code == 422
    assert response.json() == {
        "code": "invalid_request",
        "message": "请求参数格式或取值无效",
        "retryable": False,
    }


def test_request_validation_rejects_whitespace_only_question_and_identifiers(client):
    question = client.post("/api/v1/qa", json={"question": "   ", "asset_ids": ["asset"]})
    identifier = client.post("/api/v1/qa", json={"question": "what", "asset_ids": ["  "]})

    assert question.status_code == 422
    assert identifier.status_code == 422
    assert question.json()["code"] == "invalid_request"
    assert identifier.json()["code"] == "invalid_request"


def test_unexpected_errors_keep_the_stable_error_contract(client, monkeypatch):
    def fail_usage_summary():
        raise RuntimeError("private internal detail")

    monkeypatch.setattr(client.app.state.database, "usage_summary", fail_usage_summary)
    with TestClient(client.app, raise_server_exceptions=False) as safe_client:
        response = safe_client.get("/api/v1/usage/summary")

    assert response.status_code == 500
    assert response.json() == {
        "code": "internal_error",
        "message": "服务内部错误，请稍后重试",
        "retryable": True,
    }
    assert "private internal detail" not in response.text


def test_missing_asset_uses_client_error_contract(client):
    response = client.get("/api/v1/assets/missing")

    assert response.status_code == 404
    assert response.json() == {
        "code": "asset_not_found",
        "message": "素材不存在",
        "retryable": False,
    }


def test_visual_qa_has_citations_and_cache(client, upload_asset):
    payload = {"question": "图中有什么？", "asset_ids": [upload_asset["id"]]}
    first = client.post("/api/v1/qa", json=payload)
    second = client.post("/api/v1/qa", json=payload)
    assert first.status_code == 200
    assert first.json()["cached"] is False
    assert first.json()["citations"][0]["asset_id"] == upload_asset["id"]
    assert second.status_code == 200
    assert second.json()["cached"] is True

    usage = client.get("/api/v1/usage/summary").json()
    assert usage["call_count"] == 2
    assert usage["cache_hits"] == 1


def test_multi_image_qa_cites_every_asset_and_records_count(client, upload_asset):
    buffer = io.BytesIO()
    Image.new("RGB", (320, 240), color=(220, 80, 30)).save(buffer, "JPEG")
    second_upload = client.post(
        "/api/v1/assets",
        files={"file": ("second.jpg", buffer.getvalue(), "image/jpeg")},
    )
    assert second_upload.status_code == 201
    asset_ids = [upload_asset["id"], second_upload.json()["id"]]

    response = client.post(
        "/api/v1/qa",
        json={"question": "比较两张图片", "asset_ids": asset_ids},
    )
    assert response.status_code == 200
    assert {item["asset_id"] for item in response.json()["citations"]} == set(asset_ids)

    with client.app.state.database.connect() as connection:
        row = connection.execute(
            "SELECT asset_count, status FROM model_calls ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert row["asset_count"] == 2
    assert row["status"] == "succeeded"


def test_usage_cost_estimation_uses_configured_token_prices(client, upload_asset):
    client.app.state.provider = UsageProvider()
    client.app.state.settings.model_input_cost_per_million_usd = 1.0
    client.app.state.settings.model_output_cost_per_million_usd = 2.0

    response = client.post(
        "/api/v1/qa",
        json={"question": "cost-test", "asset_ids": [upload_asset["id"]]},
    )
    assert response.status_code == 200

    with client.app.state.database.connect() as connection:
        row = connection.execute(
            """
            SELECT input_tokens, output_tokens, estimated_cost_usd
            FROM model_calls ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
    assert row["input_tokens"] == 1000
    assert row["output_tokens"] == 500
    assert row["estimated_cost_usd"] == pytest.approx(0.002)


def test_visual_qa_rejects_unknown_asset(client):
    response = client.post(
        "/api/v1/qa", json={"question": "图中有什么？", "asset_ids": ["missing"]}
    )
    assert response.status_code == 404
    assert response.json() == {
        "code": "asset_not_found",
        "message": "素材不存在：missing",
        "retryable": False,
    }


def test_mock_provider_healthcheck(client):
    response = client.post("/api/v1/providers/test")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_invalid_model_citation_uses_evidence_neutral_message(client, upload_asset):
    client.app.state.provider = FailingProvider(InvalidModelCitationError("secret citation"))

    response = client.post(
        "/api/v1/qa", json={"question": "图中有什么？", "asset_ids": [upload_asset["id"]]}
    )

    assert response.status_code == 502
    assert response.json()["message"] == "模型返回了无效的证据引用"


@pytest.mark.parametrize(
    ("error", "status_code", "code", "retryable"),
    [
        (httpx.ReadTimeout("secret timeout"), 504, "provider_timeout", True),
        (httpx.ConnectError("secret host"), 503, "provider_unavailable", True),
        (provider_http_error(401), 502, "provider_auth_failed", False),
        (provider_http_error(429), 429, "provider_rate_limited", True),
        (provider_http_error(503), 503, "provider_unavailable", True),
        (InvalidModelResponseError("secret malformed body"), 502, "invalid_model_response", True),
        (InvalidModelCitationError("secret asset id"), 502, "invalid_model_citation", True),
        (
            ProviderModelUnavailableError("secret model"),
            409,
            "provider_model_unavailable",
            False,
        ),
    ],
)
def test_provider_error_mapping(client, upload_asset, error, status_code, code, retryable):
    client.app.state.provider = FailingProvider(error)
    response = client.post(
        "/api/v1/qa",
        json={"question": f"failure-{code}", "asset_ids": [upload_asset["id"]]},
    )
    assert response.status_code == status_code
    assert response.json() == {
        "code": code,
        "message": response.json()["message"],
        "retryable": retryable,
    }
    serialized = response.text.lower()
    assert "secret" not in serialized
    assert "traceback" not in serialized

    with client.app.state.database.connect() as connection:
        row = connection.execute(
            "SELECT status, error_code FROM model_calls ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert row["status"] == "failed"
    assert row["error_code"] == code


def test_provider_healthcheck_uses_error_mapping(client):
    client.app.state.provider = FailingProvider(httpx.ReadTimeout("secret timeout"))
    response = client.post("/api/v1/providers/test")
    assert response.status_code == 504
    assert response.json()["code"] == "provider_timeout"


def test_provider_healthcheck_recognizes_wrong_key_without_leaking_it(client):
    client.app.state.provider = FailingProvider(provider_http_error(401))

    response = client.post("/api/v1/providers/test")

    assert response.status_code == 502
    assert response.json() == {
        "code": "provider_auth_failed",
        "message": "模型服务鉴权失败",
        "retryable": False,
    }
    assert "secret" not in response.text.lower()
