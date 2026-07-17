import io
import json
import logging
from datetime import UTC, datetime

import httpx
import pytest
from PIL import Image

from app.domain import EventCreate, EventExtractionOutput
from app.prompts import get_event_extraction_prompt
from app.providers.base import EventAssetInput, EventExtractionResult
from app.providers.openai_compatible import (
    InvalidModelCitationError,
    InvalidModelResponseError,
    OpenAICompatibleClient,
)


def upload_images(client, count: int) -> list[str]:
    asset_ids = []
    for index in range(count):
        buffer = io.BytesIO()
        Image.new(
            "RGB",
            (120 + index, 100 + index),
            color=(20 + index * 15, 80, 160),
        ).save(buffer, "JPEG")
        response = client.post(
            "/api/v1/assets",
            files={"file": (f"event-{index}.jpg", buffer.getvalue(), "image/jpeg")},
        )
        assert response.status_code == 201
        asset_ids.append(response.json()["id"])
    return asset_ids


def valid_event_payload(source_ids: list[str]) -> dict:
    return {
        "events": [
            {
                "start_time": None,
                "end_time": None,
                "source_ids": source_ids,
                "place_text": None,
                "people": [],
                "activity": "观察桌面上的水果",
                "visible_facts": ["桌面上放着橙色水果"],
                "uncertain_claims": ["无法确认水果的具体品种"],
                "tags": ["水果", "桌面"],
                "confidence": 0.86,
            }
        ],
        "insufficient_evidence": False,
        "uncertainty": None,
    }


def provider_assets(tmp_path, count: int = 3) -> list[EventAssetInput]:
    assets = []
    for index in range(count):
        image_path = tmp_path / f"image-{index}.jpg"
        Image.new("RGB", (8, 8), color=(index * 30, 80, 120)).save(image_path)
        assets.append(
            EventAssetInput(
                asset_id=f"asset_{index}",
                path=image_path,
                position=index,
                captured_at=datetime(2026, 7, 11, 8 + index, tzinfo=UTC),
            )
        )
    return assets


def provider_client() -> OpenAICompatibleClient:
    return OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="minicpm-v",
        timeout_seconds=10,
        max_output_tokens=800,
    )


def test_event_extraction_v2_has_explicit_repair_contract():
    prompt = get_event_extraction_prompt("event_extraction_v2")

    assert prompt.version == "event_extraction_v2"
    assert "0 到 1" in prompt.repair
    assert "禁止 unknown" in prompt.repair
    assert "insufficient_evidence=false" in prompt.repair
    assert "优先合并为一个简洁 Event" in prompt.repair


def test_event_extraction_v3_has_bounded_evidence_recheck_contract():
    prompt = get_event_extraction_prompt("event_extraction_v3")

    assert prompt.version == "event_extraction_v3"
    assert prompt.evidence_recheck is not None
    assert "逐张重新观察" in prompt.evidence_recheck
    assert "分别生成简洁 Event" in prompt.evidence_recheck
    assert "不得编造" in prompt.evidence_recheck
    assert "修复时还必须重新检查证据充分性" in prompt.repair
    assert "分别生成简洁 Event" in prompt.repair


def test_event_extraction_v4_uses_short_source_refs():
    prompt = get_event_extraction_prompt("event_extraction_v4")

    assert prompt.version == "event_extraction_v4"
    assert "src_1" in prompt.system
    assert "短 source_ref" in prompt.system
    assert "src_1" in prompt.repair


def test_event_extraction_v5_has_grounded_fallback_contract():
    prompt = get_event_extraction_prompt("event_extraction_v5")

    assert prompt.version == "event_extraction_v5"
    assert prompt.grounded_fallback is not None
    assert "不要生成 Event" in prompt.grounded_fallback
    assert "citations 至少一项" in prompt.grounded_fallback
    assert "直接可见" in prompt.grounded_fallback


def test_event_extraction_v6_has_sequence_and_grouping_quality_contract():
    prompt = get_event_extraction_prompt("event_extraction_v6")

    assert prompt.version == "event_extraction_v6"
    assert prompt.grounded_fallback is not None
    for contract in (prompt.system, prompt.repair, prompt.grounded_fallback):
        assert "输入顺序只是素材传入顺序" in contract
        assert "物体类别相同不代表属于同一次事件" in contract
        assert "主题相似性时，必须拆成独立 Event" in contract
        assert "菜单写成已经点餐" in contract


def test_event_extraction_v7_has_structured_sequence_evidence_contract():
    prompt = get_event_extraction_prompt("event_extraction_v7")

    assert prompt.version == "event_extraction_v7"
    assert prompt.grounded_fallback is not None
    assert '"sequence_edges"' in prompt.system
    assert "captured_at | visual_state_transition" in prompt.system
    assert "输入位置、文件名、常见制作流程和模型常识" in prompt.system
    assert "可以只表达局部顺序" in prompt.repair


@pytest.mark.parametrize("count", [3, 8])
def test_mock_extracts_and_persists_event_with_ordered_sources(client, count):
    asset_ids = upload_images(client, count)

    response = client.post("/api/v1/events/extract", json={"asset_ids": asset_ids})

    assert response.status_code == 200
    body = response.json()
    assert body["prompt_version"] == "event_extraction_v7"
    assert body["extraction_strategy"] == "direct_event"
    assert body["insufficient_evidence"] is False
    assert len(body["events"]) == 1
    assert body["events"][0]["source_ids"] == asset_ids
    assert body["events"][0]["visible_facts"]
    assert body["events"][0]["uncertain_claims"]
    assert body["events"][0]["sequence_edges"] == []

    with client.app.state.database.connect() as connection:
        positions = connection.execute(
            "SELECT asset_id, position FROM event_assets ORDER BY position"
        ).fetchall()
        model_call = connection.execute(
            "SELECT asset_count, status FROM model_calls ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert [(row["asset_id"], row["position"]) for row in positions] == list(
        zip(asset_ids, range(count), strict=True)
    )
    assert model_call["asset_count"] == count
    assert model_call["status"] == "succeeded"


@pytest.mark.parametrize("count", [2, 9])
def test_event_extraction_requires_three_to_eight_assets(client, count):
    asset_ids = upload_images(client, count)
    response = client.post("/api/v1/events/extract", json={"asset_ids": asset_ids})
    assert response.status_code == 422


def test_event_extraction_rejects_duplicate_assets(client):
    asset_ids = upload_images(client, 3)
    response = client.post(
        "/api/v1/events/extract",
        json={"asset_ids": [asset_ids[0], asset_ids[1], asset_ids[0]]},
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("error", "expected_code"),
    [
        (InvalidModelResponseError("secret malformed event"), "invalid_model_response"),
        (InvalidModelCitationError("secret unknown asset"), "invalid_model_citation"),
    ],
)
def test_event_extraction_uses_stable_provider_error_mapping(client, error, expected_code):
    class FailingEventProvider:
        provider_name = "event_failure"
        model_id = "event-failure-model"

        async def extract_events(self, assets, prompt):
            raise error

    client.app.state.provider = FailingEventProvider()
    asset_ids = upload_images(client, 3)

    response = client.post("/api/v1/events/extract", json={"asset_ids": asset_ids})

    assert response.status_code == 502
    assert response.json()["code"] == expected_code
    assert response.json()["retryable"] is True
    assert "secret" not in response.text.lower()
    with client.app.state.database.connect() as connection:
        call = connection.execute(
            "SELECT status, error_code FROM model_calls ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert call["status"] == "failed"
    assert call["error_code"] == expected_code


def test_service_rejects_unknown_asset_from_custom_provider_before_persistence(client):
    class InvalidCitationProvider:
        provider_name = "custom"
        model_id = "custom-model"

        async def extract_events(self, assets, prompt):
            return EventExtractionResult(
                output=EventExtractionOutput(
                    events=[
                        EventCreate(
                            source_ids=["asset_outside_request"],
                            activity="错误引用",
                            visible_facts=["测试"],
                            confidence=0.5,
                        )
                    ]
                )
            )

    client.app.state.provider = InvalidCitationProvider()
    asset_ids = upload_images(client, 3)

    response = client.post("/api/v1/events/extract", json={"asset_ids": asset_ids})

    assert response.status_code == 502
    assert response.json()["code"] == "invalid_model_citation"
    assert client.app.state.database.list_events() == []


@pytest.mark.asyncio
async def test_provider_preserves_input_order_and_captured_time(tmp_path, monkeypatch):
    assets = provider_assets(tmp_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                valid_event_payload([asset.asset_id for asset in assets])
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v1")
    )

    text_items = [
        item["text"]
        for item in payloads[0]["messages"][1]["content"]
        if item["type"] == "text" and "asset_id:" in item["text"]
    ]
    assert [f"asset_id: asset_{index}" in text for index, text in enumerate(text_items)] == [
        True,
        True,
        True,
    ]
    assert "captured_at: 2026-07-11T08:00:00+00:00" in text_items[0]
    assert "source_ref: src_1" in text_items[0]
    assert result.output.events[0].source_ids == ["asset_0", "asset_1", "asset_2"]
    assert result.output.events[0].visible_facts == ["桌面上放着橙色水果"]
    assert result.output.events[0].uncertain_claims == ["无法确认水果的具体品种"]


@pytest.mark.asyncio
async def test_event_extraction_v7_builds_total_order_from_distinct_captured_times(
    tmp_path, monkeypatch
):
    assets = provider_assets(tmp_path)
    payload = valid_event_payload(["src_1", "src_2", "src_3"])
    payload["events"][0]["visible_facts"] = ["状态一", "状态二", "状态三"]

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v7")
    )

    event = result.output.events[0]
    assert [
        (edge.before_source_id, edge.after_source_id, edge.basis) for edge in event.sequence_edges
    ] == [
        ("asset_0", "asset_1", "captured_at"),
        ("asset_1", "asset_2", "captured_at"),
    ]
    assert not any("顺序未经" in claim for claim in event.uncertain_claims)


@pytest.mark.asyncio
async def test_event_extraction_v7_maps_visual_sequence_edge_refs(tmp_path, monkeypatch):
    assets = provider_assets(tmp_path)
    payload = valid_event_payload(["src_1", "src_2", "src_3"])
    payload["events"][0]["sequence_edges"] = [
        {
            "before_source_id": "src_2",
            "after_source_id": "src_3",
            "basis": "visual_state_transition",
            "evidence": "前一画面向同一杯子倒入浅色液体；后一画面同一杯子已经包含浅色液体",
        }
    ]

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v7")
    )

    edge = result.output.events[0].sequence_edges[0]
    assert edge.before_source_id == "asset_1"
    assert edge.after_source_id == "asset_2"
    assert edge.basis == "visual_state_transition"


@pytest.mark.asyncio
async def test_event_extraction_v7_drops_process_knowledge_disguised_as_visual_edge(
    tmp_path, monkeypatch
):
    assets = [
        EventAssetInput(
            asset_id=asset.asset_id,
            path=asset.path,
            position=asset.position,
            captured_at=None,
        )
        for asset in provider_assets(tmp_path)
    ]
    payload = valid_event_payload(["src_1", "src_2", "src_3"])
    payload["events"][0]["visible_facts"] = ["菜单在桌面上", "桌面上有饮品"]
    payload["events"][0]["sequence_edges"] = [
        {
            "before_source_id": "src_1",
            "after_source_id": "src_2",
            "basis": "visual_state_transition",
            "evidence": "菜单出现在饮品之前，表明先查看菜单后饮品上桌",
        }
    ]

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v7")
    )

    event = result.output.events[0]
    assert event.sequence_edges == []
    assert "多图事实的发生顺序未经时间或状态转换证据确认" in event.uncertain_claims


@pytest.mark.asyncio
async def test_event_extraction_maps_short_source_refs_and_drops_unknown_siblings(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    payload = valid_event_payload(["src_2", "src_1", "asset_3", "unmapped_ref"])
    payload["events"].append(
        {
            **payload["events"][0],
            "source_ids": ["totally_unknown"],
            "activity": "无法关联证据的候选事件",
        }
    )

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v4")
    )

    assert len(result.output.events) == 1
    assert result.output.events[0].source_ids == ["asset_0", "asset_1", "asset_2"]
    assert "aliases_mapped=3" in caplog.text
    assert "unknown_sources_dropped=1" in caplog.text
    assert "events_dropped=1" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_v6_splits_topic_only_multi_image_aggregation(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path, count=4)
    payload = valid_event_payload(["src_1", "src_2", "src_3", "src_4"])
    payload["events"][0].update(
        {
            "activity": "展示柑橘类水果及其不同状态",
            "place_text": None,
            "people": [],
            "visible_facts": [
                "完整橙色柑橘果实",
                "部分剥开的柑橘果肉",
                "多个完整柑橘置于盘中",
                "带绿叶的青色柑橘果实",
            ],
            "uncertain_claims": ["图片可能用于产品目录"],
            "confidence": 0.9,
        }
    )

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v6")
    )

    assert [event.source_ids for event in result.output.events] == [
        ["asset_0"],
        ["asset_1"],
        ["asset_2"],
        ["asset_3"],
    ]
    assert [event.visible_facts for event in result.output.events] == [
        [fact] for fact in payload["events"][0]["visible_facts"]
    ]
    assert all(event.confidence == 0.6 for event in result.output.events)
    assert "topic_aggregations_split=1" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_v6_downgrades_activity_repeated_only_as_uncertain(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    payload = valid_event_payload(["src_1", "src_2", "src_3"])
    payload["events"][0].update(
        {
            "activity": "查看菜单并点单",
            "visible_facts": ["桌上有饮品菜单", "桌上有一个玻璃杯"],
            "uncertain_claims": ["无法确认是否实际点单"],
            "tags": ["菜单", "点单"],
            "confidence": 0.8,
        }
    )

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v6")
    )

    event = result.output.events[0]
    assert event.activity == "桌上有饮品菜单；桌上有一个玻璃杯"
    assert event.tags == ["菜单"]
    assert event.confidence == 0.6
    assert "多图事实的发生顺序未经时间或状态转换证据确认" in event.uncertain_claims
    assert "unsupported_activities_downgraded=1" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_v6_fallback_requires_and_preserves_all_input_sources(
    tmp_path, monkeypatch
):
    assets = provider_assets(tmp_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        if attempts == 1:
            content = json.dumps(valid_event_payload(["src_1", "src_2"]))
        else:
            content = json.dumps(
                {
                    "answer": "多张图片记录了饮品环境中的可见内容",
                    "confidence": "medium",
                    "citations": [
                        {"asset_id": "src_1", "evidence": "桌上有菜单"},
                        {"asset_id": "src_2", "evidence": "桌上有饮品"},
                        {"asset_id": "src_3", "evidence": "画面中有舞台和乐器"},
                    ],
                    "uncertainty": "无法确认三张图片属于同一时刻",
                }
            )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v6")
    )

    assert attempts == 2
    assert result.extraction_strategy == "grounded_fallback"
    event = result.output.events[0]
    assert event.source_ids == ["asset_0", "asset_1", "asset_2"]
    assert any("发生顺序无法仅凭素材输入顺序确认" in claim for claim in event.uncertain_claims)


@pytest.mark.asyncio
async def test_event_extraction_v7_fallback_removes_contradictory_local_order_claim(
    tmp_path, monkeypatch
):
    assets = [
        EventAssetInput(
            asset_id=asset.asset_id,
            path=asset.path,
            position=asset.position,
            captured_at=None,
        )
        for asset in provider_assets(tmp_path)
    ]
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        if attempts == 1:
            content = json.dumps({"events": []})
        else:
            content = json.dumps(
                {
                    "answer": "三张图片分别记录菜单、饮品和舞台",
                    "confidence": "medium",
                    "citations": [
                        {"asset_id": "src_1", "evidence": "桌上有菜单"},
                        {"asset_id": "src_2", "evidence": "桌上有饮品"},
                        {"asset_id": "src_3", "evidence": "画面中有舞台"},
                    ],
                    "uncertainty": ("无法确认菜单与饮品的先后顺序，仅能确定饮品出现在菜单之后。"),
                }
            )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v7")
    )

    event = result.output.events[0]
    assert "无法确认菜单与饮品的先后顺序" in event.uncertain_claims
    assert not any("饮品出现在菜单之后" in claim for claim in event.uncertain_claims)


@pytest.mark.asyncio
async def test_event_extraction_v5_uses_grounded_fallback_after_invalid_event_json(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        if len(payloads) == 1:
            content = json.dumps({"events": []})
            usage = {"prompt_tokens": 100, "completion_tokens": 6}
        else:
            content = json.dumps(
                {
                    "answer": "准备并制作咖啡饮品",
                    "confidence": "high",
                    "citations": [
                        {"asset_id": "src_1", "evidence": "画面中可见咖啡豆和研磨设备"},
                        {"asset_id": "src_3", "evidence": "画面中有人向拉花缸倒入液体"},
                    ],
                    "uncertainty": "无法确认所有图片是否属于同一次制作",
                }
            )
            usage = {"prompt_tokens": 150, "completion_tokens": 40}
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}], "usage": usage},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v5")
    )

    assert len(payloads) == 2
    assert len(payloads[1]["messages"]) == 2
    assert "不要生成 Event" in payloads[1]["messages"][0]["content"]
    assert result.extraction_strategy == "grounded_fallback"
    assert result.input_tokens == 250
    assert result.output_tokens == 46
    assert len(result.output.events) == 1
    event = result.output.events[0]
    assert event.source_ids == ["asset_0", "asset_2"]
    assert event.activity == "准备并制作咖啡饮品"
    assert event.visible_facts == [
        "画面中可见咖啡豆和研磨设备",
        "画面中有人向拉花缸倒入液体",
    ]
    assert event.uncertain_claims == ["无法确认所有图片是否属于同一次制作"]
    assert event.confidence == 0.9
    assert "selected=grounded_fallback" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_v5_falls_back_after_explicit_refusal(tmp_path, monkeypatch):
    assets = provider_assets(tmp_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        if attempts == 1:
            content = json.dumps(
                {
                    "events": [],
                    "insufficient_evidence": True,
                    "uncertainty": "无法辨识",
                }
            )
        else:
            content = json.dumps(
                {
                    "answer": "操作咖啡设备",
                    "confidence": "medium",
                    "citations": [{"asset_id": "src_2", "evidence": "双手正在操作咖啡机"}],
                    "uncertainty": None,
                }
            )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v5")
    )

    assert attempts == 2
    assert result.extraction_strategy == "grounded_fallback"
    assert result.output.events[0].source_ids == ["asset_1"]
    assert result.output.events[0].confidence == 0.6


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fallback_content", "expected_error"),
    [
        ("not-json", InvalidModelResponseError),
        (
            json.dumps(
                {
                    "answer": "描述",
                    "confidence": "low",
                    "citations": [{"asset_id": "unknown", "evidence": "无法关联的证据"}],
                    "uncertainty": None,
                }
            ),
            InvalidModelCitationError,
        ),
    ],
)
async def test_event_extraction_v5_fallback_fails_after_two_calls(
    tmp_path, monkeypatch, fallback_content, expected_error
):
    assets = provider_assets(tmp_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        content = json.dumps({"events": []}) if attempts == 1 else fallback_content
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    with pytest.raises(expected_error):
        await provider_client().extract_events(
            assets, get_event_extraction_prompt("event_extraction_v5")
        )
    assert attempts == 2


@pytest.mark.asyncio
async def test_event_extraction_repairs_invalid_json_once_and_accumulates_usage(
    tmp_path, monkeypatch
):
    assets = provider_assets(tmp_path)
    attempts = 0
    payloads = []

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        content = "invalid-json"
        usage = {"prompt_tokens": 100, "completion_tokens": 10}
        if attempts == 2:
            content = json.dumps(valid_event_payload(["asset_0", "asset_1"]))
            usage = {"prompt_tokens": 150, "completion_tokens": 20}
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}], "usage": usage},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v1")
    )

    assert attempts == 2
    assert payloads[1]["messages"][-2]["role"] == "assistant"
    assert "visible_facts" in payloads[1]["messages"][-1]["content"]
    assert result.input_tokens == 250
    assert result.output_tokens == 30


@pytest.mark.asyncio
async def test_event_extraction_rejects_reference_outside_input_after_one_retry(
    tmp_path, monkeypatch
):
    assets = provider_assets(tmp_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(valid_event_payload(["asset_outside_input"]))
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    with pytest.raises(InvalidModelCitationError):
        await provider_client().extract_events(
            assets, get_event_extraction_prompt("event_extraction_v1")
        )
    assert attempts == 2


@pytest.mark.asyncio
async def test_event_extraction_accepts_explicit_insufficient_evidence(tmp_path, monkeypatch):
    assets = provider_assets(tmp_path)

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "events": [],
                                    "insufficient_evidence": True,
                                    "uncertainty": "图片内容不可辨认",
                                }
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v1")
    )
    assert result.output.insufficient_evidence is True
    assert result.output.events == []
    assert result.output.uncertainty == "图片内容不可辨认"


@pytest.mark.asyncio
async def test_event_extraction_rechecks_valid_refusal_and_recovers_events(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        if len(payloads) == 1:
            content = json.dumps(
                {
                    "events": [],
                    "insufficient_evidence": True,
                    "uncertainty": "无法确认场景",
                }
            )
            usage = {"prompt_tokens": 100, "completion_tokens": 10}
        else:
            content = json.dumps(valid_event_payload(["asset_0", "asset_1", "asset_2"]))
            usage = {"prompt_tokens": 150, "completion_tokens": 20}
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}], "usage": usage},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v3")
    )

    assert len(payloads) == 2
    assert "逐张重新观察" in payloads[1]["messages"][-1]["content"]
    assert result.output.insufficient_evidence is False
    assert len(result.output.events) == 1
    assert result.input_tokens == 250
    assert result.output_tokens == 30
    assert "outcome=events_recovered" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_v3_schema_repair_also_rechecks_evidence(tmp_path, monkeypatch):
    assets = provider_assets(tmp_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        if len(payloads) == 1:
            content = json.dumps({"events": []})
        else:
            content = json.dumps(valid_event_payload(["asset_0", "asset_1", "asset_2"]))
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v3")
    )

    assert len(payloads) == 2
    repair_message = payloads[1]["messages"][-1]["content"]
    assert "修复时还必须重新检查证据充分性" in repair_message
    assert "分别生成简洁 Event" in repair_message
    assert result.output.insufficient_evidence is False
    assert len(result.output.events) == 1


@pytest.mark.asyncio
async def test_event_extraction_rechecks_once_then_keeps_supported_refusal(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "events": [],
                                    "insufficient_evidence": True,
                                    "uncertainty": "所有图片都无法辨认",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v3")
    )

    assert attempts == 2
    assert result.output.insufficient_evidence is True
    assert result.input_tokens == 20
    assert result.output_tokens == 10
    assert "outcome=still_insufficient" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_invalid_recheck_falls_back_to_original_refusal(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        if attempts == 1:
            content = json.dumps(
                {
                    "events": [],
                    "insufficient_evidence": True,
                    "uncertainty": "无法确认场景",
                }
            )
        else:
            content = json.dumps(
                {
                    "events": ["invalid event"],
                    "insufficient_evidence": False,
                    "uncertainty": None,
                }
            )
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v3")
    )

    assert attempts == 2
    assert result.output.insufficient_evidence is True
    assert result.output.uncertainty == "无法确认场景"
    assert result.input_tokens == 20
    assert result.output_tokens == 10
    assert "outcome=invalid_fallback" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_logs_safe_diagnostics_after_failed_repair(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {
                            "content": json.dumps(
                                {
                                    **valid_event_payload(["asset_0"]),
                                    "events": [
                                        {
                                            **valid_event_payload(["asset_0"])["events"][0],
                                            "activity": "secret personal activity",
                                            "confidence": "high",
                                        }
                                    ],
                                }
                            )
                        },
                    }
                ],
                "usage": {"completion_tokens": 800},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    with pytest.raises(InvalidModelResponseError):
        await provider_client().extract_events(
            assets, get_event_extraction_prompt("event_extraction_v1")
        )

    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 2
    assert "attempt=initial" in messages[0]
    assert "attempt=repair" in messages[1]
    assert "failure=schema_validation" in messages[0]
    assert "finish_reason=length" in messages[0]
    assert "completion_tokens=800" in messages[0]
    assert "events.0.confidence" in messages[0]
    assert "secret personal activity" not in caplog.text
    assert "events.0.confidence" in payloads[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_event_extraction_normalizes_only_missing_confidence(tmp_path, monkeypatch, caplog):
    assets = provider_assets(tmp_path)
    attempts = 0
    payload = valid_event_payload([asset.asset_id for asset in assets])
    payload["events"][0].pop("confidence")

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(payload)},
                    }
                ],
                "usage": {"completion_tokens": 100},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v2")
    )

    assert attempts == 1
    assert result.output.events[0].confidence == 0.0
    assert "applied=missing_confidence" in caplog.text
    assert "default=0.0" in caplog.text


@pytest.mark.asyncio
async def test_event_extraction_normalizes_string_lists_and_drops_invalid_siblings(
    tmp_path, monkeypatch, caplog
):
    assets = provider_assets(tmp_path)
    event = valid_event_payload([asset.asset_id for asset in assets])["events"][0]
    event.pop("confidence")
    event["visible_facts"] = "画面中有人操作咖啡设备"
    payload = {
        "events": [event, {"uncertainty": "not an event"}],
        "insufficient_evidence": False,
        "uncertainty": None,
    }
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    caplog.set_level(logging.WARNING, logger="app.providers.openai_compatible")

    result = await provider_client().extract_events(
        assets, get_event_extraction_prompt("event_extraction_v3")
    )

    assert attempts == 1
    assert len(result.output.events) == 1
    assert result.output.events[0].visible_facts == ["画面中有人操作咖啡设备"]
    assert result.output.events[0].confidence == 0.0
    assert "applied=string_to_list count=1" in caplog.text
    assert "applied=drop_invalid_event_candidates dropped=1 kept=1" in caplog.text
