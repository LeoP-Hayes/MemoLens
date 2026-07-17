import json

import httpx
import pytest
from PIL import Image

from app.providers.openai_compatible import (
    InvalidModelResponseError,
    OpenAICompatibleClient,
    ProviderModelUnavailableError,
    ProviderResponseError,
)


def test_provider_error_kind_does_not_return_provider_prose():
    request = httpx.Request("POST", "http://model/v1/chat/completions")
    safe_response = httpx.Response(
        400,
        request=request,
        json={"error": {"code": "invalid_request_error", "message": "private detail"}},
    )
    unsafe_response = httpx.Response(
        400,
        request=request,
        json={"error": {"message": "private detail"}},
    )

    assert (
        OpenAICompatibleClient._safe_provider_error_kind(safe_response) == "invalid_request_error"
    )
    assert (
        OpenAICompatibleClient._safe_provider_error_kind(unsafe_response)
        == "error_object_without_safe_kind"
    )


@pytest.mark.asyncio
async def test_healthcheck_requires_configured_model_in_catalog(monkeypatch):
    async def fake_get(self, url, **kwargs):
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            request=request,
            json={"object": "list", "data": [{"id": "MiniCPM-o-4.5"}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    available = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="secret",
        model_id="MiniCPM-o-4.5",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    missing = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="secret",
        model_id="MiniCPM-V-4.6-Instruct",
        timeout_seconds=10,
        max_output_tokens=100,
    )

    await available.healthcheck()
    with pytest.raises(ProviderModelUnavailableError):
        await missing.healthcheck()


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [[{"id": "m"}], "not-a-list"])
async def test_healthcheck_rejects_non_object_or_non_list_catalog(monkeypatch, payload):
    async def fake_get(self, url, **kwargs):
        request = httpx.Request("GET", url)
        if isinstance(payload, list):
            return httpx.Response(200, request=request, json=payload)
        return httpx.Response(200, request=request, json={"data": payload})

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )

    with pytest.raises(InvalidModelResponseError):
        await client.healthcheck()


@pytest.mark.asyncio
@pytest.mark.parametrize("response_body", [b"not-json", b"[]"])
async def test_post_rejects_non_json_object_responses(monkeypatch, response_body):
    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(200, request=request, content=response_body)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )

    with pytest.raises(InvalidModelResponseError):
        await client._post({})


@pytest.mark.asyncio
async def test_openai_compatible_parses_structured_answer(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    answer = {
        "answer": "蓝色方块",
        "confidence": "high",
        "citations": [{"asset_id": "asset_1", "evidence": "画面为蓝色"}],
        "uncertainty": None,
    }

    async def fake_post(self, url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [{"message": {"content": json.dumps(answer)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="secret",
        model_id="minicpm-v",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("这是什么？", [("asset_1", image_path)])
    assert result.answer.answer == "蓝色方块"
    assert result.input_tokens == 10


@pytest.mark.asyncio
async def test_openai_compatible_rejects_unknown_citation(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)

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
                                    "answer": "x",
                                    "confidence": "low",
                                    "citations": [{"asset_id": "other", "evidence": "x"}],
                                    "uncertainty": "unknown",
                                }
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    with pytest.raises(ProviderResponseError):
        await client.answer("q", [("asset_1", image_path)])


@pytest.mark.asyncio
async def test_openai_compatible_maps_deterministic_answer_citation_alias(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)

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
                                    "answer": "一只猫",
                                    "confidence": "high",
                                    "citations": [
                                        {"asset_id": "source 1", "evidence": "可见一只猫"}
                                    ],
                                    "uncertainty": None,
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_real", image_path)])

    assert result.answer.citations[0].asset_id == "asset_real"


@pytest.mark.asyncio
async def test_openai_compatible_retries_invalid_schema_once(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        content = "not-json"
        if attempts == 2:
            content = json.dumps(
                {
                    "answer": "已修复",
                    "confidence": "medium",
                    "citations": [{"asset_id": "asset_1", "evidence": "可见内容"}],
                    "uncertainty": None,
                }
            )
        return httpx.Response(
            200, request=request, json={"choices": [{"message": {"content": content}}]}
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_1", image_path)])
    assert result.answer.answer == "已修复"
    assert attempts == 2


@pytest.mark.asyncio
async def test_retry_includes_invalid_output_and_exact_citation_schema(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        if len(payloads) == 1:
            content = json.dumps(
                {
                    "answer": "蛋糕",
                    "confidence": "high",
                    "citations": ["asset_1, evidence of a cake"],
                    "uncertainty": None,
                }
            )
        else:
            content = json.dumps(
                {
                    "answer": "蛋糕",
                    "confidence": "high",
                    "citations": [{"asset_id": "asset_1", "evidence": "画面中有蛋糕"}],
                    "uncertainty": None,
                }
            )
        return httpx.Response(
            200, request=request, json={"choices": [{"message": {"content": content}}]}
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_1", image_path)])
    retry_messages = payloads[1]["messages"]
    assert retry_messages[-2]["role"] == "assistant"
    assert "对象数组" in retry_messages[-1]["content"]
    assert "严禁复述本条修复指令" in retry_messages[-1]["content"]
    assert result.answer.citations[0].asset_id == "asset_1"


@pytest.mark.asyncio
async def test_retry_rejects_internal_repair_instruction_as_answer(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        content = "not-json"
        if attempts == 2:
            content = json.dumps(
                {
                    "answer": "上一次输出未通过 schema 或引用校验，请完整重写。",
                    "confidence": "low",
                    "citations": [{"asset_id": "asset_1", "evidence": "图片中可见日历"}],
                    "uncertainty": None,
                },
                ensure_ascii=False,
            )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )

    with pytest.raises(ProviderResponseError):
        await client.answer("日历中显示了什么计划？", [("asset_1", image_path)])
    assert attempts == 2


@pytest.mark.asyncio
async def test_visual_qa_prompt_separates_plan_and_message_time_from_occurred_event(
    tmp_path, monkeypatch
):
    image_path = tmp_path / "calendar.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        content = json.dumps(
            {
                "answer": "画面记录了计划，但无法仅凭图片确认是否发生。",
                "confidence": "low",
                "citations": [{"asset_id": "src_1", "evidence": "日历中可见计划"}],
                "uncertainty": "计划的完成状态不可见",
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )

    await client.answer("计划是否已发生？", [("asset_1", image_path)])

    system_prompt = payloads[0]["messages"][0]["content"]
    assert "不得断言计划已经发生、尚未发生" in system_prompt
    assert "聊天界面时间默认只是消息显示时间" in system_prompt
    assert "1019" in system_prompt
    assert "不得擅自改写为界面时间“10:19”" in system_prompt


@pytest.mark.asyncio
async def test_visual_qa_repairs_missing_occurrence_status_boundary(tmp_path, monkeypatch):
    image_path = tmp_path / "calendar.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        answer = (
            "日历显示了看电影计划。"
            if len(payloads) == 1
            else "日历显示了看电影计划，但无法仅凭截图确认是否已经发生。"
        )
        content = json.dumps(
            {
                "answer": answer,
                "confidence": "low",
                "citations": [{"asset_id": "src_1", "evidence": "日历中可见计划"}],
                "uncertainty": None,
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )

    result = await client.answer("日历计划是否已发生？", [("asset_1", image_path)])

    assert len(payloads) == 2
    assert "无法仅凭截图确认" in result.answer.answer
    repair_instruction = payloads[1]["messages"][-1]["content"]
    assert "occurrence_status_not_acknowledged" in repair_instruction
    assert "禁止写成已经发生或尚未发生" in repair_instruction


@pytest.mark.asyncio
async def test_retry_includes_non_sensitive_schema_error_summary(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    payloads = []

    async def fake_post(self, url, **kwargs):
        payloads.append(kwargs["json"])
        request = httpx.Request("POST", url)
        content = json.dumps(
            {
                "answer": "图片中有一只猫",
                "citations": ["asset_1"],
                "uncertainty": None,
            }
            if len(payloads) == 1
            else {
                "answer": "图片中有一只猫",
                "confidence": "high",
                "citations": [{"asset_id": "asset_1", "evidence": "画面中有猫"}],
                "uncertainty": None,
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_1", image_path)])

    assert result.answer.confidence == "high"
    assert "confidence" in payloads[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_retry_defaults_only_missing_answer_confidence_to_low(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        content = json.dumps(
            {
                "answer": "一只猫",
                "confidence": "high",
                "citations": ["asset_1"],
                "uncertainty": None,
            }
            if attempts == 1
            else {
                "answer": "一只猫",
                "citations": [{"asset_id": "asset_1", "evidence": "可见一只猫"}],
                "uncertainty": None,
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_1", image_path)])

    assert attempts == 2
    assert result.answer.confidence == "low"
    assert result.answer.citations[0].evidence == "可见一只猫"


@pytest.mark.asyncio
async def test_structured_retry_accumulates_tokens_from_both_requests(tmp_path, monkeypatch):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        if attempts == 1:
            content = "invalid-json"
            usage = {"prompt_tokens": 100, "completion_tokens": 10}
        else:
            content = json.dumps(
                {
                    "answer": "已修复",
                    "confidence": "medium",
                    "citations": [{"asset_id": "asset_1", "evidence": "可见内容"}],
                    "uncertainty": None,
                }
            )
            usage = {"prompt_tokens": 150, "completion_tokens": 20}
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}], "usage": usage},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_1", image_path)])
    assert attempts == 2
    assert result.input_tokens == 250
    assert result.output_tokens == 30


@pytest.mark.parametrize(
    "wrapped_content",
    [
        "```json\n{payload}\n```",
        "<think>先分析图片内容，再按要求输出。</think>\n{payload}",
        "以下是结构化结果：\n{payload}\n请查收。",
    ],
)
@pytest.mark.asyncio
async def test_openai_compatible_extracts_json_from_wrapped_content(
    tmp_path, monkeypatch, wrapped_content
):
    image_path = tmp_path / "image.jpg"
    Image.new("RGB", (8, 8)).save(image_path)
    payload = json.dumps(
        {
            "answer": "图片中有橘子",
            "confidence": "high",
            "citations": [{"asset_id": "asset_1", "evidence": "画面中有橘子"}],
            "uncertainty": None,
        },
        ensure_ascii=False,
    )
    attempts = 0

    async def fake_post(self, url, **kwargs):
        nonlocal attempts
        attempts += 1
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [{"message": {"content": wrapped_content.format(payload=payload)}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="http://model/v1",
        api_key="",
        model_id="m",
        timeout_seconds=10,
        max_output_tokens=100,
    )
    result = await client.answer("q", [("asset_1", image_path)])
    assert attempts == 1
    assert result.answer.answer == "图片中有橘子"
    assert result.answer.citations[0].asset_id == "asset_1"
