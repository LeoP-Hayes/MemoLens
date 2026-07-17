import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from app.domain import (
    DiaryCreate,
    DiaryParagraphCreate,
    DiaryStyle,
    EventCreate,
    EventRecord,
    MemoryAnswerDraft,
)
from app.prompts import get_memory_answer_prompt
from app.providers.base import MemoryAnswerResult, MemoryContextInput
from app.providers.mock import MockClient
from app.providers.openai_compatible import OpenAICompatibleClient
from app.services.memory_answer import parse_memory_question


def _seed_answer_memory(client) -> tuple[str, str, str]:
    database = client.app.state.database
    asset_id = "asset_answer_coffee"
    database.insert_asset(
        {
            "id": asset_id,
            "sha256": "sha-answer-coffee",
            "original_name": "coffee.jpg",
            "media_type": "image/jpeg",
            "original_path": str(Path("/tmp/coffee.jpg")),
            "processed_path": str(Path("/tmp/coffee-processed.jpg")),
            "width": 100,
            "height": 100,
            "captured_at": "2026-07-12T09:00:00+00:00",
            "size_bytes": 100,
            "processing_status": "processed",
            "failure_code": None,
            "created_at": "2026-07-12T09:01:00+00:00",
        }
    )
    event = EventCreate(
        start_time=datetime(2026, 7, 12, 9, 0, tzinfo=UTC),
        source_ids=[asset_id],
        activity="练习制作手冲咖啡",
        visible_facts=["将热水倒入咖啡粉", "杯中装有咖啡"],
        uncertain_claims=[],
        tags=["咖啡", "练习"],
        confidence=0.9,
    )
    event_id = database.insert_event(event.model_dump(mode="json"))
    diary = DiaryCreate(
        style=DiaryStyle.NATURAL,
        title="咖啡练习",
        body="上午练习了手冲咖啡。",
        prompt_version="diary_natural_v1",
        provider="mock",
        model="mock",
        paragraphs=[
            DiaryParagraphCreate(
                text="上午练习了手冲咖啡。",
                event_ids=[event_id],
                source_ids=[asset_id],
            )
        ],
    )
    diary_id = database.insert_diary(diary.model_dump(mode="json"))
    stored_diary = database.get_diary(diary_id)
    return event_id, asset_id, stored_diary["paragraphs"][0]["id"]


def test_parse_memory_question_extracts_subject_date_and_media():
    parsed = parse_memory_question(
        "请问我在2026年7月12日的照片里什么时候练习了咖啡？",
        now=datetime(2026, 7, 12, tzinfo=UTC),
        timezone_name="Asia/Shanghai",
    )

    assert parsed.filters.subject == "self"
    assert parsed.filters.media_types == ["image"]
    assert parsed.filters.start_time.isoformat() == "2026-07-12T00:00:00+08:00"
    assert parsed.filters.end_time.date().isoformat() == "2026-07-12"
    assert parsed.filters.date_conflict is False
    assert "咖啡" in parsed.retrieval_query
    assert not parsed.retrieval_query.startswith("在")
    assert "2026" not in parsed.retrieval_query


def test_parse_memory_question_supports_today_and_detects_reverse_range():
    today = parse_memory_question(
        "我今天做了什么？",
        now=datetime(2026, 7, 12, 1, tzinfo=UTC),
        timezone_name="Asia/Shanghai",
    )
    conflict = parse_memory_question(
        "从2026-07-13到2026-07-12我做了什么？",
        now=datetime(2026, 7, 12, tzinfo=UTC),
        timezone_name="Asia/Shanghai",
    )
    dated_summary = parse_memory_question(
        "我在2026-07-12做了什么？",
        now=datetime(2026, 7, 12, tzinfo=UTC),
        timezone_name="Asia/Shanghai",
    )

    assert today.filters.start_time.isoformat() == "2026-07-12T00:00:00+08:00"
    assert today.retrieval_query == "活动"
    assert dated_summary.retrieval_query == "活动"
    assert conflict.filters.date_conflict is True


def test_memory_answer_returns_grounded_event_asset_and_diary_citations(client):
    event_id, asset_id, paragraph_id = _seed_answer_memory(client)

    response = client.post(
        "/api/v1/memory/answer",
        json={"question": "我在2026-07-12什么时候练习了咖啡？", "top_k": 5},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is False
    assert body["candidate_event_ids"] == [event_id]
    assert body["citations"][0]["event_id"] == event_id
    assert body["citations"][0]["source_ids"] == [asset_id]
    assert body["citations"][0]["paragraph_ids"] == [paragraph_id]
    assert body["citations"][0]["diary_ids"]
    assert body["citations"][0]["event_time"] == "2026-07-12T09:00:00Z"
    assert "将热水倒入咖啡粉" in body["citations"][0]["evidence"]
    audit = client.app.state.database.list_memory_answer_runs()[-1]
    assert audit["status"] == "answered"
    assert audit["candidate_event_ids"] == [event_id]
    assert audit["cited_event_ids"] == [event_id]


class SpyMemoryClient(MockClient):
    def __init__(self) -> None:
        super().__init__("spy-memory")
        self.memory_calls = 0

    async def answer_memory(self, question, contexts, prompt):
        self.memory_calls += 1
        return await super().answer_memory(question, contexts, prompt)


class ProceduralMemoryClient(MockClient):
    def __init__(self) -> None:
        super().__init__("procedural-memory")
        self.contexts: list[MemoryContextInput] = []

    async def answer_memory(self, question, contexts, prompt):
        self.contexts = contexts
        return MemoryAnswerResult(
            output=MemoryAnswerDraft(
                answer="记录包含咖啡制作动作。",
                confidence="high",
                event_refs=[1],
                insufficient_evidence=False,
                uncertainty=None,
            )
        )


def test_procedural_question_excludes_object_only_drink_scene(client):
    latte_event_id, _, _ = _seed_answer_memory(client)
    database = client.app.state.database
    database.insert_asset(
        {
            "id": "asset_menu_drinks",
            "sha256": "sha-menu-drinks",
            "original_name": "menu-drinks.jpg",
            "media_type": "image/jpeg",
            "original_path": "/tmp/menu-drinks.jpg",
            "processed_path": "/tmp/menu-drinks-processed.jpg",
            "width": 100,
            "height": 100,
            "captured_at": None,
            "size_bytes": 100,
            "processing_status": "processed",
            "failure_code": None,
            "created_at": "2026-07-12T10:00:00+00:00",
        }
    )
    database.insert_event(
        EventCreate(
            source_ids=["asset_menu_drinks"],
            activity="饮品制作或饮用场景",
            visible_facts=["桌面上有菜单", "桌面上摆放两杯饮品"],
            uncertain_claims=["无法确认是否制作或饮用"],
            tags=["饮品"],
            confidence=0.6,
        ).model_dump(mode="json")
    )
    provider = ProceduralMemoryClient()
    client.app.state.provider = provider

    response = client.post(
        "/api/v1/memory/answer",
        json={"question": "制作饮品时看到了什么步骤？", "top_k": 5},
    )

    assert response.status_code == 200
    assert [context.event.id for context in provider.contexts] == [latte_event_id]
    assert response.json()["citations"][0]["event_id"] == latte_event_id


def test_empty_retrieval_refuses_without_calling_model(client):
    _seed_answer_memory(client)
    spy = SpyMemoryClient()
    client.app.state.provider = spy

    response = client.post("/api/v1/memory/answer", json={"question": "我有没有发射过火箭？"})

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []
    assert spy.memory_calls == 0
    assert client.app.state.database.list_memory_answer_runs()[-1]["error_code"] == ("no_evidence")


def test_date_conflict_refuses_without_search_or_model(client):
    spy = SpyMemoryClient()
    client.app.state.provider = spy

    response = client.post(
        "/api/v1/memory/answer",
        json={"question": "从2026-07-13到2026-07-12我做了什么？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is True
    assert body["parsed_filters"]["date_conflict"] is True
    assert body["candidate_event_ids"] == []
    assert spy.memory_calls == 0
    assert client.app.state.database.list_memory_answer_runs()[-1]["error_code"] == (
        "date_conflict"
    )


def test_media_type_filter_refuses_video_question_when_only_images_exist(client):
    _seed_answer_memory(client)

    response = client.post(
        "/api/v1/memory/answer",
        json={"question": "我在2026-07-12的视频里做了什么？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["parsed_filters"]["media_types"] == ["video"]
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []


class RefusingMemoryClient(MockClient):
    async def answer_memory(self, question, contexts, prompt):
        return MemoryAnswerResult(
            output=MemoryAnswerDraft(
                answer="现有记录不足以确认。",
                confidence="low",
                event_refs=[],
                insufficient_evidence=True,
                uncertainty="候选记录没有直接回答问题",
            ),
            input_tokens=10,
            output_tokens=5,
        )


class InvalidCitationMemoryClient(MockClient):
    async def answer_memory(self, question, contexts, prompt):
        return MemoryAnswerResult(
            output=MemoryAnswerDraft(
                answer="错误引用",
                confidence="low",
                event_refs=[99],
                insufficient_evidence=False,
            )
        )


def test_model_can_refuse_retrieved_but_insufficient_context(client):
    _seed_answer_memory(client)
    client.app.state.provider = RefusingMemoryClient("refusing-memory")

    response = client.post("/api/v1/memory/answer", json={"question": "咖啡练习时用了什么杯子？"})

    assert response.status_code == 200
    body = response.json()
    assert body["candidate_event_ids"]
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []
    assert client.app.state.database.list_memory_answer_runs()[-1]["status"] == "refused"


def test_memory_service_rejects_custom_provider_reference_and_records_failure(client):
    _seed_answer_memory(client)
    client.app.state.provider = InvalidCitationMemoryClient("invalid-citation")

    response = client.post("/api/v1/memory/answer", json={"question": "咖啡练习"})

    assert response.status_code == 502
    assert response.json()["code"] == "invalid_model_citation"
    assert client.app.state.database.list_memory_answer_runs()[-1]["status"] == "failed"
    with client.app.state.database.connect() as connection:
        call = connection.execute(
            "SELECT status, error_code FROM model_calls ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert call["status"] == "failed"
    assert call["error_code"] == "invalid_model_citation"


def test_subjective_question_refuses_before_retrieval_or_model(client):
    _seed_answer_memory(client)
    spy = SpyMemoryClient()
    client.app.state.provider = spy

    response = client.post("/api/v1/memory/answer", json={"question": "我做饮品时心情怎么样？"})

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is True
    assert body["candidate_event_ids"] == []
    assert body["citations"] == []
    assert spy.memory_calls == 0
    assert client.app.state.database.list_memory_answer_runs()[-1]["error_code"] == (
        "subjective_evidence_unsupported"
    )


def test_question_anchor_rejects_generic_overlap_without_movie_evidence(client):
    _seed_answer_memory(client)
    spy = SpyMemoryClient()
    client.app.state.provider = spy

    response = client.post("/api/v1/memory/answer", json={"question": "我是否已经看了电影？"})

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []
    assert spy.memory_calls == 0


def test_memory_answer_v2_requires_subjective_questions_to_refuse_without_evidence():
    prompt = get_memory_answer_prompt()

    assert prompt.version == "memory_answer_v2"
    assert "心情、感受、意图" in prompt.system
    assert "insufficient_evidence=true" in prompt.system
    assert "无关 Event 引用装饰拒答文本" in prompt.repair


@pytest.mark.asyncio
async def test_openai_memory_answer_repairs_invalid_ref_and_sends_no_images(client, monkeypatch):
    event_id, _, _ = _seed_answer_memory(client)
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    context = MemoryContextInput(
        event_ref=1,
        event=event,
        searchable_text="活动: 练习制作手冲咖啡",
        diary_ids=[],
    )
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="memory-writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    payloads = []

    async def fake_post(payload):
        payloads.append(payload)
        event_refs = [99] if len(payloads) == 1 else [1]
        content = {
            "answer": "上午练习了手冲咖啡。",
            "confidence": "high",
            "event_refs": event_refs,
            "insufficient_evidence": False,
            "uncertainty": None,
        }
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.answer_memory(
        "什么时候练习咖啡？", [context], get_memory_answer_prompt()
    )

    assert len(payloads) == 2
    assert result.output.event_refs == [1]
    assert result.input_tokens == 20
    assert result.output_tokens == 10
    assert "image_url" not in json.dumps(payloads)
    assert "created_at" not in json.dumps(payloads)
    assert "updated_at" not in json.dumps(payloads)


@pytest.mark.asyncio
async def test_memory_answer_repair_receives_safe_schema_error_details(client, monkeypatch):
    event_id, _, _ = _seed_answer_memory(client)
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    context = MemoryContextInput(
        event_ref=1,
        event=event,
        searchable_text="活动: 练习制作手冲咖啡",
        diary_ids=[],
    )
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="memory-writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    payloads = []

    async def fake_post(payload):
        payloads.append(payload)
        content = {
            "answer": "上午练习了手冲咖啡。",
            "event_refs": [1],
            "insufficient_evidence": False,
            "uncertainty": None,
        }
        if len(payloads) == 2:
            content["confidence"] = "high"
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.answer_memory(
        "什么时候练习咖啡？", [context], get_memory_answer_prompt()
    )

    repair_instruction = payloads[1]["messages"][-1]["content"]
    assert result.output.confidence == "high"
    assert '"location": "confidence"' in repair_instruction
    assert '"type": "missing"' in repair_instruction
    assert "上午练习了手冲咖啡" not in repair_instruction


@pytest.mark.asyncio
async def test_memory_answer_repairs_refusal_prose_with_supported_state(client, monkeypatch):
    event_id, _, _ = _seed_answer_memory(client)
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    context = MemoryContextInput(
        event_ref=1,
        event=event,
        searchable_text="活动: 练习制作手冲咖啡",
        diary_ids=[],
    )
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="memory-writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    payloads = []

    async def fake_post(payload):
        payloads.append(payload)
        if len(payloads) == 1:
            content = {
                "answer": "根据现有信息，无法确定制作饮品时的心情。",
                "confidence": "low",
                "event_refs": [1],
                "insufficient_evidence": False,
                "uncertainty": None,
            }
        else:
            content = {
                "answer": "现有记录没有提供心情证据，无法回答。",
                "confidence": "low",
                "event_refs": [],
                "insufficient_evidence": True,
                "uncertainty": "候选事件只记录了饮品制作步骤",
            }
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.answer_memory(
        "制作饮品时心情怎么样？", [context], get_memory_answer_prompt()
    )

    assert len(payloads) == 2
    assert result.output.insufficient_evidence is True
    assert result.output.event_refs == []
    repair_instruction = payloads[1]["messages"][-1]["content"]
    assert '"type": "refusal_state_mismatch"' in repair_instruction
    assert "根据现有信息，无法确定制作饮品时的心情" not in repair_instruction


def test_memory_refusal_detector_only_treats_leading_refusal_as_full_refusal():
    assert OpenAICompatibleClient._is_explicit_memory_refusal(
        "根据现有信息，无法确定制作饮品时的心情。"
    )
    assert not OpenAICompatibleClient._is_explicit_memory_refusal(
        "可以确认制作了咖啡，但无法确定当时的心情。"
    )


@pytest.mark.asyncio
async def test_memory_answer_repairs_sequence_words_without_order_evidence(client, monkeypatch):
    event_id, _, _ = _seed_answer_memory(client)
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id)).model_copy(
        update={
            "source_ids": ["asset_step_1", "asset_step_2"],
            "visible_facts": ["杯中有冰块", "白色液体被倒入杯中"],
            "uncertain_claims": ["多图事实的发生顺序未经证据确认"],
        }
    )
    context = MemoryContextInput(
        event_ref=1,
        event=event,
        searchable_text="可见事实: 杯中有冰块；白色液体被倒入杯中",
        diary_ids=[],
    )
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="memory-writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    payloads = []

    async def fake_post(payload):
        payloads.append(payload)
        answer = (
            "可见动作包括放入冰块和倒入白色液体。"
            if len(payloads) == 1
            else "制作步骤：先放入冰块，最后倒入白色液体。"
        )
        content = {
            "answer": answer,
            "confidence": "low",
            "event_refs": [1],
            "insufficient_evidence": False,
            "uncertainty": "多图事实没有顺序证据",
        }
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)

    result = await provider.answer_memory(
        "制作饮品时看到了什么步骤？", [context], get_memory_answer_prompt()
    )

    assert len(payloads) == 2
    assert result.output.answer == (
        "现有记录可以确认以下可见内容：杯中有冰块；白色液体被倒入杯中。"
        "这些内容的发生顺序无法从现有证据确认。"
    )
    assert result.output.confidence == "low"
    assert result.output.uncertainty == "多图事实没有可验证的先后顺序"
    repair_instruction = payloads[1]["messages"][-1]["content"]
    assert "missing_sequence_uncertainty" in repair_instruction


class TimeoutMemoryClient(MockClient):
    async def answer_memory(self, question, contexts, prompt):
        request = httpx.Request("POST", "https://provider.example/chat/completions")
        raise httpx.ReadTimeout("slow", request=request)


def test_provider_failure_is_mapped_and_audited(client):
    event_id, _, _ = _seed_answer_memory(client)
    client.app.state.provider = TimeoutMemoryClient("timeout-memory")

    response = client.post("/api/v1/memory/answer", json={"question": "什么时候练习咖啡？"})

    assert response.status_code == 504
    assert response.json()["code"] == "provider_timeout"
    audit = client.app.state.database.list_memory_answer_runs()[-1]
    assert audit["status"] == "failed"
    assert audit["candidate_event_ids"] == [event_id]
    assert audit["cited_event_ids"] == []
    assert audit["error_code"] == "provider_timeout"


def test_memory_answer_rejects_blank_question(client):
    response = client.post("/api/v1/memory/answer", json={"question": "  "})
    assert response.status_code == 422
