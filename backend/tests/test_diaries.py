import json

import pytest

from app.domain import (
    DiaryConflictDraft,
    DiaryDraftOutput,
    DiaryParagraphDraft,
    EventCreate,
    EventRecord,
)
from app.prompts import get_diary_writing_prompt
from app.providers.base import DiaryGenerationResult
from app.providers.mock import MockClient
from app.providers.openai_compatible import InvalidModelResponseError, OpenAICompatibleClient


def _insert_event(client, asset_id: str, *, activity: str = "制作咖啡") -> str:
    database = client.app.state.database
    event = EventCreate(
        source_ids=[asset_id],
        activity=activity,
        visible_facts=["杯中可见咖啡"],
        uncertain_claims=[],
        tags=["咖啡"],
        confidence=0.9,
    )
    return database.insert_event(event.model_dump(mode="json"))


@pytest.mark.parametrize(
    ("style", "version"),
    [
        ("natural", "diary_natural_v3"),
        ("detailed", "diary_detailed_v2"),
        ("minimal", "diary_minimal_v3"),
        ("english", "diary_english_v3"),
    ],
)
def test_generates_and_reads_diary_styles(client, upload_asset, style, version):
    event_id = _insert_event(client, upload_asset["id"])

    response = client.post(
        "/api/v1/diaries/generate",
        json={"event_ids": [event_id], "style": style, "user_input": "今天练习咖啡"},
    )

    assert response.status_code == 200
    body = response.json()
    diary = body["diary"]
    assert body["latency_ms"] >= 0
    assert diary["style"] == style
    assert diary["prompt_version"] == version
    assert diary["paragraphs"][0]["event_ids"] == [event_id]
    assert diary["paragraphs"][0]["source_ids"] == [upload_asset["id"]]
    assert diary["body"] == diary["paragraphs"][0]["text"]

    stored = client.get(f"/api/v1/diaries/{diary['id']}")
    assert stored.status_code == 200
    assert stored.json() == diary


def test_diary_prompts_have_distinct_versioned_style_contracts():
    natural = get_diary_writing_prompt("natural")
    detailed = get_diary_writing_prompt("detailed")
    minimal = get_diary_writing_prompt("minimal")
    english = get_diary_writing_prompt("english")

    assert natural.version == "diary_natural_v3"
    assert detailed.version == "diary_detailed_v2"
    assert minimal.version == "diary_minimal_v3"
    assert english.version == "diary_english_v3"
    assert "自然叙事" in natural.system
    assert "详细模式写作合同" in detailed.system
    assert "极简复盘" in minimal.system
    assert "English diary" in english.system
    for prompt in (natural, detailed, minimal, english):
        assert "event_refs" in prompt.system
        assert "conflicts" in prompt.system
        assert "sequence_edges" in prompt.system
        assert "source_ids" in prompt.system


class SpyMockClient(MockClient):
    def __init__(self) -> None:
        super().__init__("spy-mock")
        self.answer_calls = 0
        self.extract_calls = 0
        self.diary_calls = 0

    async def answer(self, question, assets):
        self.answer_calls += 1
        return await super().answer(question, assets)

    async def extract_events(self, assets, prompt):
        self.extract_calls += 1
        return await super().extract_events(assets, prompt)

    async def write_diary(self, events, user_input, prompt):
        self.diary_calls += 1
        return await super().write_diary(events, user_input, prompt)


def test_style_rewrite_reuses_events_without_visual_calls(client, upload_asset):
    event_id = _insert_event(client, upload_asset["id"])
    spy = SpyMockClient()
    client.app.state.provider = spy
    original = client.post(
        "/api/v1/diaries/generate",
        json={"event_ids": [event_id], "style": "natural"},
    ).json()["diary"]

    rewritten_response = client.post(
        f"/api/v1/diaries/{original['id']}/rewrite",
        json={"style": "english"},
    )

    assert rewritten_response.status_code == 200
    rewritten = rewritten_response.json()["diary"]
    assert rewritten["id"] != original["id"]
    assert rewritten["style"] == "english"
    assert rewritten["paragraphs"][0]["event_ids"] == [event_id]
    assert rewritten["paragraphs"][0]["source_ids"] == [upload_asset["id"]]
    assert spy.diary_calls == 2
    assert spy.answer_calls == 0
    assert spy.extract_calls == 0


def test_edit_preserves_paragraph_evidence_and_rejects_count_change(client, upload_asset):
    event_id = _insert_event(client, upload_asset["id"])
    diary = client.post(
        "/api/v1/diaries/generate",
        json={"event_ids": [event_id], "style": "minimal"},
    ).json()["diary"]

    edited_response = client.patch(
        f"/api/v1/diaries/{diary['id']}",
        json={"title": "手动标题", "paragraph_texts": ["手动修改后的复盘。"]},
    )

    assert edited_response.status_code == 200
    edited = edited_response.json()
    assert edited["id"] == diary["id"]
    assert edited["title"] == "手动标题"
    assert edited["body"] == "手动修改后的复盘。"
    assert edited["paragraphs"][0]["event_ids"] == [event_id]
    assert edited["paragraphs"][0]["source_ids"] == [upload_asset["id"]]

    mismatch = client.patch(
        f"/api/v1/diaries/{diary['id']}",
        json={"paragraph_texts": ["第一段", "新增第二段"]},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["code"] == "diary_paragraph_count_mismatch"


class ConflictDiaryClient(MockClient):
    async def write_diary(self, events, user_input, prompt):
        return DiaryGenerationResult(
            output=DiaryDraftOutput(
                title="咖啡记录",
                paragraphs=[
                    DiaryParagraphDraft(
                        text="素材记录杯中是咖啡；用户补充称杯中是茶，二者不一致。",
                        event_refs=[1],
                    )
                ],
                conflicts=[
                    DiaryConflictDraft(
                        user_claim="杯中是茶",
                        event_refs=[1],
                        explanation="Event 的可见事实记录杯中是咖啡",
                    )
                ],
            ),
            input_tokens=10,
            output_tokens=20,
        )


def test_user_input_conflict_is_stored_without_overwriting_event(client, upload_asset):
    event_id = _insert_event(client, upload_asset["id"])
    client.app.state.provider = ConflictDiaryClient("conflict-mock")

    response = client.post(
        "/api/v1/diaries/generate",
        json={
            "event_ids": [event_id],
            "style": "natural",
            "user_input": "杯中是茶",
        },
    )

    assert response.status_code == 200
    diary = response.json()["diary"]
    assert diary["conflicts"] == [
        {
            "user_claim": "杯中是茶",
            "event_ids": [event_id],
            "explanation": "Event 的可见事实记录杯中是咖啡",
        }
    ]
    stored_event = client.app.state.database.get_event(event_id)
    assert stored_event["visible_facts"] == ["杯中可见咖啡"]


@pytest.mark.asyncio
async def test_openai_diary_repairs_missing_event_and_never_sends_images(
    client, upload_asset, monkeypatch
):
    first_id = _insert_event(client, upload_asset["id"], activity="研磨咖啡豆")
    second_id = _insert_event(client, upload_asset["id"], activity="冲煮咖啡")
    database = client.app.state.database
    events = [
        EventRecord.model_validate(database.get_event(first_id)),
        EventRecord.model_validate(database.get_event(second_id)),
    ]
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    payloads = []

    async def fake_post(payload):
        payloads.append(payload)
        if len(payloads) == 1:
            content = {
                "title": "遗漏事件",
                "paragraphs": [{"text": "只写了一个事件", "event_refs": [1]}],
                "conflicts": [],
            }
            usage = {"prompt_tokens": 10, "completion_tokens": 5}
        else:
            content = {
                "title": "咖啡练习",
                "paragraphs": [{"text": "完成了咖啡练习。", "event_refs": [1, 2]}],
                "conflicts": [],
            }
            usage = {"prompt_tokens": 20, "completion_tokens": 8}
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": usage,
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.write_diary(events, None, get_diary_writing_prompt("natural"))

    assert len(payloads) == 2
    assert result.output.paragraphs[0].event_refs == [1, 2]
    assert result.input_tokens == 30
    assert result.output_tokens == 13
    assert "image_url" not in json.dumps(payloads)
    assert "missing_event_ref" in payloads[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_openai_diary_normalizes_explicit_zero_based_event_refs(
    client, upload_asset, monkeypatch
):
    event_id = _insert_event(client, upload_asset["id"])
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    calls = 0

    async def fake_post(_payload):
        nonlocal calls
        calls += 1
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "title": "咖啡记录",
                                "paragraphs": [{"text": "记录了杯中的咖啡。", "event_refs": [0]}],
                                "conflicts": [],
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.write_diary([event], None, get_diary_writing_prompt("natural"))

    assert calls == 1
    assert result.output.paragraphs[0].event_refs == [1]


@pytest.mark.asyncio
async def test_openai_diary_collapses_asset_like_refs_for_single_event(
    client, upload_asset, monkeypatch
):
    event_id = _insert_event(client, upload_asset["id"])
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    calls = 0

    async def fake_post(_payload):
        nonlocal calls
        calls += 1
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "title": "旅行记录",
                                "paragraphs": [
                                    {
                                        "text": "记录了多张图片中的景色。",
                                        "event_refs": [1, 2, 3, 4],
                                    }
                                ],
                                "conflicts": [],
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.write_diary([event], None, get_diary_writing_prompt("detailed"))

    assert calls == 1
    assert result.output.paragraphs[0].event_refs == [1]


@pytest.mark.asyncio
async def test_openai_diary_repair_includes_only_safe_validation_metadata(
    client, upload_asset, monkeypatch
):
    event_id = _insert_event(client, upload_asset["id"])
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    payloads = []

    async def fake_post(payload):
        payloads.append(payload)
        content = {"paragraphs": "not-an-array"}
        if len(payloads) == 2:
            content = {
                "title": "咖啡记录",
                "paragraphs": [{"text": "记录了杯中的咖啡。", "event_refs": [1]}],
                "conflicts": [],
            }
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    await provider.write_diary([event], None, get_diary_writing_prompt("natural"))

    repair_instruction = payloads[1]["messages"][-1]["content"]
    assert "paragraphs" in repair_instruction
    assert "list_type" in repair_instruction
    assert "not-an-array" not in repair_instruction


@pytest.mark.asyncio
async def test_openai_diary_defaults_only_omitted_optional_fields(
    client, upload_asset, monkeypatch
):
    event_id = _insert_event(client, upload_asset["id"])
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )

    async def fake_post(_payload):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"paragraphs": [{"text": "记录了杯中的咖啡。", "event_refs": [1]}]},
                            ensure_ascii=False,
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.write_diary([event], None, get_diary_writing_prompt("natural"))

    assert result.output.title is None
    assert result.output.conflicts == []
    assert result.output.paragraphs[0].event_refs == [1]


def test_openai_diary_parse_diagnostics_do_not_log_model_prose(caplog):
    provider = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="writer",
        timeout_seconds=10,
        max_output_tokens=800,
    )
    raw_model_prose = "PRIVATE_DIARY_PROSE_MUST_NOT_BE_LOGGED"
    body = {
        "choices": [{"message": {"content": json.dumps({"title": raw_model_prose})}}],
        "usage": {"completion_tokens": 7},
    }

    with caplog.at_level("WARNING"), pytest.raises(InvalidModelResponseError):
        provider._parse_diary(body, 1, attempt="initial")

    assert "diary_parse_failed" in caplog.text
    assert "content_chars=" in caplog.text
    assert raw_model_prose not in caplog.text


@pytest.mark.asyncio
async def test_openai_diary_repairs_structurally_valid_wrong_language(
    client, upload_asset, monkeypatch
):
    event_id = _insert_event(client, upload_asset["id"])
    event = EventRecord.model_validate(client.app.state.database.get_event(event_id))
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
        text = "The user is preparing coffee."
        if attempts == 2:
            text = "复盘：研磨咖啡豆，并将咖啡倒入杯中。"
        content = {
            "title": "咖啡复盘",
            "paragraphs": [{"text": text, "event_refs": [1]}],
            "conflicts": [],
        }
        return {
            "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = await provider.write_diary([event], None, get_diary_writing_prompt("minimal"))

    assert attempts == 2
    assert result.output.paragraphs[0].text.startswith("复盘：")
    assert result.input_tokens == 20
    assert result.output_tokens == 10


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "model_text",
    [
        "先看到杯中有冰块，最后白色液体倒入杯中。",
        "记录包含杯中冰块和倒入白色液体。",
    ],
)
async def test_openai_diary_normalizes_sequence_claim_after_two_violations(
    client, upload_asset, monkeypatch, model_text
):
    event_id = _insert_event(client, upload_asset["id"])
    stored = EventRecord.model_validate(client.app.state.database.get_event(event_id))
    event = EventRecord.model_validate(
        stored.model_dump()
        | {
            "source_ids": ["asset_step_1", "asset_step_2"],
            "visible_facts": ["杯中有冰块", "白色液体倒入杯中"],
            "uncertain_claims": ["多图事实的发生顺序未经证据确认"],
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
            "title": "饮品记录",
            "paragraphs": [
                {
                    "text": model_text,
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
    result = await provider.write_diary([event], None, get_diary_writing_prompt("natural"))

    assert attempts == 2
    assert result.output.paragraphs[0].text == (
        "现有记录可以确认：杯中有冰块；白色液体倒入杯中。这些内容的发生顺序无法从现有证据确认。"
    )
    assert result.output.paragraphs[0].event_refs == [1]


def test_diary_endpoints_reject_unknown_resources(client):
    generated = client.post(
        "/api/v1/diaries/generate",
        json={"event_ids": ["evt_missing"], "style": "natural"},
    )
    fetched = client.get("/api/v1/diaries/diary_missing")

    assert generated.status_code == 404
    assert generated.json()["code"] == "event_not_found"
    assert fetched.status_code == 404
    assert fetched.json()["code"] == "diary_not_found"
