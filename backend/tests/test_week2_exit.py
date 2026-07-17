import io
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from app.domain import EventCreate, EventRecord, EventSequenceEdge
from app.prompts import get_diary_writing_prompt
from app.providers.openai_compatible import OpenAICompatibleClient


def _timestamped_jpeg(index: int, captured_at: datetime) -> bytes:
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[36867] = captured_at.strftime("%Y:%m:%d %H:%M:%S")
    Image.new(
        "RGB",
        (320 + index, 240 + index),
        color=(30 + index * 20, 80, 150),
    ).save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def test_eight_timestamped_photos_generate_total_event_order_and_cited_diary(client):
    start = datetime(2026, 7, 15, 8, 0, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
    asset_by_time: dict[datetime, str] = {}
    upload_order: list[str] = []

    # Reverse upload order deliberately: request position must never be mistaken
    # for occurrence order.
    for index in reversed(range(8)):
        captured_at = start + timedelta(minutes=index * 5)
        response = client.post(
            "/api/v1/assets",
            files={
                "file": (
                    f"week2-exit-{index}.jpg",
                    _timestamped_jpeg(index, captured_at),
                    "image/jpeg",
                )
            },
        )
        assert response.status_code == 201
        asset_id = response.json()["id"]
        assert response.json()["captured_at"] == captured_at.isoformat()
        asset_by_time[captured_at] = asset_id
        upload_order.append(asset_id)

    extracted = client.post(
        "/api/v1/events/extract",
        json={"asset_ids": upload_order},
    )

    assert extracted.status_code == 200
    event = extracted.json()["events"][0]
    chronological_ids = [asset_by_time[start + timedelta(minutes=index * 5)] for index in range(8)]
    assert event["source_ids"] == upload_order
    assert [
        (edge["before_source_id"], edge["after_source_id"], edge["basis"])
        for edge in event["sequence_edges"]
    ] == [
        (before_id, after_id, "captured_at")
        for before_id, after_id in zip(chronological_ids, chronological_ids[1:], strict=False)
    ]
    assert len(event["sequence_edges"]) == 7

    timeline = client.post(
        "/api/v1/events/timeline",
        json={"event_ids": [event["id"]]},
    )
    assert timeline.status_code == 200
    assert timeline.json()["events"][0]["sequence_edges"] == event["sequence_edges"]

    generated = client.post(
        "/api/v1/diaries/generate",
        json={"event_ids": [event["id"]], "style": "natural"},
    )
    assert generated.status_code == 200
    diary = generated.json()["diary"]
    assert diary["paragraphs"][0]["event_ids"] == [event["id"]]
    assert diary["paragraphs"][0]["source_ids"] == upload_order
    assert set(diary["paragraphs"][0]["source_ids"]) == set(chronological_ids)


@pytest.mark.asyncio
async def test_diary_writer_accepts_order_words_for_a_verified_total_sequence(monkeypatch):
    source_ids = [f"asset_step_{index}" for index in range(8)]
    event = EventRecord.model_validate(
        EventCreate(
            source_ids=source_ids,
            activity="记录八个连续状态",
            visible_facts=[f"素材显示状态 {index}" for index in range(8)],
            sequence_edges=[
                EventSequenceEdge(
                    before_source_id=before_id,
                    after_source_id=after_id,
                    basis="captured_at",
                    evidence=f"captured_at step {index} < step {index + 1}",
                )
                for index, (before_id, after_id) in enumerate(
                    zip(source_ids, source_ids[1:], strict=False)
                )
            ],
            tags=["week2-exit"],
            confidence=0.9,
        ).model_dump()
        | {
            "id": "evt_week2_exit",
            "created_at": "2026-07-15T08:00:00Z",
            "updated_at": "2026-07-15T08:00:00Z",
        }
    )
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    attempts = 0

    async def fake_post(payload):
        nonlocal attempts
        attempts += 1
        content = {
            "title": "八张照片的记录",
            "paragraphs": [
                {
                    "text": "先记录第一个状态，接着观察后续变化，最后到达第八个状态。",
                    "event_refs": [1],
                }
            ],
            "conflicts": [],
        }
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.write_diary(
        [event],
        None,
        get_diary_writing_prompt("natural"),
    )

    assert attempts == 1
    assert result.output.paragraphs[0].event_refs == [1]
    assert "先记录" in result.output.paragraphs[0].text
    assert "最后" in result.output.paragraphs[0].text
